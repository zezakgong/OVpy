# -*- coding: utf-8 -*-
"""Android / Gradle 构建环境：路径解析、环境变量注入与自检。

为什么要单独一个模块
--------------------
「创建白包工程」和「打包机模板」最后都要跑 Gradle，而 Gradle 依赖三样东西：
JDK 17+、Android SDK、Gradle 发行包。这三样在哪台机器上都不固定 —— 光写死在
某一个配置文件里不够，系统环境变量可能没配、也可能指错地方。

这里的做法是 **配置优先，环境变量兜底**：

    paths_config.py 第 2 组的 ANDROID_SDK_DIR / JAVA_HOME_DIR /
    GRADLE_USER_HOME_DIR 填了就用填的；没填（空字符串）就退到系统环境变量；
    再没有才用系统默认值。

解析出来的结果会被塞进传给 Gradle 子进程的环境变量里，所以使用者**不需要**
去改 Windows 的系统变量，只要改 paths_config.py 一个文件。

对外接口
--------
resolve_java_home() / resolve_android_sdk() / resolve_gradle_user_home()
    解析出实际可用的路径，附带「这个值是从哪来的」。
java_version()
    读出 JDK 主版本号。
gradle_env()
    组装传给 Gradle 子进程的环境变量。
write_local_properties(project_dir)
    按当前机器的 SDK 路径生成 local.properties（不写死别人机器的路径）。
check_build_env()
    全量自检，返回给人看的检查项列表。
"""

import os
import re
import socket
import subprocess

from .paths_config import (
    AD_CSV_DIR,
    ANDROID_GRADLE_CATALOG,
    ANDROID_GRADLE_WRAPPER_DIR,
    ANDROID_LOCAL_PROPERTIES,
    ANDROID_SDK_DIR,
    GAME_ROOT_DIR,
    GAME_TEMPLATE_DIR,
    GOOGLE_KEY_DIR,
    GRADLE_USER_HOME_DIR,
    GRADLEW,
    GRADLEW_BAT,
    JAVA_HOME_DIR,
    PACKER_TEMPLATE_DIR,
    PEPK_JAR,
    PRIVATE_MAVEN_HOST,
    PRIVATE_MAVEN_PORT,
)

# AGP 8.7.1 硬性要求 JDK 17+；低于 17 会在配置阶段报 "Unsupported class file"
REQUIRED_JDK_MAJOR = 17

# 编译需要的 Android platform（模板里 compileSdk = 35）
REQUIRED_COMPILE_SDK = 35


# ---------------------------------------------------------------------------
# 路径解析
# ---------------------------------------------------------------------------
def _norm(path):
    return os.path.normpath(path) if path else path


def resolve_java_home():
    """解析 JDK 根目录。

    返回: (路径 or None, 来源说明)
    """
    if JAVA_HOME_DIR:
        return _norm(JAVA_HOME_DIR), '配置 paths_config.JAVA_HOME_DIR'
    env = os.environ.get('JAVA_HOME')
    if env:
        return _norm(env), '系统环境变量 JAVA_HOME'
    return None, '未找到'


def resolve_android_sdk():
    """解析 Android SDK 根目录。

    返回: (路径 or None, 来源说明)
    """
    if ANDROID_SDK_DIR:
        return _norm(ANDROID_SDK_DIR), '配置 paths_config.ANDROID_SDK_DIR'
    for var in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        env = os.environ.get(var)
        if env:
            return _norm(env), '系统环境变量 %s' % var
    return None, '未找到'


def resolve_gradle_user_home():
    """解析 Gradle 用户主目录（发行包 + 依赖缓存）。

    返回: (路径 or None, 来源说明)。None 表示用 Gradle 自己的默认值。
    """
    if GRADLE_USER_HOME_DIR:
        return _norm(GRADLE_USER_HOME_DIR), '配置 paths_config.GRADLE_USER_HOME_DIR'
    env = os.environ.get('GRADLE_USER_HOME')
    if env:
        return _norm(env), '系统环境变量 GRADLE_USER_HOME'
    default = os.path.join(os.path.expanduser('~'), '.gradle')
    return default, '默认（%%USERPROFILE%%\\.gradle）'


def java_exe():
    """返回可用的 java 可执行文件路径，找不到返回 None。"""
    java_home, _src = resolve_java_home()
    if java_home:
        exe = os.path.join(java_home, 'bin', 'java.exe' if os.name == 'nt' else 'java')
        if os.path.isfile(exe):
            return exe
    from shutil import which
    return which('java')


