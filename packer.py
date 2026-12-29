"""打包机工程模板：把 app_tools/templates/packer_template/ 里的内容，
按目标工程的包名改写后，套到指定工程上。

平移自仓库根目录的 制作打包机工程模板.py，差异：
    1. 模板路径从「脚本所在目录」换成「app_tools/templates/packer_template/」
    2. 不再 print、input，改为返回结构化结果
    3. 全部抛异常而不是 print 一下 return —— GUI 接到 warnings 即可
"""
import os
import re
import shutil
import subprocess

from . import build_env
from .paths_config import (
    ANDROID_APP_BUILD_GRADLE,
    ANDROID_APP_BUILD_GRADLE_KTS,
    ANDROID_APP_JAVA_DIR,
    ANDROID_APP_KOTLIN_DIR,
    ANDROID_APP_LIBS_DIR,
    ANDROID_APP_MANIFEST,
    ANDROID_APP_ASSETS_GAME_DIR,
    ANDROID_APP_STRINGS_XML,
    ANDROID_MODULE_STRINGS_XML,
    ANDROID_GRADLE_CATALOG,
    ANDROID_ROOT_BUILD_GRADLE_KTS,
    ANDROID_SETTINGS_GRADLE_KTS,
    GRADLEW,
    GRADLEW_BAT,
    PACKER_TEMPLATE_DIR,
    TPL_ASSETS,
    TPL_BUILD_GRADLE_KTS,
    TPL_JAVA,
    TPL_LIBS,
    TPL_MANIFEST,
    TPL_PROJECT_GRADLE_KTS,
    TPL_SETTINGS_GRADLE_KTS,
)

try:
    from .paths_config import TPL_RES_STRINGS_XML
except ImportError:
    TPL_RES_STRINGS_XML = os.path.join("res", "values", "strings.xml")


# 模板根：app_tools/templates/packer_template/（实际值在 paths_config.py）
TEMPLATE_DIR = PACKER_TEMPLATE_DIR

# 需要在原工程里被删掉的旧模块（按原脚本）
OLD_MODULES = ('sdk', 'util', 'external')

# 模板的 build.gradle.kts 用 alias(libs.plugins.X) 引用的插件别名，
# 目标工程的 gradle/libs.versions.toml 里必须有这些条目，否则 Gradle 直接报错。
REQUIRED_PLUGIN_ALIASES = (
    'android-application',
    'kotlin-android',
    'kotlin-compose',
    'google-services',
)


def check_project_ready(project_dir):
    """跑之前先看目标工程缺什么。

    返回: [(级别, 说明), ...]  级别 'warn' 或 'error'
    这些是打包机模板的隐藏依赖，缺了不会立刻报在明面上，而是等到 Gradle
    编译时才炸出一堆看不懂的错。这里提前查清楚。
    """
    problems = []

    # 1) Gradle 包装器
    if not (os.path.isfile(os.path.join(project_dir, GRADLEW_BAT))
            or os.path.isfile(os.path.join(project_dir, GRADLEW))):
        problems.append((
            'error',
            '工程里没有 %s / %s —— 无法执行 :app:renameClass 任务。'
            '用 Android Studio 打开一次让它生成包装器，'
            '或从模板工程把 gradlew、gradlew.bat、gradle\\wrapper\\ 拷过来。'
            % (GRADLEW_BAT, GRADLEW)))

    # 2) 版本目录（模板的 build.gradle.kts 靠 alias(libs.plugins.*) 找插件）
    catalog = os.path.join(project_dir, ANDROID_GRADLE_CATALOG)
    if not os.path.isfile(catalog):
        problems.append((
            'error',
            '工程里没有 %s —— 模板的 build.gradle.kts 用 alias(libs.plugins.*) '
            '引用插件，没有版本目录会直接编译失败。请从白包工程模板拷一份过来。'
            % ANDROID_GRADLE_CATALOG))
    else:
        try:
            with open(catalog, encoding='utf-8', errors='ignore') as f:
                text = f.read()
        except OSError:
            text = ''
        section = text.split('[plugins]', 1)[-1] if '[plugins]' in text else ''
        missing = [a for a in REQUIRED_PLUGIN_ALIASES
                   if not re.search(r'^\s*%s\s*=' % re.escape(a), section, re.M)]
        if missing:
            problems.append((
                'error',
                '%s 的 [plugins] 里缺少：%s —— 模板会用到它们。'
                % (ANDROID_GRADLE_CATALOG, ', '.join(missing))))

    # 3) Android SDK
    sdk_dir, sdk_src = build_env.resolve_android_sdk()
    if not sdk_dir:
        problems.append((
            'error',
            '没找到 Android SDK：请在 paths_config.py 里填 ANDROID_SDK_DIR，'
            '或设系统环境变量 ANDROID_HOME。'))
    elif not os.path.isdir(sdk_dir):
        problems.append((
            'error',
            'Android SDK 路径不存在：%s（来源: %s）。请改 paths_config.py 的 ANDROID_SDK_DIR。'
            % (sdk_dir, sdk_src)))

    return problems


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def detect_package(project_dir):
    """从 <project>/app/build.gradle.kts 或 app/build.gradle 里读 namespace / applicationId。"""
    candidates = [
        os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE_KTS),
        os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE),
    ]
    for build_file in candidates:
        if not os.path.isfile(build_file):
            continue
        try:
            with open(build_file, encoding='utf-8', errors='ignore') as f:
                text = f.read()
        except OSError:
            continue
        m = re.search(r'namespace\s*=?\s*["\']([^"\']+)["\']', text)
        if m:
            return m.group(1)
        m = re.search(r'applicationId\s*=?\s*["\']([^"\']+)["\']', text)
        if m:
            return m.group(1)
    raise FileNotFoundError('未在 %s 的 app/build.gradle(.kts) 中找到 namespace 或 applicationId' % project_dir)


def detect_class_prefix(project_dir):
    """从原工程的 app/build.gradle(.kts) 中提取 classPrefixName 的值。

    返回: (clean_prefix, raw_expr) 或 (None, None)
    """
    candidates = [
        os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE_KTS),
        os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE),
    ]
    for bf in candidates:
        if not os.path.isfile(bf):
            continue
        try:
            with open(bf, encoding='utf-8', errors='ignore') as f:
                text = f.read()
        except OSError:
            continue

        # 1. 匹配 classPrefixName = arrayOf(...)
        m = re.search(r'classPrefixName\s*=\s*arrayOf\(([^)]*)\)', text)
        if m:
            raw = m.group(1).strip()
            m_str = re.search(r'["\']([^"\']+)["\']', raw)
            clean = m_str.group(1) if m_str else raw
            return clean, raw

        # 2. 匹配 Groovy 列表: classPrefixName = [...]
        m_list = re.search(r'classPrefixName\s*=\s*\[([^\]]*)\]', text)
        if m_list:
            raw = m_list.group(1).strip()
            m_str = re.search(r'["\']([^"\']+)["\']', raw)
            clean = m_str.group(1) if m_str else raw
            return clean, raw

        # 3. 匹配字符串: classPrefixName = "..."
        m_direct = re.search(r'classPrefixName\s*=\s*["\']([^"\']+)["\']', text)
        if m_direct:
            clean = m_direct.group(1)
            return clean, f'"{clean}"'

    return None, None


def _render_template(package_name, jks_basename=None, class_prefix_clean=None, class_prefix_raw=None):
    """把 build.gradle.kts 模板里的 namespace / applicationId / storeFile / classPrefixName
    全部按包名和原工程配置重写；jks_basename 给空就用 <包名>.jks（原脚本默认）。"""
    src = os.path.join(TEMPLATE_DIR, TPL_BUILD_GRADLE_KTS)
    if not os.path.isfile(src):
        raise FileNotFoundError('模板缺 build.gradle.kts：%s' % src)
    with open(src, encoding='utf-8') as f:
        text = f.read()
    jks = jks_basename if jks_basename else (package_name + '.jks')
    text = re.sub(r'namespace\s*=\s*"[^"]+"',
                  'namespace = "%s"' % package_name, text)
    text = re.sub(r'applicationId\s*=\s*"[^"]+"',
                  'applicationId = "%s"' % package_name, text)
    text = re.sub(r'storeFile\s*=\s*file\("([^"]+\.jks)"\)',
                  'storeFile = file("%s")' % jks, text)

    # 替换 classPrefixName = arrayOf("ResGuardName") 中的 ResGuardName
    if class_prefix_clean or class_prefix_raw:
        if 'ResGuardName' in text:
            if class_prefix_raw and (',' in class_prefix_raw or not class_prefix_clean):
                text = text.replace('"ResGuardName"', class_prefix_raw)
            elif class_prefix_clean:
                text = text.replace('ResGuardName', class_prefix_clean)
        else:
            replace_to = class_prefix_raw if class_prefix_raw else ('"%s"' % class_prefix_clean)
            text = re.sub(
                r'classPrefixName\s*=\s*arrayOf\([^)]*\)',
                'classPrefixName = arrayOf(%s)' % replace_to,
                text
            )
    return text