def java_version():
    """读取 JDK 版本。

    返回: (主版本号 or None, 完整版本串, 错误信息)
    """
    exe = java_exe()
    if not exe:
        return None, '', '找不到 java（请装 JDK 17+，或在 paths_config.py 里填 JAVA_HOME_DIR）'
    try:
        proc = subprocess.run(
            [exe, '-version'],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=20,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            if os.name == 'nt' else 0,
        )
    except Exception as exc:
        return None, '', '执行 java -version 失败: %s' % exc

    out = (proc.stderr or '') + (proc.stdout or '')
    m = re.search(r'version\s+"([^"]+)"', out)
    if not m:
        return None, out.strip()[:200], '无法解析 java 版本'

    raw = m.group(1)
    # "1.8.0_251" 的主版本是 8；"17.0.18" 的主版本是 17
    parts = raw.split('.')
    if parts[0] == '1' and len(parts) > 1:
        major = int(parts[1])
    else:
        major = int(parts[0])
    return major, raw, ''


def gradle_env():
    """组装传给 Gradle 子进程的环境变量。

    这样使用者不用改 Windows 系统变量 —— 配置里填了什么就用什么。
    """
    env = os.environ.copy()

    java_home, _ = resolve_java_home()
    if java_home:
        env['JAVA_HOME'] = java_home

    gradle_home, _ = resolve_gradle_user_home()
    if gradle_home:
        env['GRADLE_USER_HOME'] = gradle_home

    sdk, _ = resolve_android_sdk()
    if sdk:
        env['ANDROID_HOME'] = sdk
        env['ANDROID_SDK_ROOT'] = sdk

    # 把 java / adb 放到 PATH 前面，保证子进程用的是同一套
    extra = []
    if java_home:
        extra.append(os.path.join(java_home, 'bin'))
    if sdk:
        extra.append(os.path.join(sdk, 'platform-tools'))
        extra.append(os.path.join(sdk, 'build-tools'))
    if extra:
        env['PATH'] = os.pathsep.join(extra + [env.get('PATH', '')])

    return env


# ---------------------------------------------------------------------------
# local.properties
# ---------------------------------------------------------------------------
def write_local_properties(project_dir, sdk_dir=None):
    """按当前机器的 SDK 路径生成 local.properties。

    模板工程里带的 local.properties 写的是别人机器的 sdk.dir，拷贝过来会让
    构建直接失败（SDK location not found），所以新工程必须重新生成。

    返回: 写入的绝对路径；SDK 没配置时返回 None（此时依赖 ANDROID_HOME 环境变量）。
    """
    if sdk_dir is None:
        sdk_dir, _src = resolve_android_sdk()
    if not sdk_dir:
        return None

    target = os.path.join(project_dir, ANDROID_LOCAL_PROPERTIES)
    content = (
        '# 本文件由 app_tools 自动生成，请勿手工修改（每台机器的 SDK 路径不同）\n'
        'sdk.dir=%s\n'
        % sdk_dir.replace('\\', '\\\\').replace(':', '\\:')
    )
    os.makedirs(project_dir, exist_ok=True)
    with open(target, 'w', encoding='utf-8') as f:
        f.write(content)
    return target