def _copy_libs(project_dir):
    src = os.path.join(TEMPLATE_DIR, TPL_LIBS)
    if not os.path.isdir(src):
        raise FileNotFoundError('模板缺 libs/ 目录：%s' % src)
    dst = os.path.join(project_dir, ANDROID_APP_LIBS_DIR)
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def _copy_java(project_dir, package_name):
    src = os.path.join(TEMPLATE_DIR, TPL_JAVA)
    if not os.path.isdir(src):
        return []                       # 模板里没 Java 文件就跳过

    # 1. 先把目标工程里面的原有类删掉（清理 java 目录及 kotlin 目录）
    java_root = os.path.join(project_dir, ANDROID_APP_JAVA_DIR)
    if os.path.exists(java_root):
        shutil.rmtree(java_root)

    kotlin_root = os.path.join(project_dir, ANDROID_APP_KOTLIN_DIR)
    if os.path.exists(kotlin_root):
        shutil.rmtree(kotlin_root)

    # 2. 重新创建包路径并将模板 Java 类拷贝过去
    pkg_path = package_name.replace('.', '/')
    dst_dir = os.path.join(java_root, pkg_path)
    os.makedirs(dst_dir, exist_ok=True)
    written = []
    for name in os.listdir(src):
        if not name.endswith('.java'):
            continue
        with open(os.path.join(src, name), encoding='utf-8') as f:
            text = f.read()
        # 原模板里写的是 ${applicationId}（拼错），直接按字面量替换
        text = text.replace('${applicationId}', package_name)
        out = os.path.join(dst_dir, name)
        with open(out, 'w', encoding='utf-8') as fh:
            fh.write(text)
        written.append(out)
    return written


_XML_COMMENT_RE = re.compile(r'<!--.*?-->', re.DOTALL)
_ACTIVITY_BLOCK_RE = re.compile(
    r'<!--.*?-->|<activity\b[^>]*?/>|(<activity\b)([^>]*?)(?<!/)(>)(.*?)(</activity>)',
    re.DOTALL,
)
_INTENT_FILTER_RE = re.compile(
    r'<!--.*?-->|<intent-filter\b[^>]*>(.*?)</intent-filter>',
    re.DOTALL,
)
_ORIENTATION_ATTR_RE = re.compile(r'(android:screenOrientation\s*=\s*)(["\'])([^"\']*)(\2)')


def _is_launcher_activity_body(body: str) -> bool:
    for fm in _INTENT_FILTER_RE.finditer(body or ''):
        if fm.group(1) is None:
            continue
        inner = _XML_COMMENT_RE.sub('', fm.group(1))
        if 'android.intent.action.MAIN' in inner and 'android.intent.category.LAUNCHER' in inner:
            return True
    return False


def detect_manifest_landscape(project_dir: str) -> bool:
    """检测工程 AndroidManifest.xml 的启动 Activity 是否已设置为 landscape。"""
    manifest_path = os.path.join(project_dir or '', ANDROID_APP_MANIFEST)
    if not os.path.isfile(manifest_path):
        return False
    try:
        with open(manifest_path, encoding='utf-8', errors='ignore') as f:
            text = f.read()
    except OSError:
        return False
    for m in _ACTIVITY_BLOCK_RE.finditer(text):
        if m.group(1) is None:
            continue
        if _is_launcher_activity_body(m.group(4)):
            om = _ORIENTATION_ATTR_RE.search(m.group(2))
            return bool(om and om.group(3).strip().lower() == 'landscape')
    return False


def set_manifest_landscape(manifest_path: str) -> tuple[bool, bool, str]:
    """给 AndroidManifest.xml 中含 MAIN/LAUNCHER intent-filter 的 activity 写入横屏属性。

    返回: (found, changed, message)
    """
    if not manifest_path or not os.path.isfile(manifest_path):
        return False, False, f'未找到 AndroidManifest.xml：{manifest_path}'

    with open(manifest_path, encoding='utf-8') as f:
        text = f.read()

    found = False
    changed = False
    status_msg = ''

    def _patch(match):
        nonlocal found, changed, status_msg
        if match.group(1) is None or found or not _is_launcher_activity_body(match.group(4)):
            return match.group(0)
        found = True
        head, attrs, close_gt, body, end_tag = match.groups()
        om = _ORIENTATION_ATTR_RE.search(attrs)
        if om:
            old_val = om.group(3)
            if old_val.strip().lower() == 'landscape':
                status_msg = '启动 Activity 已是 android:screenOrientation="landscape"，无需改动'
                return match.group(0)
            new_attrs = _ORIENTATION_ATTR_RE.sub(r'\1"landscape"', attrs, count=1)
            changed = True
            status_msg = f'启动 Activity 的 android:screenOrientation 已从 "{old_val}" 改为 "landscape"'
            return f'{head}{new_attrs}{close_gt}{body}{end_tag}'

        # 尽量沿用原 <activity> 属性缩进格式
        indent_matches = re.findall(r'\n([ \t]+)(?=android:|tools:)', attrs)
        if indent_matches:
            indent = indent_matches[-1]
            new_attrs = f'{attrs.rstrip()}\n{indent}android:screenOrientation="landscape"'
        else:
            new_attrs = f'{attrs} android:screenOrientation="landscape"'
        changed = True
        status_msg = '已为启动 Activity 添加 android:screenOrientation="landscape"'
        return f'{head}{new_attrs}{close_gt}{body}{end_tag}'

    new_text = _ACTIVITY_BLOCK_RE.sub(_patch, text)
    if not found:
        return False, False, 'AndroidManifest.xml 中未找到包含 MAIN / LAUNCHER intent-filter 的 <activity>'

    if changed:
        with open(manifest_path, 'w', encoding='utf-8') as fh:
            fh.write(new_text)
    return True, changed, status_msg


def apply_manifest_landscape(project_dir: str) -> dict:
    """独立给现有工程写入横屏属性（不重跑打包模板与 Gradle）。"""
    clean = (project_dir or '').strip().strip('"').strip("'")
    if not clean or not os.path.isdir(clean):
        return {'ok': False, 'changed': False, 'message': f'目录不存在：{clean}'}
    manifest_path = os.path.join(clean, ANDROID_APP_MANIFEST)
    try:
        found, changed, msg = set_manifest_landscape(manifest_path)
    except Exception as exc:
        return {'ok': False, 'changed': False, 'message': str(exc)}
    return {'ok': found, 'changed': changed, 'message': msg, 'path': manifest_path}


def _copy_manifest(project_dir, package_name):
    src = os.path.join(TEMPLATE_DIR, TPL_MANIFEST)
    if not os.path.isfile(src):
        return None
    dst = os.path.join(project_dir, ANDROID_APP_MANIFEST)
    with open(src, encoding='utf-8') as f:
        text = f.read()
    text = text.replace('${applicationId}', package_name)
    with open(dst, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return dst


def _copy_assets(project_dir):
    src = os.path.join(TEMPLATE_DIR, TPL_ASSETS)
    if not os.path.isdir(src):
        return None
    dst = os.path.join(project_dir, ANDROID_APP_ASSETS_GAME_DIR)
    os.makedirs(dst, exist_ok=True)
    for item in os.listdir(src):
        s = os.path.join(src, item)
        d = os.path.join(dst, item)
        if os.path.isdir(s):
            if os.path.exists(d):
                shutil.rmtree(d)
            shutil.copytree(s, d)
        else:
            shutil.copy2(s, d)
    return dst


def _copy_project_gradle(project_dir):
    src = os.path.join(TEMPLATE_DIR, TPL_PROJECT_GRADLE_KTS)
    if not os.path.isfile(src):
        return None
    dst = os.path.join(project_dir, ANDROID_ROOT_BUILD_GRADLE_KTS)
    shutil.copy2(src, dst)
    return dst


def _replace_settings_gradle(project_dir, app_name):
    src = os.path.join(TEMPLATE_DIR, TPL_SETTINGS_GRADLE_KTS)
    if not os.path.isfile(src):
        return None
    dst = os.path.join(project_dir, ANDROID_SETTINGS_GRADLE_KTS)
    with open(src, encoding='utf-8') as f:
        text = f.read()
    text = text.replace('应用名称', app_name)
    with open(dst, 'w', encoding='utf-8') as fh:
        fh.write(text)
    return dst


def _merge_strings_xml(project_dir):
    """检查原工程的 strings.xml，如果没有模板 res/values/strings.xml 里的内容，则拷贝/合并进去。

    返回: (target_strings_path, [added_name, ...])
    """
    src = os.path.join(TEMPLATE_DIR, TPL_RES_STRINGS_XML)
    if not os.path.isfile(src):
        return None, []

    with open(src, 'r', encoding='utf-8') as f:
        tpl_content = f.read()

    # 匹配 <string name="...">...</string> 或自闭合 <string name="..." /> 等资源项
    pattern = re.compile(
        r'(<(?:string|color|dimen|style|plurals|string-array)\s+[^>]*name=[\'"]([^\'"]+)[\'"][^>]*>.*?</(?:string|color|dimen|style|plurals|string-array)>|'
        r'<(?:string|color|dimen|style)\s+[^>]*name=[\'"]([^\'"]+)[\'"][^>]*/>)',
        re.DOTALL
    )
    tpl_items = []
    for m in pattern.finditer(tpl_content):
        name = m.group(2) or m.group(3)
        tag = m.group(1).strip()
        tpl_items.append((name, tag))

    if not tpl_items:
        return None, []

    # 确定目标工程的 strings.xml 路径（优先 app/src/main/res/values/strings.xml）
    dst = os.path.join(project_dir, ANDROID_APP_STRINGS_XML)
    if not os.path.isfile(dst):
        alt = os.path.join(project_dir, ANDROID_MODULE_STRINGS_XML)
        if os.path.isfile(alt):
            dst = alt

    # 若原工程不存在 strings.xml，直接创建并写入模板中的资源
    if not os.path.isfile(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'w', encoding='utf-8') as f:
            f.write(tpl_content)
        return dst, [name for name, _ in tpl_items]

    # 原工程已存在 strings.xml，检查缺少的条目
    with open(dst, 'r', encoding='utf-8', errors='ignore') as f:
        target_content = f.read()

    missing = []
    for name, tag in tpl_items:
        check_p = re.compile(r'<[a-zA-Z0-9_-]+\s+[^>]*name=[\'"]' + re.escape(name) + r'[\'"]')
        if not check_p.search(target_content):
            missing.append((name, tag))

    if not missing:
        return dst, []

    # 将缺少的字符串插入到 </resources> 之前
    insert_str = '\n'.join('    ' + tag for _, tag in missing)
    close_m = re.search(r'</resources\s*>', target_content, re.IGNORECASE)
    if close_m:
        idx = close_m.start()
        prefix = target_content[:idx].rstrip()
        suffix = target_content[idx:]
        new_content = prefix + '\n\n' + insert_str + '\n' + suffix
    else:
        new_content = target_content.rstrip() + '\n<resources>\n' + insert_str + '\n</resources>\n'

    with open(dst, 'w', encoding='utf-8') as f:
        f.write(new_content)

    return dst, [name for name, _ in missing]


def _delete_old_modules(project_dir):
    removed = []
    for m in OLD_MODULES:
        p = os.path.join(project_dir, m)
        if os.path.exists(p):
            shutil.rmtree(p)
            removed.append(p)
    return removed


from .gradle_util import run_gradle_task


# ---------------------------------------------------------------------------
# GUI / CLI 共用入口
# ---------------------------------------------------------------------------
def packer_run(project_dir, app_name=None, jks_basename=None, log=None, run_gradle=True, landscape=False):
    """把模板套到工程上。

    project_dir:  Android 工程根目录（要有 app/build.gradle.kts）
    app_name:     写到 settings.gradle.kts 里的应用名；空就用目录名
    jks_basename: 写到 build.gradle.kts 的 jks 文件名；空就用 <包名>.jks
    log:          可选回调 (text: str) -> None；用于 CLI 实时打印
    run_gradle:   是否在文件替换完成后执行 Gradle :app:renameClass 任务（默认 True）

    返回：
        {'package': str,
         'app_name': str,
         'wrote':   [(path, kind, summary), ...],   # 改写/复制的文件
         'removed': [path, ...],                     # 删掉的旧模块
         'warnings': [str, ...],                     # 没模板就跳过的部分
         'gradle_result': dict}                      # Gradle 任务执行结果
    """
    log = log or (lambda _t: None)
    out = {'package': '', 'app_name': '', 'wrote': [], 'removed': [],
           'warnings': [], 'gradle_result': None}

    project_dir = project_dir.strip().strip('"').strip("'")
    if not project_dir:
        raise ValueError('工程目录不能为空')
    if not os.path.isdir(project_dir):
        raise FileNotFoundError('工程目录不存在：%s' % project_dir)
    if not os.path.isdir(TEMPLATE_DIR):
        raise FileNotFoundError('模板目录不存在：%s' % TEMPLATE_DIR)

    package_name = detect_package(project_dir)
    out['package'] = package_name
    log('检测到包名：%s' % package_name)

    # 0) 开工前先看目标工程缺什么（包装器 / 版本目录 / SDK）
    problems = check_project_ready(project_dir)
    blocking = False
    for level, msg in problems:
        if level == 'error':
            blocking = True
            out['warnings'].append('[缺少] ' + msg)
        else:
            out['warnings'].append('[注意] ' + msg)
        log('[%s] %s' % ('错误' if level == 'error' else '注意', msg))

    # SDK 路径：工程里已有的 local.properties 如果指向不存在的目录，就按配置改掉
    fix_msg = build_env.ensure_local_properties(project_dir)
    if fix_msg:
        out['warnings'].append('[SDK] ' + fix_msg)
        log(fix_msg)

    prefix_clean, prefix_raw = detect_class_prefix(project_dir)
    if prefix_clean or prefix_raw:
        log('检测到 classPrefixName：%s' % (prefix_clean or prefix_raw))
    else:
        out['warnings'].append('原工程未检测到 classPrefixName 配置，保留模板默认值')

    app_name = (app_name or '').strip() or os.path.basename(
        os.path.normpath(project_dir))
    out['app_name'] = app_name

    # 1) build.gradle.kts —— 重写
    text = _render_template(package_name, jks_basename, prefix_clean, prefix_raw)
    gradle = os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE_KTS)
    with open(gradle, 'w', encoding='utf-8') as fh:
        fh.write(text)
    summary_extra = ('，classPrefixName → %s' % (prefix_clean or prefix_raw)) if (prefix_clean or prefix_raw) else ''
    out['wrote'].append((gradle, 'build.gradle.kts', 'namespace / '
                         'applicationId / storeFile%s 已按配置重写' % summary_extra))
    log('已写入 %s' % gradle)

    # 2) libs
    libs = _copy_libs(project_dir)
    out['wrote'].append((libs, 'libs/', '模板 libs/ 整目录复制到 app/libs'))
    log('已复制 libs 到 %s' % libs)

    # 3) Java
    java_files = _copy_java(project_dir, package_name)
    if java_files:
        out['wrote'].append((os.path.dirname(java_files[0]), 'Java/',
                             '已清空原工程类，%d 个模板 .java 写到包路径下' % len(java_files)))
        log('已清空原工程类，复制了 %d 个模板 Java 文件' % len(java_files))
    else:
        out['warnings'].append('模板里没有 Java/ 目录，跳过')

    # 4) AndroidManifest
    manifest = _copy_manifest(project_dir, package_name)
    if manifest:
        manifest_summary = '已替换，${applicationId} → %s' % package_name
        if landscape:
            found, _changed, land_msg = set_manifest_landscape(manifest)
            if found:
                manifest_summary += '；%s' % land_msg
                log(land_msg)
            else:
                out['warnings'].append(land_msg)
                log('警告：%s' % land_msg)
        out['wrote'].append((manifest, 'AndroidManifest.xml', manifest_summary))
        log('已替换 AndroidManifest.xml')
    else:
        out['warnings'].append('模板里没有 AndroidManifest.xml，跳过')

    # 5) 根 build.gradle.kts（来自 ProjectGradle/）
    proj = _copy_project_gradle(project_dir)
    if proj:
        out['wrote'].append((proj, 'build.gradle.kts',
                             '模板 ProjectGradle/build.gradle.kts 已覆盖'))
    else:
        out['warnings'].append('模板里没有 ProjectGradle/build.gradle.kts，跳过')

    # 6) assets
    assets = _copy_assets(project_dir)
    if assets:
        out['wrote'].append((assets, 'assets/game/',
                             '模板 assets/ 合并到 app/src/main/assets/game'))
    else:
        out['warnings'].append('模板里没有 assets/ 目录，跳过')

    # 7) settings.gradle.kts
    settings = _replace_settings_gradle(project_dir, app_name)
    if settings:
        out['wrote'].append((settings, 'settings.gradle.kts',
                             '已替换，「应用名称」 → %s' % app_name))
    else:
        out['warnings'].append('模板里没有 settings.gradle.kts，跳过')

    # 8) strings.xml
    strings_file, added_strings = _merge_strings_xml(project_dir)
    if strings_file and added_strings:
        out['wrote'].append((strings_file, 'strings.xml',
                             '已补充 %d 个模板字符串（%s）' % (
                                 len(added_strings), ', '.join(added_strings))))
        log('已补充 strings.xml 模板字符串: %s' % ', '.join(added_strings))
    elif strings_file:
        log('原工程 strings.xml 已包含模板全部配置，无需补充')
    else:
        out['warnings'].append('模板里没有 res/values/strings.xml，跳过')

    # 9) 删旧模块
    removed = _delete_old_modules(project_dir)
    out['removed'] = removed
    for r in removed:
        out['wrote'].append((r, '已删旧模块', ''))
        log('已删除旧模块 %s' % r)

    # 10) 执行 Gradle 任务 :app:renameClass
    if run_gradle and blocking:
        reason = '；'.join(msg for level, msg in problems if level == 'error')
        out['warnings'].append(
            '已跳过 Gradle 任务 :app:renameClass —— 工程缺少必要文件，补齐后重新执行即可。')
        log('已跳过 Gradle 任务 :app:renameClass（工程缺少必要文件）')
        out['gradle_result'] = {
            'success': False,
            'returncode': -1,
            'output': ('已跳过 Gradle 任务 :app:renameClass。\n\n'
                       '原因（补齐后再执行一次即可）：\n  · %s\n\n'
                       '文件替换部分已经完成，不受影响。' % reason),
            'command': ':app:renameClass',
        }
    elif run_gradle:
        log('正在执行 Gradle 任务 :app:renameClass...')
        try:
            gr = run_gradle_task(project_dir, ':app:renameClass', log=log)
            out['gradle_result'] = gr
            if gr['success']:
                out['wrote'].append((
                    project_dir,
                    'Gradle: :app:renameClass',
                    '执行成功 [BUILD SUCCESSFUL] (类名混淆重命名已完成)'
                ))
            else:
                out['warnings'].append(
                    f"Gradle 任务 :app:renameClass 执行失败 (退出码 {gr['returncode']})"
                )
                out['wrote'].append((
                    project_dir,
                    'Gradle: :app:renameClass (失败)',
                    f"退出码 {gr['returncode']}，详情见「Gradle 日志」"
                ))
        except Exception as exc:
            err_msg = f"执行 Gradle 任务 :app:renameClass 异常: {exc}"
            out['warnings'].append(err_msg)
            out['gradle_result'] = {
                'success': False,
                'returncode': -1,
                'output': str(exc),
                'command': ':app:renameClass',
            }

    log('完成。')
    return out