def ensure_local_properties(project_dir, sdk_dir=None):
    """确保工程里的 local.properties 指向本机真实存在的 SDK。

    已经指向一个存在的目录就原样保留（不打扰别人已经配好的工程）；
    缺失或者指向一个不存在的目录时才重新生成。

    返回: 改动说明；没改动返回 None。
    """
    if sdk_dir is None:
        sdk_dir, _src = resolve_android_sdk()
    if not sdk_dir:
        return None

    target = os.path.join(project_dir, ANDROID_LOCAL_PROPERTIES)
    current = None
    if os.path.isfile(target):
        try:
            with open(target, encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith('sdk.dir'):
                        current = line.split('=', 1)[1].strip().replace('\\:', ':').replace('\\\\', '\\')
                        break
        except OSError:
            current = None

    if current and os.path.isdir(current):
        return None

    write_local_properties(project_dir, sdk_dir)
    if current:
        return ('local.properties 的 sdk.dir 原为 %s（该目录不存在），已改成本机 SDK: %s'
                % (current, sdk_dir))
    return '已生成 local.properties，SDK 路径: %s' % sdk_dir


# ---------------------------------------------------------------------------
# Gradle 包装器
# ---------------------------------------------------------------------------
def gradle_wrapper_info(project_dir):
    """读工程的 Gradle 包装器信息。

    返回: (Gradle 版本 or None, distributionUrl or None, 是否完整)
    """
    props = os.path.join(project_dir, ANDROID_GRADLE_WRAPPER_DIR,
                         'wrapper', 'gradle-wrapper.properties')
    version = None
    url = None
    if os.path.isfile(props):
        try:
            with open(props, encoding='utf-8', errors='ignore') as f:
                text = f.read()
            m = re.search(r'gradle-([0-9][^-\\]*)-(bin|all)\.zip', text)
            if m:
                version = m.group(1)
            m = re.search(r'distributionUrl\s*=\s*(.+)', text)
            if m:
                url = m.group(1).strip().replace('\\:', ':').replace('\\\\', '\\')
        except OSError:
            pass

    jar = os.path.join(project_dir, ANDROID_GRADLE_WRAPPER_DIR,
                       'wrapper', 'gradle-wrapper.jar')
    bat = os.path.join(project_dir, GRADLEW_BAT)
    sh = os.path.join(project_dir, GRADLEW)
    complete = os.path.isfile(jar) and (os.path.isfile(bat) or os.path.isfile(sh))
    return version, url, complete


def gradle_dist_cached(version):
    """Gradle 发行包是否已经缓存在本地（决定第一次跑要不要下 130MB）。"""
    home, _ = resolve_gradle_user_home()
    if not home or not version:
        return False
    dists = os.path.join(home, 'wrapper', 'dists')
    if not os.path.isdir(dists):
        return False
    for name in os.listdir(dists):
        if name.startswith('gradle-%s-' % version):
            return True
    return False


# ---------------------------------------------------------------------------
# 网络
# ---------------------------------------------------------------------------
def check_tcp(host, port, timeout=2.0):
    """能不能连上某个 host:port。返回 (通不通, 说明)。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, '%s:%s 可访问' % (host, port)
    except Exception as exc:
        return False, '%s:%s 连不上（%s）' % (host, port, exc.__class__.__name__)


# ---------------------------------------------------------------------------
# 自检
# ---------------------------------------------------------------------------
def _item(level, name, value, detail=''):
    return {'level': level, 'name': name, 'value': value, 'detail': detail}


def check_build_env(check_network=True):
    """全面体检：JDK / SDK / Gradle / 模板 / 资源 / 网络。

    返回: 检查项列表，每项形如
        {'level': 'ok' | 'warn' | 'error', 'name': str, 'value': str, 'detail': str}
    """
    items = []

    # --- JDK ---
    major, raw, err = java_version()
    if major is None:
        items.append(_item('error', 'JDK (17+)', '未找到', err))
    elif major < REQUIRED_JDK_MAJOR:
        items.append(_item(
            'error', 'JDK (17+)', raw,
            'AGP 8.7 要求 JDK %d+，当前是 %d。请在 paths_config.py 里把 '
            'JAVA_HOME_DIR 指向 JDK %d 的目录。'
            % (REQUIRED_JDK_MAJOR, major, REQUIRED_JDK_MAJOR)))
    else:
        items.append(_item('ok', 'JDK (17+)', raw, '版本满足要求'))

    java_home, java_src = resolve_java_home()
    items.append(_item('ok' if java_home else 'warn', 'JAVA_HOME', java_home or '未设置', java_src))

    # --- Android SDK ---
    sdk, sdk_src = resolve_android_sdk()
    if not sdk:
        items.append(_item(
            'error', 'Android SDK', '未找到',
            '在 paths_config.py 里填 ANDROID_SDK_DIR，或设系统环境变量 ANDROID_HOME。'))
    elif not os.path.isdir(sdk):
        items.append(_item(
            'error', 'Android SDK', sdk,
            '路径不存在（来源：%s）。请把 ANDROID_SDK_DIR 改成你机器上真实的 SDK 目录。'
            % sdk_src))
    else:
        platforms = os.path.join(sdk, 'platforms')
        prefix = 'android-'
        have = []
        if os.path.isdir(platforms):
            # 目录名形如 android-35 / android-36.1，按主版本号排序
            have = sorted(
                (d for d in os.listdir(platforms)
                 if d.startswith(prefix) and d[len(prefix):].split('.')[0].isdigit()),
                key=lambda d: int(d[len(prefix):].split('.')[0]))
        want = '%s%d' % (prefix, REQUIRED_COMPILE_SDK)
        if want in have:
            items.append(_item('ok', 'Android SDK', sdk,
                               'platform %s 已安装（来源：%s）' % (want, sdk_src)))
        else:
            items.append(_item(
                'warn', 'Android SDK', sdk,
                '没装 platform %s（已装：%s）。用 Android Studio 的 SDK Manager 装一下。'
                % (want, ', '.join(have[-6:]) or '无')))

    # --- Gradle 发行包 ---
    gradle_home, gradle_src = resolve_gradle_user_home()
    items.append(_item('ok', 'GRADLE_USER_HOME', gradle_home or '默认', gradle_src))

    # --- 白包工程模板 ---
    tpl = GAME_TEMPLATE_DIR
    if not os.path.isdir(tpl):
        items.append(_item(
            'error', '白包工程模板', tpl,
            '路径不存在。请把 paths_config.py 的 GAME_TEMPLATE_DIR 改成模板所在目录。'))
    else:
        version, url, complete = gradle_wrapper_info(tpl)
        if complete:
            cached = gradle_dist_cached(version)
            items.append(_item(
                'ok', '白包工程模板', tpl,
                'Gradle 包装器 %s%s' % (version or '?',
                                        '（发行包已缓存）' if cached else '（发行包未缓存，首次运行会自动下载）')))
        else:
            items.append(_item(
                'error', '白包工程模板', tpl,
                '缺少 gradlew / gradle-wrapper.jar —— 没有它跑不了 Gradle 任务。'))

    # --- 打包机模板 ---
    pk = PACKER_TEMPLATE_DIR
    if not os.path.isdir(pk):
        items.append(_item('error', '打包机模板', pk, '路径不存在。'))
    else:
        need = ['build.gradle.kts', 'settings.gradle.kts', 'libs']
        missing = [n for n in need if not os.path.exists(os.path.join(pk, n))]
        if missing:
            items.append(_item('error', '打包机模板', pk, '缺：%s' % ', '.join(missing)))
        else:
            items.append(_item(
                'warn', '打包机模板', pk,
                '完整，但模板本身不带 gradlew 和 libs.versions.toml —— '
                '打包机流程要求目标工程自带这两个。'))

    # --- 资源目录 ---
    for label, path in (('游戏工程根目录', GAME_ROOT_DIR),
                        ('Adsurge csv 目录', AD_CSV_DIR),
                        ('Google 密钥目录', GOOGLE_KEY_DIR)):
        if os.path.isdir(path):
            items.append(_item('ok', label, path, '存在'))
        else:
            items.append(_item(
                'error', label, path,
                '路径不存在 —— 请改 paths_config.py 第 2 组里的对应路径。'))

    if os.path.isfile(PEPK_JAR):
        items.append(_item('ok', 'pepk.jar', PEPK_JAR, '存在'))
    else:
        items.append(_item(
            'error', 'pepk.jar', PEPK_JAR,
            '缺失 —— 谷歌替换签名要用，把 pepk.jar 放到 GOOGLE_KEY_DIR 下。'))

    # --- 网络 ---
    if check_network:
        ok, detail = check_tcp(PRIVATE_MAVEN_HOST, PRIVATE_MAVEN_PORT)
        items.append(_item(
            'ok' if ok else 'error', '私有 Maven 仓库', detail,
            'AppicAd 等内部 SDK 只在这里，打包机工程编译必须能访问'
            if not ok else '内部依赖可正常下载'))

    return items


def format_report(items):
    """把自检结果渲染成人看的文本。"""
    mark = {'ok': '[√]', 'warn': '[!]', 'error': '[×]'}
    lines = []
    for it in items:
        lines.append('%s %-18s %s' % (mark.get(it['level'], '?'), it['name'], it['value']))
        if it.get('detail'):
            lines.append('    %s' % it['detail'])
    n_err = sum(1 for i in items if i['level'] == 'error')
    n_warn = sum(1 for i in items if i['level'] == 'warn')
    lines.append('')
    lines.append('-' * 50)
    lines.append('合计 %d 项：%d 个错误，%d 个警告'
                 % (len(items), n_err, n_warn))
    if n_err:
        lines.append('有错误的项目会让对应功能跑不起来，请按上面的提示处理。')
    else:
        lines.append('环境正常，可以直接用。')
    return '\n'.join(lines)


def summarize(items):
    """给界面状态栏用的一句话结论。"""
    n_err = sum(1 for i in items if i['level'] == 'error')
    n_warn = sum(1 for i in items if i['level'] == 'warn')
    if n_err:
        return '环境自检：%d 个错误待处理' % n_err
    if n_warn:
        return '环境自检：通过（%d 个警告）' % n_warn
    return '环境自检：全部通过'