# ---------------------------------------------------------------------------
# 给 GUI 的 pipeline 包装
# ---------------------------------------------------------------------------
def packer_pipeline(text, _template_text='', progress_cb=None, landscape=False):
    """GUI / CLI pipeline：text = 游戏名称或工程根目录。"""
    raw_input = (text or '').strip().strip('"').strip("'")
    if not raw_input:
        return {
            'panes': [('说明', _HELP), ('警告', '工程目录是空的')],
            'warnings': ['工程目录是空的 —— 输入游戏名称或 Android 工程根目录'],
            'package': '',
            'target_dir': '',
            'alert': '',
            'notice': '',
        }

    if os.path.isdir(raw_input):
        project_dir = os.path.normpath(raw_input)
    else:
        from .version_bump import resolve_project_dir
        try:
            resolved_path, _matched = resolve_project_dir(raw_input)
            project_dir = os.path.normpath(str(resolved_path))
        except Exception as exc:
            return {
                'panes': [('说明', _HELP), ('错误', str(exc))],
                'warnings': [str(exc)],
                'package': '',
                'target_dir': '',
                'alert': '',
                'notice': '',
            }

    def _log(msg):
        if progress_cb:
            if '检测到' in msg:
                progress_cb(15, 100, msg)
            elif '已写入' in msg:
                progress_cb(35, 100, msg)
            elif 'libs' in msg:
                progress_cb(50, 100, msg)
            elif 'Java' in msg:
                progress_cb(65, 100, msg)
            elif 'strings.xml' in msg:
                progress_cb(75, 100, msg)
            elif 'Gradle' in msg:
                progress_cb(85, 100, msg)
            elif '完成' in msg:
                progress_cb(100, 100, msg)

    try:
        result = packer_run(project_dir, log=_log, landscape=bool(landscape))
    except Exception as exc:
        return {
            'panes': [('说明', _HELP), ('错误', str(exc))],
            'warnings': [str(exc)],
            'package': '',
            'target_dir': project_dir if os.path.isdir(project_dir) else '',
            'alert': '执行失败：%s' % exc,   # 走横幅
            'notice': '',
        }

    panes = [
        ('结果', _format_result(result)),
    ]
    if result.get('gradle_result') and result['gradle_result'].get('output'):
        panes.append(('Gradle 日志', result['gradle_result']['output']))
    panes.append(('警告', '\n\n'.join('%d. %s' % (i, w)
                                     for i, w in enumerate(result['warnings'], 1))
                 if result['warnings'] else '无'))

    alert = ''
    if any(':app:renameClass 执行失败' in w for w in result.get('warnings', [])):
        alert = '文件替换完成，但 Gradle 任务 :app:renameClass 执行失败，请查看「Gradle 日志」'

    return {
        'panes': panes,
        'warnings': result['warnings'],
        'package': result['package'],
        'target_dir': project_dir,
        'alert': alert,
        'notice': '工程模板生成完成' if not alert else 'Gradle 任务失败',
    }


_HELP = """\
「打包机工程模板」用法

    1. 选一个 Android 工程（要有 app/build.gradle.kts，里面写明 namespace）
    2. 把工程根目录粘到输入框（绝对路径）
    3. 点「转换 → 生成 JSON」… 对，这页是「生成模板」；点它就执行

目标工程必须自带（模板不提供，缺了会在开工前就提示）：
    • gradlew / gradlew.bat + gradle\\wrapper\\   —— 跑 :app:renameClass 用
    • gradle\\libs.versions.toml                  —— 模板用 alias(libs.plugins.*) 找插件
    • app/build.gradle.kts 里写明 namespace

会做的事（与原 制作打包机工程模板.py 一致）：
    • 读 app/build.gradle.kts 里的 namespace 作为包名
    • 用模板的 build.gradle.kts 覆盖 app/build.gradle.kts，namespace /
      applicationId / storeFile 全部按包名重写
    • 把模板的 libs/ 整目录复制到 app/libs（已存在则先删）
    • 把模板的 Java/ 下的 .java 写到 app/src/main/java/<包路径>/ 里
      （${applicationId} 占位符替换为包名）
    • 用模板的 AndroidManifest.xml 替换 app/src/main/AndroidManifest.xml
    • 把模板 ProjectGradle/build.gradle.kts 拷到工程根
    • 把模板 assets/ 合并到 app/src/main/assets/game
    • 检查原工程 strings.xml，自动补充模板 res/values/strings.xml 里的缺失字符串
    • 用模板的 settings.gradle.kts 替换工程根的，「应用名称」替换为工程目录名
    • 删掉工程根下旧的 sdk/、util、external/ 三个模块
    • 按本机 Android SDK 修正 local.properties 里的 sdk.dir
    • 自动执行 Gradle 任务 :app:renameClass（类名混淆重命名）

模板路径：%s
""" % TEMPLATE_DIR


def _format_result(r):
    lines = ['=' * 60, '打包机工程模板生成完成', '=' * 60, '']
    lines.append('包名   : %s' % r['package'])
    lines.append('应用名 : %s' % r['app_name'])
    lines.append('模板源 : %s' % TEMPLATE_DIR)
    lines.append('')
    lines.append('-' * 60)
    lines.append('改动 (%d 项)' % len(r['wrote']))
    lines.append('-' * 60)
    for path, kind, summary in r['wrote']:
        if not summary:
            continue
        lines.append('【%s】' % kind)
        lines.append('  %s' % path)
        lines.append('  %s' % summary)
        lines.append('')
    if r['removed']:
        lines.append('-' * 60)
        lines.append('删除旧模块 (%d)' % len(r['removed']))
        lines.append('-' * 60)
        for p in r['removed']:
            lines.append('  ' + p)
        lines.append('')

    if r.get('gradle_result'):
        lines.append('-' * 60)
        lines.append('Gradle 任务执行')
        lines.append('-' * 60)
        gr = r['gradle_result']
        status = '成功 [BUILD SUCCESSFUL]' if gr.get('success') else f"失败 (退出码 {gr.get('returncode')})"
        lines.append('任务名 : :app:renameClass')
        lines.append('命令   : %s' % gr.get('command', ''))
        lines.append('状态   : %s' % status)
        if not gr.get('success'):
            lines.append('提示   : 详情可切换至「Gradle 日志」页签查看')
        lines.append('')
    return '\n'.join(lines)


DEFAULT_PACKER_COMMIT_MSG = '打包模板'


def commit_packer_git(project_dir, commit_message=DEFAULT_PACKER_COMMIT_MSG, push=True):
    """在已有的 Git 仓库中执行本地提交：git add -A && git commit -m <msg>，并可选推送远程。

    不自动执行 git init；工作区无改动时跳过 commit（开启 push 时仍会尝试推送）。
    推送失败或无 remote 时保留已完成的本地提交，并通过 warning 字段提示。
    """
    from pathlib import Path
    from .version_bump import get_git_root, run_git

    clean = (project_dir or '').strip().strip('"').strip("'")
    if not clean or not os.path.isdir(clean):
        return {'ok': False, 'error': f'目录不存在：{clean}'}

    msg = (commit_message or DEFAULT_PACKER_COMMIT_MSG).strip() or DEFAULT_PACKER_COMMIT_MSG
    try:
        repo_root = get_git_root(Path(clean))
    except FileNotFoundError:
        return {'ok': False, 'error': '未检测到 git 命令，请确认 Git 已安装并加入 PATH'}
    except Exception:
        return {'ok': False, 'error': '当前目录不是 Git 仓库'}

    try:
        is_exact_repo_root = os.path.samefile(str(repo_root), clean)
    except OSError:
        is_exact_repo_root = os.path.normcase(os.path.normpath(str(repo_root))) == os.path.normcase(os.path.normpath(clean))
    if not is_exact_repo_root:
        return {
            'ok': False,
            'error': f'当前目录不是独立的 Git 仓库（检测到上层仓库：{repo_root}），已中止以避免误提交其他工程',
        }

    no_changes = False
    commit_hash = ''
    try:
        status_out = run_git(repo_root, 'status', '--porcelain').stdout.strip()
        if not status_out:
            no_changes = True
        else:
            run_git(repo_root, 'add', '-A')
            run_git(repo_root, 'commit', '-m', msg)
            commit_hash = run_git(repo_root, 'rev-parse', '--short', 'HEAD').stdout.strip()
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}

    pushed = False
    warning = ''
    if push:
        remotes = []
        try:
            remotes = [r.strip() for r in run_git(repo_root, 'remote').stdout.splitlines() if r.strip()]
        except Exception:
            remotes = []

        if not remotes:
            warning = '未检测到 Git 远程仓库，已完成本地提交，跳过推送' if not no_changes else '未检测到 Git 远程仓库，且当前无需要提交的改动'
        else:
            target_remote = 'origin' if 'origin' in remotes else remotes[0]
            try:
                has_upstream = True
                try:
                    run_git(repo_root, 'rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}')
                except Exception:
                    has_upstream = False

                if has_upstream:
                    run_git(repo_root, 'push')
                else:
                    branch = 'master'
                    try:
                        b = run_git(repo_root, 'rev-parse', '--abbrev-ref', 'HEAD').stdout.strip()
                        if b and b != 'HEAD':
                            branch = b
                    except Exception:
                        pass
                    run_git(repo_root, 'push', '-u', target_remote, branch)
                pushed = True
            except Exception as exc:
                prefix = '本地已提交，但推送远程失败' if not no_changes else '当前无新改动，推送远程失败'
                warning = f'{prefix}：{exc}'

    if no_changes and not pushed and not warning:
        message = '当前无需要提交的改动'
    elif no_changes and pushed:
        message = '当前无新改动，已推送到远程仓库'
    elif warning:
        message = warning if no_changes else f'本地已提交：{commit_hash} ({msg}) · {warning}'
    elif pushed:
        message = f'已提交并推送远程：{commit_hash} ({msg})'
    else:
        message = f'已提交本地 Git：{commit_hash} ({msg})'

    return {
        'ok': True,
        'no_changes': no_changes,
        'pushed': pushed,
        'warning': warning,
        'commit_hash': commit_hash,
        'commit_message': msg,
        'repo_root': str(repo_root),
        'message': message,
    }
