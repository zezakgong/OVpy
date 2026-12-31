"""创建游戏白包工程模块。

功能：
1. 校验项目名称与包名；
2. 拷贝模板工程至目标目录（路径见 paths_config.py 的
   GAME_TEMPLATE_DIR / GAME_ROOT_DIR）；
3. 随机生成 3-5 位字母且首字母大写的类名前缀（如 Mind / Abcd / Xyz），写入 app/build.gradle.kts 的 classPrefixName；
4. 重构 Java 源码包路径，移动所有 Java 文件到新包名目录并递归清理旧目录；
5. 替换工程中的包名、工程名、应用名、JKS 引用及 AndroidManifest.xml 的 ${applicationId}；
6. 自动调用 keytool 生成专属 JKS 签名文件并备份至 jks/ 目录；
7. 拷贝并注入 cordova.js 与 JSJava.js 到 assets/game/ 目录下；
8. 自动执行 Gradle 任务 :app:renameClass 完成类名混淆重命名。
"""

import os
import re
import shutil
import string
import subprocess
import sys
import time
import random
import tempfile
import json
import zipfile

from . import build_env
from .gradle_util import run_gradle_task
from .image_util import get_lanczos_resample, open_normalized_image
from .paths_config import (
    ANDROID_APP_ASSETS_GAME_DIR,
    ANDROID_APP_BUILD_GRADLE_KTS,
    ANDROID_APP_DIR,
    ANDROID_APP_JAVA_DIR,
    ANDROID_APP_MANIFEST,
    ANDROID_APP_RES_DIR,
    ANDROID_APP_STRINGS_XML,
    ANDROID_SETTINGS_GRADLE_KTS,
    CORDOVA_DIR,
    GAME_ROOT_DIR,
    GAME_TEMPLATE_DIR,
    JKS_DIR,
    TEMPLATE_COPY_IGNORE,
)

try:
    from .paths_config import GAME_ASSET_DIR
except ImportError:
    GAME_ASSET_DIR = r"G:\GameAsset\2026-11-16"

try:
    from .paths_config import H5_PROJECT_ROOT_DIR
except ImportError:
    H5_PROJECT_ROOT_DIR = r"\\192.168.3.104\ydwxapks\H5工程"

try:
    from .paths_config import GAME_ICON_ROOT_DIR
except ImportError:
    GAME_ICON_ROOT_DIR = r"\\192.168.3.104\ydwxgames\4、海外应用业务\#OV海外\上架素材"

try:
    from .paths_config import INDEX_HTML_FILE
except ImportError:
    INDEX_HTML_FILE = "index.html"

try:
    from .paths_config import CORDOVA_JS_FILE
except ImportError:
    CORDOVA_JS_FILE = "cordova.js"

try:
    from .paths_config import JSJAVA_JS_FILE
except ImportError:
    JSJAVA_JS_FILE = "JSJava.js"

# 路径默认值全部来自 paths_config.py，换机器时只改那个文件。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TEMPLATE_PATH = GAME_TEMPLATE_DIR
DEFAULT_OUTPUT_PATH = GAME_ROOT_DIR
DEFAULT_JKS_BACKUP_DIR = JKS_DIR
DEFAULT_CORDOVA_DIR = CORDOVA_DIR
DEFAULT_GAME_ASSET_DIR = GAME_ASSET_DIR
DEFAULT_H5_PROJECT_ROOT_DIR = H5_PROJECT_ROOT_DIR
DEFAULT_GAME_ICON_ROOT_DIR = GAME_ICON_ROOT_DIR
DEFAULT_GIT_REMOTE_BASE = "https://gitlab.leaping.games/ydwxoverseas/"
DEFAULT_GIT_BRANCH = "master"
DEFAULT_GIT_COMMIT_MSG = "白包工程"

OLD_PACKAGE = "com.guyu.sudoku.logic.quest"
OLD_PACKAGE_PATH = os.path.join("com", "guyu", "sudoku", "logic", "quest")
OLD_PROJECT_NAME = "Game-Templete-1"

# 工程目录名 / Gradle rootProject.name 里不能出现的字符。
# '&' 是最常踩的一个：写进 settings.gradle.kts 的 rootProject.name 之后
# Gradle 工程名带 & 会出问题；Windows 目录名也不允许其中几个。
# 注意：这只影响「工程名」，应用名（桌面图标下面的文字）保留用户原始写法。
_INVALID_PROJECT_CHARS = re.compile(r'[&<>:"/\\|?*]')


def make_writable(path: str):
    """确保文件或目录具有写权限（仅在缺少写位时调用 chmod，避免无谓系统调用）。"""
    if not path:
        return
    try:
        import stat
        st = os.stat(path)
        if not (st.st_mode & stat.S_IWRITE):
            os.chmod(path, st.st_mode | stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def ensure_tree_writable(dir_path: str):
    """递归确保目录及其下所有文件、子目录均可写（os.scandir + 仅修改只读项）。"""
    if not dir_path or not os.path.isdir(dir_path):
        return
    import stat

    stack = [dir_path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        st = entry.stat(follow_symlinks=False)
                        if entry.is_dir(follow_symlinks=False):
                            if not (st.st_mode & stat.S_IWRITE):
                                os.chmod(entry.path, st.st_mode | stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
                            stack.append(entry.path)
                        else:
                            if not (st.st_mode & stat.S_IWRITE):
                                os.chmod(entry.path, st.st_mode | stat.S_IWRITE | stat.S_IREAD)
                    except OSError:
                        pass
        except OSError:
            pass


def safe_copy_file(src: str, dst: str):
    """安全拷贝文件：如果目标文件已存在且为只读，先解除只读属性再拷贝，拷贝后确保目标文件可写。"""
    if os.path.exists(dst):
        make_writable(dst)
    shutil.copy2(src, dst)
    make_writable(dst)


def safe_remove_file(path: str):
    """安全删除文件：即便带有只读属性也能顺利删除。"""
    if os.path.exists(path):
        make_writable(path)
        try:
            os.remove(path)
        except Exception:
            pass


def _rmtree_onerror(func, path, exc_info):
    """shutil.rmtree 错误处理器：遇到只读文件时先赋予写权限再重试删除。"""
    import stat
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except Exception:
        pass


def safe_rmtree(dir_path: str):
    """安全递归删除目录（处理 Windows 只读文件导致 [Errno 13] 的问题）。"""
    if os.path.exists(dir_path):
        ensure_tree_writable(dir_path)
        shutil.rmtree(dir_path, onerror=_rmtree_onerror)


def make_project_dir_name(game_name):
    """把用户填的项目名称转成工程目录名 / Gradle rootProject.name。

    - 去掉 & < > : " / \\ | ? * 这些特殊字符
    - 去掉所有空白（保持原行为：Sudoku Master -> SudokuMaster）
    - 去掉首尾的点，避免出现 "." / ".." 这种目录

    例：'Devour & Evolve' -> 'DevourEvolve'
    """
    name = _INVALID_PROJECT_CHARS.sub('', game_name or '')
    name = re.sub(r'\s+', '', name)
    name = name.strip('.')
    if not name:
        raise ValueError(
            "项目名称去掉特殊字符后就是空的了，请换个名字"
            "（原名: %r）" % (game_name,))
    return name


def escape_android_string(text):
    """把应用名写进 strings.xml 之前先转义。

    strings.xml 是 XML：裸的 '&' 会让 aapt2 直接报解析错误，
    必须写成 '&amp;'（图标下面的文字仍然显示成 '&'）。
    Android 字符串资源里的单双引号同样要转义。
    """
    out = text or ''
    out = out.replace('&', '&amp;')
    out = out.replace('<', '&lt;')
    out = out.replace('>', '&gt;')
    out = out.replace('"', '\\"')
    out = out.replace("'", "\\'")
    return out

def write_app_name(path, name):
    """更新 app_name 并按 Android 字符串和 XML 规则转义。"""
    with open(path, encoding="utf-8", newline="") as source:
        content = source.read()
    pattern = r"""(<string\s+[^>]*?\bname\s*=\s*["']app_name["'][^>]*>).*?(</string\s*>)"""
    updated, count = re.subn(pattern, lambda match: match[1] + escape_android_string(name) + match[2],
                             content, flags=re.DOTALL)
    if count != 1:
        raise ValueError(f"{path} 中应有一个 app_name 字符串，实际找到 {count} 个")
    make_writable(path)
    with open(path, "w", encoding="utf-8", newline="") as target:
        target.write(updated)


# Android 官方标准各档位 Mipmap 分辨率
ANDROID_ICON_DENSITIES = {
    'mipmap-ldpi': (36, 36),
    'mipmap-mdpi': (48, 48),
    'mipmap-hdpi': (72, 72),
    'mipmap-xhdpi': (96, 96),
    'mipmap-xxhdpi': (144, 144),
    'mipmap-xxxhdpi': (192, 192),
}

HELP_TEXT = """【使用说明】
1. 在上方输入框输入：
   - 项目名称：例如 Sudoku Master 或 贪吃蛇大作战
   - 游戏包名：例如 com.example.sudoku
   - 游戏图标（可选）：拖拽图片或选择图标路径
2. 点击「创建工程」或按 Ctrl+Enter，后台自动执行：
   - 拷贝模板工程至目标目录 ({output_root}\\<项目名>)
   - 随机生成 3-5 位首字母大写的类名前缀 (写入 build.gradle.kts 的 classPrefixName)
   - 重构 Java 源码包路径并替换全工程包名
   - 缩放生成全套 6 档位 Android 游戏图标并替换
   - 生成 2048 位专属 JKS 签名并自动备份至 jks/ 目录
   - 拷贝并注入 cordova.js 与 JSJava.js
   - 自动执行 Gradle 任务 :app:renameClass 完成类名混淆重命名
3. 创建完成后，即可直接使用 Android Studio 打开目标工程。
""".format(output_root=GAME_ROOT_DIR)


def generate_class_prefix(min_len=3, max_len=5):
    """随机生成 3-5 个字母，首字母大写，其余小写，用于类名前缀。
    例如: 'Mind', 'Krt', 'Xyza', 'Qwert'。
    """
    length = random.randint(min_len, max_len)
    first_letter = random.choice(string.ascii_uppercase)
    rest_letters = ''.join(random.choices(string.ascii_lowercase, k=length - 1))
    return first_letter + rest_letters


def generate_random_dname_token(length=8):
    """生成用于 keytool dname 的随机字母数字组合"""
    letters_and_digits = string.ascii_letters + string.digits
    return ''.join(random.choices(letters_and_digits, k=length))


def open_directory(path):
    """在操作系统文件资源管理器中打开指定目录"""
    if not path or not os.path.exists(path):
        return False
    norm_path = os.path.normpath(path)
    try:
        if os.name == 'nt':
            os.startfile(norm_path)
            return True
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', norm_path])
            return True
        else:
            subprocess.Popen(['xdg-open', norm_path])
            return True
    except Exception:
        try:
            if os.name == 'nt':
                subprocess.Popen(['explorer', norm_path])
                return True
        except Exception:
            pass
        return False


_SEP_NORM_RE = re.compile(r'[\s_\-:：]+')
_ALNUM_ONLY_RE = re.compile(r'[^a-z0-9\u4e00-\u9fff]+')
_AD_BRIDGE_JS_FILE = 'cordova-ad-bridge.js'
_AD_PLUGIN_LITERAL_RE = re.compile(r'(["\'])[A-Za-z0-9_]*AdPlugin(\1)')


def _normalize_sep_key(name: str) -> str:
    return _SEP_NORM_RE.sub('_', (name or '').strip().lower()).strip('_')


def _normalize_alnum_key(name: str) -> str:
    return _ALNUM_ONLY_RE.sub('', (name or '').strip().lower())


def _find_matching_subdir(root_dir: str, name: str):
    """在 root_dir 下按游戏名查找匹配的子目录（精确 → 忽略大小写 → 空格/下划线/横线归一化 → 纯字母数字）。"""
    clean_name = (name or '').strip()
    clean_root = (root_dir or '').strip().strip('"').strip("'")
    if not clean_name or not clean_root:
        return None
    try:
        if not os.path.isdir(clean_root):
            return None
        exact = os.path.join(clean_root, clean_name)
        if os.path.isdir(exact):
            return os.path.normpath(exact)

        name_lower = clean_name.lower()
        name_sep = _normalize_sep_key(clean_name)
        name_alnum = _normalize_alnum_key(clean_name)

        ci_hit = None
        sep_hit = None
        alnum_hit = None

        with os.scandir(clean_root) as it:
            for entry in it:
                try:
                    if not entry.is_dir():
                        continue
                except OSError:
                    continue
                ename = entry.name
                elower = ename.lower()
                if ci_hit is None and elower == name_lower:
                    ci_hit = entry.path
                    break
                if sep_hit is None and name_sep and _normalize_sep_key(ename) == name_sep:
                    sep_hit = entry.path
                if alnum_hit is None and name_alnum and _normalize_alnum_key(ename) == name_alnum:
                    alnum_hit = entry.path

        hit = ci_hit or sep_hit or alnum_hit
        return os.path.normpath(hit) if hit else None
    except OSError:
        return None


def find_project_icon_file(game_name, icon_root_dir=DEFAULT_GAME_ICON_ROOT_DIR):
    """根据项目名称在图标素材根目录下查找对应的 Icon.jpg / Icon.png 文件。

    查找路径：<icon_root_dir>/<game_name>/(Icon.png | Icon.jpg | icon.png | icon.jpg | ...)
    支持精确匹配，未命中时自动回退忽略大小写与空格/下划线/横线归一化（如 Heroes_Tower ↔ Heroes Tower）。
    返回命中的完整文件路径，未找到或目录不可达时返回 None。
    """
    clean_name = (game_name or "").strip()
    root_dir = (icon_root_dir or "").strip().strip('"').strip("'")
    if not clean_name or not root_dir:
        return None

    project_dir = _find_matching_subdir(root_dir, clean_name)
    if not project_dir:
        return None
    try:
        for fname in ('Icon.png', 'Icon.jpg', 'icon.png', 'icon.jpg',
                      'Icon.jpeg', 'icon.jpeg', 'Icon.webp', 'icon.webp'):
            cand = os.path.join(project_dir, fname)
            if os.path.isfile(cand):
                return os.path.normpath(cand)
    except OSError:
        return None
    return None


def generate_and_replace_icons(source_icon_path, target_res_dir, icon_name='icon.png'):
    """根据源图标生成一套完整的 Android mipmap 图标并替换到目标资源目录。

    参数:
        source_icon_path: 输入图标文件路径（支持 PNG / JPG / JPEG / WEBP 等格式）
        target_res_dir: 目标 app/src/main/res 目录
        icon_name: 输出图标文件名，默认 'icon.png'

    返回:
        list of str: 生成各档位图标的日志信息列表
    """
    if not source_icon_path or not os.path.exists(source_icon_path):
        raise FileNotFoundError(f"指定的图标文件不存在: {source_icon_path}")

    src_img, image_mod = open_normalized_image(source_icon_path)
    w, h = src_img.size
    logs = [f"  [√] 成功读取原图标: {w}x{h} ({os.path.basename(source_icon_path)})"]

    resample = get_lanczos_resample(image_mod)
    try:
        for folder, (target_w, target_h) in ANDROID_ICON_DENSITIES.items():
            folder_path = os.path.join(target_res_dir, folder)
            os.makedirs(folder_path, exist_ok=True)
            dest_file = os.path.join(folder_path, icon_name)
            make_writable(dest_file)

            scaled_img = src_img.resize((target_w, target_h), resample=resample)
            scaled_img.save(dest_file, format="PNG")
            logs.append(f"  [√] 生成 {folder}/{icon_name} ({target_w}x{target_h})")
    finally:
        src_img.close()

    return logs


def parse_game_project_input(text):
    r"""从用户输入中提取项目名称、包名、可选游戏中文名、资源目录与可选游戏图标路径。

    支持格式：
    1. 字典格式: {'game_name': '...', 'game_package': '...', 'game_cn_name': '...', 'game_asset_dir': '...', 'game_icon': '...'}
    2. 键值对格式：
       项目名称：Sudoku Master
       包名：com.test.game
       游戏中文名称：城市特工作战
       游戏资源目录：G:\GameAsset\2026-11-16
       游戏图标：C:\path\to\icon.png
    3. 多行格式
    """
    if isinstance(text, dict):
        return {
            'game_name': str(text.get('game_name') or text.get('name') or text.get('project_name') or '').strip(),
            'game_package': str(text.get('game_package') or text.get('package') or text.get('package_name') or '').strip(),
            'game_cn_name': str(text.get('game_cn_name') or text.get('cn_name') or text.get('game_chinese') or text.get('chinese_name') or '').strip(),
            'game_asset_dir': str(text.get('game_asset_dir') or text.get('asset_dir') or text.get('game_asset_path') or '').strip(),
            'game_icon': str(text.get('game_icon') or text.get('icon') or '').strip(),
        }

    game_name = ""
    game_package = ""
    game_cn_name = ""
    game_asset_dir = ""
    game_icon = ""

    lines = [line.strip() for line in (text or "").splitlines() if line.strip() and not line.strip().startswith('#')]

    pkg_pattern = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')

    for line in lines:
        m_name = re.match(r'^(?:项目名称|游戏名称|工程名称|name|game_name|project_name)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_name:
            game_name = m_name.group(1).strip()
            continue

        m_pkg = re.match(r'^(?:包名|游戏包名|应用包名|package|package_name)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_pkg:
            game_package = m_pkg.group(1).strip()
            continue

        m_cn = re.match(r'^(?:游戏中文名称|游戏中文名|游戏中文|中文名|中文名称|cn_name|game_cn_name)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_cn:
            game_cn_name = m_cn.group(1).strip()
            continue

        m_asset = re.match(r'^(?:游戏资源目录|资源目录|资源路径|game_asset_dir|asset_dir)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_asset:
            game_asset_dir = m_asset.group(1).strip()
            continue

        m_icon_dir = re.match(r'^(?:图标素材目录|图标根目录|图标目录|game_icon_dir|icon_root_dir)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_icon_dir:
            continue

        m_icon = re.match(r'^(?:游戏图标|图标路径|应用图标|图标|icon|game_icon)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_icon:
            game_icon = m_icon.group(1).strip()
            continue

        # 链接中的包名提取
        m_link = re.search(r'id=([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)', line)
        if m_link:
            game_package = m_link.group(1)
            continue

        # 未打标签的行识别
        if not game_package and pkg_pattern.match(line.split()[0]):
            game_package = line.split()[0]
        elif not game_icon and line.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')) and os.path.exists(line):
            game_icon = line
        elif not game_asset_dir and os.path.isdir(line):
            game_asset_dir = line
        elif not game_name:
            game_name = line
        elif not game_cn_name and any('\u4e00' <= ch <= '\u9fff' for ch in line):
            game_cn_name = line

    return {
        'game_name': game_name,
        'game_package': game_package,
        'game_cn_name': game_cn_name,
        'game_asset_dir': game_asset_dir,
        'game_icon': game_icon,
    }


def replace_in_file(file_path, old_str, new_str):
    """安全替换文件中的指定字符串"""
    if not os.path.exists(file_path):
        return False
    try:
        make_writable(file_path)
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        if old_str in content:
            content = content.replace(old_str, new_str)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            return True
        return False
    except Exception as e:
        raise OSError(f"替换文件失败 {file_path}: {e}")


def replace_class_prefix_in_gradle(file_path, new_prefix):
    """替换 build.gradle.kts 中的 classPrefixName 为随机生成的类名前缀。
    匹配: classPrefixName = arrayOf(...)
    """
    if not os.path.exists(file_path):
        return False
    try:
        make_writable(file_path)
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        target_expr = f'classPrefixName = arrayOf("{new_prefix}")'
        # 正则替换 classPrefixName = arrayOf(...)
        pattern = re.compile(r'classPrefixName\s*=\s*arrayOf\([^)]*\)')
        if pattern.search(content):
            new_content = pattern.sub(target_expr, content)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            return True
        # 兜底直接字面值替换
        if 'classPrefixName = arrayOf("Mind")' in content:
            new_content = content.replace('classPrefixName = arrayOf("Mind")', target_expr)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(new_content)
            return True
        return False
    except Exception as e:
        raise OSError(f"替换 classPrefixName 失败 {file_path}: {e}")


def glob_java_files(directory):
    """递归检索目录下所有的 .java 文件"""
    files = []
    for root, _, filenames in os.walk(directory):
        for filename in filenames:
            if filename.endswith(".java"):
                files.append(os.path.join(root, filename))
    return files


def create_keystore(project_path, game_package, backup_dir=DEFAULT_JKS_BACKUP_DIR):
    """使用 keytool 生成专属 JKS 签名并自动备份至 jks/ 目录"""
    app_dir = os.path.join(project_path, ANDROID_APP_DIR)
    os.makedirs(app_dir, exist_ok=True)
    jks_path = os.path.join(app_dir, f"{game_package}.jks")

    keystore_password = "123456qs"
    key_alias = "key0"
    key_password = "123456qs"

    dname = (f"CN={generate_random_dname_token()}, "
             f"OU={generate_random_dname_token()}, "
             f"O={generate_random_dname_token()}, "
             f"L=Unknown, S=Unknown, C=US")

    keytool_args = [
        'keytool',
        '-genkeypair',
        '-v',
        '-keystore', jks_path,
        '-keyalg', 'RSA',
        '-keysize', '2048',
        '-validity', '3650',
        '-alias', key_alias,
        '-storepass', keystore_password,
        '-keypass', key_password,
        '-dname', dname
    ]

    creationflags = 0
    if os.name == 'nt':
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)

    proc = subprocess.run(keytool_args, capture_output=True, text=True, creationflags=creationflags)
    if proc.returncode != 0:
        raise RuntimeError(f"创建签名文件失败 (exit {proc.returncode}): {proc.stderr or proc.stdout}")

    if not os.path.exists(jks_path):
        raise FileNotFoundError(f"keytool 未生成 JKS 文件: {jks_path}")

    # 备份到指定目录
    backup_file = os.path.join(backup_dir, f"{game_package}.jks")
    os.makedirs(backup_dir, exist_ok=True)
    shutil.copy2(jks_path, backup_file)

    return jks_path, backup_file


def copy_and_inject_js(project_path, cordova_dir=DEFAULT_CORDOVA_DIR):
    """拷贝 cordova.js 并向 assets/game/index.html 注入 JSJava.js"""
    cordova_js = os.path.join(cordova_dir, CORDOVA_JS_FILE)
    jsjava_js = os.path.join(cordova_dir, JSJAVA_JS_FILE)
    assets_game = os.path.join(project_path, ANDROID_APP_ASSETS_GAME_DIR)
    target_cordova = os.path.join(assets_game, CORDOVA_JS_FILE)
    target_index = os.path.join(assets_game, INDEX_HTML_FILE)

    messages = []
    if not os.path.exists(cordova_js):
        messages.append(f"警告: 找不到源文件 {cordova_js}，跳过拷贝")
        return messages
    if not os.path.exists(jsjava_js):
        messages.append(f"警告: 找不到源文件 {jsjava_js}，跳过拷贝")
        return messages

    os.makedirs(assets_game, exist_ok=True)

    if not os.path.exists(target_index):
        messages.append(f"跳过: {target_index} 不存在，无需拷贝 JS 文件")
        return messages

    if os.path.exists(target_cordova):
        safe_remove_file(target_cordova)
    safe_copy_file(cordova_js, target_cordova)
    messages.append(f"已拷贝 cordova.js -> {target_cordova}")

    with open(jsjava_js, "r", encoding="utf-8") as f:
        jsjava_content = f.read()

    make_writable(target_index)
    with open(target_index, "r", encoding="utf-8") as f:
        html_content = f.read()

    script_tag = f"<script>{jsjava_content}</script>"
    if "<body>" in html_content:
        html_content = html_content.replace("<body>", f"<body>\n{script_tag}")
    elif "</body>" in html_content:
        html_content = html_content.replace("</body>", f"{script_tag}\n</body>")
    else:
        html_content = html_content + f"\n{script_tag}"

    with open(target_index, "w", encoding="utf-8") as f:
        f.write(html_content)

    messages.append(f"已将 JSJava.js 内容注入到 {target_index}")
    return messages


def find_ad_plugin_class_name(project_path):
    """从工程的 Java 源码目录中解析实际生效的 AdPlugin 类名（例如带有前缀的 UtzwAdPlugin）。"""
    java_dir = os.path.join(project_path, ANDROID_APP_JAVA_DIR)
    if os.path.isdir(java_dir):
        for root, _, files in os.walk(java_dir):
            for f in files:
                if f.endswith("AdPlugin.java"):
                    return f[:-5]
    for root, _, files in os.walk(project_path):
        for f in files:
            if f.endswith("AdPlugin.java"):
                return f[:-5]
    return "AdPlugin"


def find_archiver_cmd():
    """查找系统中可用的 7z/HaoZip 命令行解压工具。"""
    for cmd in ['7z', '7za', 'HaoZipC', 'haozipc']:
        p = shutil.which(cmd)
        if p:
            return p
    candidates = [
        r"D:\software\HaoZip\HaoZipC.exe",
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
        r"C:\Program Files\2345Soft\HaoZip\HaoZipC.exe",
        r"D:\Program Files\7-Zip\7z.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def extract_archive(archive_path, dest_dir):
    """解压压缩包（支持 .zip, .rar, .7z 等格式）到 dest_dir。"""
    ext = os.path.splitext(archive_path)[1].lower()
    if ext == '.zip':
        try:
            with zipfile.ZipFile(archive_path, 'r') as zf:
                zf.extractall(dest_dir)
            return True, "使用原生 zipfile 解压成功"
        except Exception:
            pass

    archiver = find_archiver_cmd()
    if not archiver:
        if ext == '.zip':
            return False, "zipfile 解压失败且未找到 7z/HaoZip 命令行工具"
        return False, f"未检测到 7z.exe 或 HaoZipC.exe 解压工具，无法解压 {ext} 格式压缩包"

    cmd = [archiver, 'x', archive_path, f'-o{dest_dir}', '-y']
    try:
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=creationflags, timeout=120)
        if res.returncode == 0:
            return True, f"使用 {os.path.basename(archiver)} 解压成功"
        err_msg = ""
        for enc in ['gbk', 'utf-8', 'latin-1']:
            try:
                err_msg = (res.stderr or res.stdout).decode(enc, errors='replace')
                break
            except Exception:
                pass
        return False, f"{os.path.basename(archiver)} 解压失败 (退出码 {res.returncode}): {err_msg[:200]}"
    except Exception as exc:
        return False, f"调用解压工具异常: {exc}"


def _find_archive_in_dir(target_dir: str, name: str):
    """在 target_dir 内查找匹配 name 的 .zip / .rar / .7z 压缩包（不区分大小写）。"""
    base = os.path.splitext((name or '').strip())[0]
    if not base or not target_dir or not os.path.isdir(target_dir):
        return None
    for ext in ('.zip', '.rar', '.7z'):
        cand = os.path.join(target_dir, f"{base}{ext}")
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    try:
        targets = {f"{base.lower()}{e}" for e in ('.zip', '.rar', '.7z')}
        for entry in os.listdir(target_dir):
            if entry.lower() in targets:
                full = os.path.join(target_dir, entry)
                if os.path.isfile(full):
                    return os.path.normpath(full)
    except OSError:
        return None
    return None


def _pick_subdir_assets_dir(matched_dir: str) -> str:
    """若命中目录为 Android H5 工程，优先返回其 app/src/main/assets/game 目录。"""
    nested = os.path.join(matched_dir, ANDROID_APP_ASSETS_GAME_DIR)
    if os.path.isdir(nested):
        return os.path.normpath(nested)
    return os.path.normpath(matched_dir)


def _resolve_game_asset_source(primary_dir: str, game_cn_name: str = '',
                               game_name: str = '', fallback_dir: str = ''):
    """按优先级解析游戏资源来源（压缩包或目录）。

    1. 主目录（primary_dir）：先按 game_cn_name 查，未填或未命中再按 game_name 查；
    2. 回退目录（fallback_dir，如 H5工程）：按 game_name（及可选 game_cn_name）查，
       目录匹配支持空格/下划线/横线归一化（如 Heroes Tower -> Heroes_Tower），
       命中 Android H5 工程时自动定位到 app/src/main/assets/game。

    返回: (archive_path, existing_dir, root_used)
    """
    cn = (game_cn_name or '').strip()
    gn = (game_name or '').strip()
    roots = []
    if primary_dir and primary_dir.strip():
        roots.append((primary_dir.strip(), [k for k in (cn, gn) if k]))
    fb = (fallback_dir or '').strip()
    if fb and (not primary_dir or os.path.normcase(os.path.normpath(fb)) != os.path.normcase(os.path.normpath(primary_dir.strip()))):
        roots.append((fb, [k for k in (gn, cn) if k]))

    for root, keys in roots:
        if not os.path.exists(root):
            continue
        seen = set()
        for key in keys:
            kl = key.lower()
            if kl in seen:
                continue
            seen.add(kl)
            arch = _find_archive_in_dir(root, key)
            if arch:
                return arch, None, root
            sub = _find_matching_subdir(root, key)
            if sub:
                return None, _pick_subdir_assets_dir(sub), root
    return None, None, ''


def extract_and_inject_game_assets(target_path, game_cn_name='', asset_dir=None,
                                   cordova_dir=DEFAULT_CORDOVA_DIR, log=None,
                                   game_name='', fallback_asset_dir=None):
    """把游戏资源（压缩包或 H5 工程 assets/game）放入白包工程并完成广告插件适配。

    - 主目录（asset_dir）未命中时，若指定了 fallback_asset_dir（如 H5工程），自动回退查找；
    - 源 assets/game 已含 cordova.js 时直接保留，不再覆盖；
    - 源 assets/game 已含 cordova-ad-bridge.js 时保留源 index.html（不注入 window.platform），
      仅将其中的 'AdPlugin' 替换为当前工程随机生成的 <Prefix>AdPlugin；
    - 否则沿用原有的 cordova.js 拷贝与 window.platform 注入逻辑。
    """
    def _log(msg):
        if log:
            log(msg)

    clean_cn = (game_cn_name or '').strip()
    clean_name = (game_name or '').strip()
    if not clean_cn and not clean_name:
        _log("未指定游戏中文名称或项目名称，跳过资源解压与代码注入")
        return {'success': True, 'skipped': True, 'reason': '未提供游戏中文名称'}

    target_asset_dir = asset_dir.strip() if asset_dir and asset_dir.strip() else DEFAULT_GAME_ASSET_DIR
    fb_dir = (fallback_asset_dir or '').strip() if fallback_asset_dir is not None else ''

    primary_exists = os.path.exists(target_asset_dir)
    fallback_exists = bool(fb_dir and os.path.exists(fb_dir))
    if not primary_exists and not fallback_exists:
        _log(f"资源目录不存在: {target_asset_dir}，跳过解压")
        return {'success': True, 'skipped': True, 'reason': f'资源目录不存在: {target_asset_dir}'}

    # 1. 查找匹配的压缩包或目录（含 H5工程 回退与命名归一化）
    archive_path, existing_dir, matched_root = _resolve_game_asset_source(
        target_asset_dir,
        game_cn_name=clean_cn,
        game_name=clean_name,
        fallback_dir=fb_dir,
    )

    if not archive_path and not existing_dir:
        label = clean_cn or clean_name
        searched = target_asset_dir + (f" / {fb_dir}" if fb_dir else "")
        _log(f"未在资源目录 {searched} 找到 {label} 的压缩包或 H5 工程，跳过资源拷贝")
        return {'success': True, 'skipped': True, 'reason': '未找到匹配的压缩包'}

    if fb_dir and matched_root and os.path.normcase(os.path.normpath(matched_root)) == os.path.normcase(os.path.normpath(fb_dir)):
        _log(f"已回退匹配 H5 工程资源: {archive_path or existing_dir}")

    # 2. 解压或定位游戏内容
    target_assets_game = os.path.join(target_path, ANDROID_APP_ASSETS_GAME_DIR)
    os.makedirs(target_assets_game, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_extract_dir:
        game_src_dir = None
        if archive_path:
            _log(f"正在解压游戏资源包: {os.path.basename(archive_path)}...")
            ok, msg = extract_archive(archive_path, tmp_extract_dir)
            if not ok:
                _log(f"解压失败: {msg}，跳过后续资源拷贝")
                return {'success': False, 'error': msg}
            _log(f"  [√] {msg}")

            # 在解压后的目录中寻找 index.html
            for root, _, files in os.walk(tmp_extract_dir):
                if INDEX_HTML_FILE in files:
                    game_src_dir = root
                    break
        elif existing_dir:
            if os.path.isfile(os.path.join(existing_dir, INDEX_HTML_FILE)):
                game_src_dir = existing_dir
            else:
                for root, _, files in os.walk(existing_dir):
                    if INDEX_HTML_FILE in files:
                        game_src_dir = root
                        break

        if not game_src_dir:
            _log("在资源中未找到 index.html，跳过资源拷贝与注入")
            return {'success': False, 'error': '未找到 index.html'}

        # 3. 拷贝游戏资源文件到 target_assets_game
        _log(f"正在拷贝游戏资源 ({game_src_dir}) -> {target_assets_game}...")
        copied_files = 0
        for item in os.listdir(game_src_dir):
            s = os.path.join(game_src_dir, item)
            d = os.path.join(target_assets_game, item)
            if os.path.isdir(s):
                if os.path.exists(d):
                    safe_rmtree(d)
                shutil.copytree(s, d)
                ensure_tree_writable(d)
            else:
                safe_copy_file(s, d)
            copied_files += 1
        _log(f"  [√] 已将游戏资源 ({copied_files} 项) 拷贝至 assets/game/")

    # 4. 确保 assets/game/ 目录下有 cordova.js（源工程自带则直接保留，不覆盖）
    src_cordova = os.path.join(cordova_dir, CORDOVA_JS_FILE)
    dst_cordova = os.path.join(target_assets_game, CORDOVA_JS_FILE)
    if os.path.isfile(dst_cordova) and os.path.getsize(dst_cordova) > 0:
        _log(f"  [√] 已保留源工程自带 {CORDOVA_JS_FILE}")
    elif os.path.exists(src_cordova):
        safe_copy_file(src_cordova, dst_cordova)
        _log(f"  [√] 已补充 {CORDOVA_JS_FILE} -> {dst_cordova}")

    ad_plugin_class = find_ad_plugin_class_name(target_path)
    _log(f"解析到激励广告插件类名: {ad_plugin_class}")

    # 5. 若包含 cordova-ad-bridge.js（H5 工程模式），保留源 index.html 并仅替换 AdPlugin 类名
    bridge_path = os.path.join(target_assets_game, _AD_BRIDGE_JS_FILE)
    target_index = os.path.join(target_assets_game, INDEX_HTML_FILE)
    if os.path.isfile(bridge_path):
        bridge_patched = 0
        for patch_file in (bridge_path, target_index):
            if not os.path.isfile(patch_file):
                continue
            make_writable(patch_file)
            content = ""
            used_enc = 'utf-8'
            for enc in ('utf-8', 'gbk', 'latin-1'):
                try:
                    with open(patch_file, 'r', encoding=enc) as f:
                        content = f.read()
                    used_enc = enc
                    break
                except UnicodeDecodeError:
                    continue
            if not content:
                continue
            new_content, count = _AD_PLUGIN_LITERAL_RE.subn(
                lambda m: f'{m.group(1)}{ad_plugin_class}{m.group(1)}',
                content,
            )
            if count > 0 and new_content != content:
                with open(patch_file, 'w', encoding=used_enc) as f:
                    f.write(new_content)
                bridge_patched += count
                _log(f"  [√] 已替换 {os.path.basename(patch_file)} 中的 AdPlugin -> {ad_plugin_class} ({count} 处)")
        if bridge_patched == 0:
            _log(f"  [i] 检测到 {_AD_BRIDGE_JS_FILE}，未发现需要替换的 AdPlugin 字面量，保留原文件")
        return {
            'success': True,
            'mode': 'cordova-ad-bridge',
            'archive_path': archive_path or existing_dir,
            'ad_plugin_class': ad_plugin_class,
            'bridge_patched': bridge_patched,
        }

    # 6. 传统模式：修改 assets/game/index.html 注入 cordova.js 与 window.platform 接管激励
    if not os.path.exists(target_index):
        _log(f"目标工程中未找到 {target_index}，跳过代码注入")
        return {'success': True, 'warning': '未找到 index.html'}

    make_writable(target_index)

    html_content = ""
    for enc in ['utf-8', 'gbk', 'latin-1']:
        try:
            with open(target_index, 'r', encoding=enc) as f:
                html_content = f.read()
            break
        except UnicodeDecodeError:
            continue

    if not html_content:
        _log("读取 index.html 失败，跳过代码注入")
        return {'success': False, 'error': '读取 index.html 失败'}

    # 5.1 清除任何残留的错误嵌套（例如曾被误插入 <script src="..."> 内部的 window.platform）
    bad_script_re = re.compile(
        r'(<script[^>]*\bsrc\s*=\s*[\'"][^\'"]*[\'"][^>]*>)\s*window\.platform[\s\S]*?(</script>)',
        re.IGNORECASE
    )
    if bad_script_re.search(html_content):
        html_content = bad_script_re.sub(r'\1\2', html_content)
        _log("  [√] 已清理被误嵌入 <script src=\"...\"> 内部的无效代码块")

    # 5.2 构建极简纯净的 window.platform 脚本定义（与参考工程 CityAgentOps 保持一致）
    platform_js_code = f"""		window.platform = {{
            getInstance() {{
              return this;
            }},

            showReward(callback) {{
              cordova.exec(
                (result) => {{
                  callback(true);
                }},
                (error) => {{
                  callback(false);
                }},
                "{ad_plugin_class}",
                "showRewardAd",
                [],
              );
            }},
          }};"""

    if 'window.platform' in html_content:
        # 如果页面中已经有 window.platform，确保其引用的插件类名与当前工程一致
        html_content = re.sub(r'["\'][A-Za-z0-9_]*AdPlugin["\']', f'"{ad_plugin_class}"', html_content)
        if 'cordova.js' not in html_content:
            if '<body>' in html_content:
                html_content = html_content.replace('<body>', '<body>\n  <script src="cordova.js"></script>', 1)
            elif '<head>' in html_content:
                html_content = html_content.replace('<head>', '<head>\n  <script src="cordova.js"></script>', 1)
            else:
                html_content = '<script src="cordova.js"></script>\n' + html_content
        _log(f"  [√] 已更新 index.html 中的 window.platform 插件类名为 {ad_plugin_class}")
    else:
        # 查找现有的内联 <script> 节点（即不含 src 属性的 script 标签）
        inline_script_match = re.search(r'(<script(?![^>]*\bsrc\b)[^>]*>)([\s\S]*?)(</script>)', html_content, re.IGNORECASE)

        # 检查是否已包含 cordova.js 引用
        has_cordova = ('cordova.js' in html_content)

        if inline_script_match:
            open_tag, script_body, close_tag = inline_script_match.groups()
            new_script_body = script_body.rstrip() + "\n\n" + platform_js_code + "\n    "
            script_block = f"{open_tag}{new_script_body}{close_tag}"
            if not has_cordova:
                script_block = f'    <script src="cordova.js"></script>\n    {script_block.lstrip()}'

            start, end = inline_script_match.span()
            html_content = html_content[:start] + script_block + html_content[end:]
            _log(f"  [√] 已将 window.platform 放入现有 <script type=\"text/javascript\"> 节点中 (插件: {ad_plugin_class})")
        else:
            # 页面中没有内联 script 节点，新建独立 script 节点
            new_block = ""
            if not has_cordova:
                new_block += '  <script src="cordova.js"></script>\n'
            new_block += f'  <script type="text/javascript">\n{platform_js_code}\n  </script>'

            if '</body>' in html_content:
                html_content = html_content.replace('</body>', f"{new_block}\n</body>", 1)
            elif '<body>' in html_content:
                html_content = html_content.replace('<body>', f"<body>\n{new_block}", 1)
            elif '</head>' in html_content:
                html_content = html_content.replace('</head>', f"{new_block}\n</head>", 1)
            else:
                html_content = new_block + '\n' + html_content
            _log(f"  [√] 已向 index.html 注入 window.platform (插件: {ad_plugin_class})")

    with open(target_index, 'w', encoding='utf-8') as f:
        f.write(html_content)

    return {
        'success': True,
        'archive_path': archive_path or existing_dir,
        'ad_plugin_class': ad_plugin_class,
    }


def _escape_java_string(value: str) -> str:
    return value.replace('\\', '\\\\').replace('"', '\\"')


def parse_topon_ad_text(text: str) -> dict:
    """从粘贴的配置文案中提取 应用包名 / TopOn AppID / AppKey / 激励视频广告位 ID。"""
    game_package = ''
    app_id = ''
    app_key = ''
    placement_id = ''

    raw_lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    in_reward_block = False
    for line in raw_lines:
        m_pkg = re.match(
            r'^(?:应用包名|游戏包名|包名|package(?:_name)?)\s*[:：=]\s*(\S+)$',
            line, re.IGNORECASE,
        )
        if m_pkg and not game_package:
            cand = m_pkg.group(1).strip().strip('"').strip("'")
            if _BATCH_PKG_RE.match(cand):
                game_package = cand
                in_reward_block = False
                continue

        if not game_package:
            m_link = re.search(r'[?&]id=([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)', line)
            if m_link:
                game_package = m_link.group(1).strip()
                in_reward_block = False
                continue

        m_id = re.match(r'^(?:应用\s*ID|topon[_\s-]*app[_\s-]*id|app[_\s-]*id)\s*[:：=]\s*(\S+)$', line, re.IGNORECASE)
        if m_id and not app_id:
            app_id = m_id.group(1).strip().strip('"').strip("'")
            in_reward_block = False
            continue

        m_key = re.match(r'^(?:app\s*key|topon[_\s-]*app[_\s-]*key|app[_\s-]*key)\s*[:：=]\s*(\S+)$', line, re.IGNORECASE)
        if m_key and not app_key:
            app_key = m_key.group(1).strip().strip('"').strip("'")
            in_reward_block = False
            continue

        m_inline_rw = re.match(
            r'^(?:外部激励|激励视频广告位|激励视频|激励广告位|激励|reward(?:_placement)?_id|placement_id)\s*[:：=]\s*(\S+)$',
            line, re.IGNORECASE,
        )
        if m_inline_rw and not placement_id:
            placement_id = m_inline_rw.group(1).strip().strip('"').strip("'")
            in_reward_block = False
            continue

        if re.match(r'^(?:外部激励|激励视频广告位|激励视频|激励)$', line, re.IGNORECASE):
            in_reward_block = True
            continue

        if in_reward_block:
            m_next_id = re.match(r'^(?:广告位\s*ID|ID|id)\s*[:：=]\s*(\S+)$', line, re.IGNORECASE)
            if m_next_id and not placement_id:
                placement_id = m_next_id.group(1).strip().strip('"').strip("'")
                in_reward_block = False
                continue
            if not re.match(r'^(?:ID|广告位)', line, re.IGNORECASE):
                in_reward_block = False

        # 独立包名行兜底（例如整行就是 com.example.game）
        if not game_package and _BATCH_PKG_RE.match(line):
            game_package = line

    return {
        'game_package': game_package,
        'topon_app_id': app_id,
        'topon_app_key': app_key,
        'reward_placement_id': placement_id,
    }


def _missing_topon_fields(app_id: str, app_key: str, placement_id: str) -> list:
    missing = []
    if not (app_id or '').strip():
        missing.append('TopOn AppID')
    if not (app_key or '').strip():
        missing.append('TopOn AppKey')
    if not (placement_id or '').strip():
        missing.append('激励视频广告位 ID')
    return missing


def _replace_in_java_candidates(all_java: list, preferred_names: tuple,
                                pattern: re.Pattern, repl_fn) -> str:
    ordered = sorted(
        all_java,
        key=lambda p: 0 if os.path.basename(p).lower() in preferred_names else 1,
    )
    for jf in ordered:
        try:
            with open(jf, 'r', encoding='utf-8') as f:
                content = f.read()
        except OSError:
            continue
        if pattern.search(content):
            new_content = pattern.sub(repl_fn, content, count=1)
            make_writable(jf)
            with open(jf, 'w', encoding='utf-8') as f:
                f.write(new_content)
            return jf
    return ''


def replace_topon_ad_params(project_dir: str, topon_app_id: str, topon_app_key: str,
                            reward_placement_id: str) -> list:
    """在执行 :app:renameClass 前将 TopOn 广告参数写入 MyApp.java 与 ReeardAd.java / RewardAd.java。

    任一必填参数为空，或模板中找不到对应占位语句，均抛出异常中止创建。
    """
    app_id = (topon_app_id or '').strip()
    app_key = (topon_app_key or '').strip()
    placement_id = (reward_placement_id or '').strip()
    missing = _missing_topon_fields(app_id, app_key, placement_id)
    if missing:
        raise ValueError(f"缺少必填 TopOn 广告参数: {'、'.join(missing)}")

    java_root = os.path.join(project_dir, ANDROID_APP_JAVA_DIR)
    all_java = glob_java_files(java_root) if os.path.isdir(java_root) else []
    if not all_java:
        raise RuntimeError(f"未在工程中找到 Java 源码目录: {java_root}")

    init_pattern = re.compile(r'TUSDK\.init\s*\(\s*this\s*,\s*"[^"]*"\s*,\s*"[^"]*"\s*\)')
    init_replacement = f'TUSDK.init(this, "{_escape_java_string(app_id)}", "{_escape_java_string(app_key)}")'
    init_file = _replace_in_java_candidates(
        all_java, ('myapp.java',), init_pattern, lambda _m: init_replacement,
    )
    if not init_file:
        raise RuntimeError(
            "未在模板工程中找到 MyApp.java 的 TUSDK.init(this, \"...\", \"...\") 语句，已中止创建"
        )

    placement_pattern = re.compile(
        r'(public\s+static\s+final\s+String\s+PLACEMENT_ID\s*=\s*)"[^"]*"'
    )
    escaped_pid = _escape_java_string(placement_id)
    reward_file = _replace_in_java_candidates(
        all_java,
        ('reeardad.java', 'rewardad.java'),
        placement_pattern,
        lambda m: f'{m.group(1)}"{escaped_pid}"',
    )
    if not reward_file:
        raise RuntimeError(
            "未在模板工程中找到 ReeardAd.java / RewardAd.java 的 PLACEMENT_ID 语句，已中止创建"
        )

    return [
        f"已更新 {os.path.basename(init_file)}: TUSDK.init(this, \"{app_id}\", \"{app_key[:6]}***\")",
        f"已更新 {os.path.basename(reward_file)}: PLACEMENT_ID = \"{placement_id}\"",
    ]


def _run_git_cmd(repo_dir: str, args: list, timeout: int = 30):
    creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0
    return subprocess.run(
        ['git', *args],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
        creationflags=creationflags,
    )


def init_local_git(project_dir: str, project_name: str,
                      remote_base: str = DEFAULT_GIT_REMOTE_BASE,
                      branch: str = DEFAULT_GIT_BRANCH,
                      commit_message: str = DEFAULT_GIT_COMMIT_MSG,
                      log=None) -> dict:
    """为新建白包工程初始化本地 Git 仓库：init(-b master) / add . / commit / 绑定 origin。

    远程仓库由用户手动创建并推送；任何步骤失败均返回 success=False 供上层记为警告。
    """
    log = log or (lambda _m: None)
    clean_branch = (branch or DEFAULT_GIT_BRANCH).strip() or DEFAULT_GIT_BRANCH
    clean_msg = (commit_message or DEFAULT_GIT_COMMIT_MSG).strip() or DEFAULT_GIT_COMMIT_MSG
    clean_base = (remote_base or '').strip()
    remote_url = f"{clean_base.rstrip('/')}/{project_name}.git" if clean_base else ''

    res = {
        'success': False,
        'branch': clean_branch,
        'commit_message': clean_msg,
        'commit_hash': '',
        'remote_url': remote_url,
        'error': '',
        'output': '',
    }
    outputs = []

    def _fail(msg: str) -> dict:
        res['error'] = msg
        log(f"[!] {msg}")
        res['output'] = '\n'.join(o for o in outputs if o)
        return res

    try:
        p = _run_git_cmd(project_dir, ['init', '-b', clean_branch])
        if p.returncode != 0:
            p = _run_git_cmd(project_dir, ['init'])
            if p.returncode != 0:
                return _fail(f"git init 失败: {(p.stderr or p.stdout).strip()}")
            _run_git_cmd(project_dir, ['checkout', '-B', clean_branch])
        outputs.append((p.stdout or p.stderr or '').strip())
        log(f"[√] 已初始化 Git 仓库（分支: {clean_branch}）")

        p = _run_git_cmd(project_dir, ['add', '.'])
        if p.returncode != 0:
            return _fail(f"git add 失败: {(p.stderr or p.stdout).strip()}")
        log("[√] 已暂存工程文件 (git add .)")

        p = _run_git_cmd(project_dir, ['commit', '-m', clean_msg])
        if p.returncode != 0:
            return _fail(f"git commit 失败: {(p.stderr or p.stdout).strip()}")
        outputs.append((p.stdout or '').strip())
        hp = _run_git_cmd(project_dir, ['rev-parse', '--short', 'HEAD'])
        if hp.returncode == 0:
            res['commit_hash'] = hp.stdout.strip()
        log(f"[√] 已创建首次提交: {res['commit_hash']} ({clean_msg})")

        if remote_url:
            p = _run_git_cmd(project_dir, ['remote', 'add', 'origin', remote_url])
            if p.returncode != 0:
                p = _run_git_cmd(project_dir, ['remote', 'set-url', 'origin', remote_url])
                if p.returncode != 0:
                    return _fail(f"绑定 origin 失败: {(p.stderr or p.stdout).strip()}")
            log(f"[√] 已绑定远程仓库地址: {remote_url}")
        else:
            log("[-] 未配置 Git 仓库前缀，跳过绑定 origin")

        res['success'] = True
        res['output'] = '\n'.join(o for o in outputs if o)
        return res
    except subprocess.TimeoutExpired:
        res['error'] = 'Git 操作超时（请检查 Git 环境或仓库配置）'
        log(f"[!] {res['error']}")
        res['output'] = '\n'.join(outputs)
        return res
    except FileNotFoundError:
        res['error'] = '未检测到 git 命令，请确认 Git 已安装并加入 PATH'
        log(f"[!] {res['error']}")
        return res
    except Exception as exc:
        res['error'] = f"Git 异常: {exc}"
        log(f"[!] {res['error']}")
        res['output'] = '\n'.join(outputs)
        return res


_HTML_LANDSCAPE_RE = re.compile(
    r'id\s*=\s*["\']rotdevice["\']|<meta[^>]+name\s*=\s*["\']screen-orientation["\'][^>]+content\s*=\s*["\']landscape["\']',
    re.IGNORECASE,
)


def detect_game_html_landscape(index_html_path: str) -> bool:
    """检测游戏 index.html 是否为横屏游戏（含 rotdevice 竖屏遮罩或 screen-orientation=landscape）。"""
    if not index_html_path or not os.path.isfile(index_html_path):
        return False
    for enc in ('utf-8', 'gbk', 'latin-1'):
        try:
            with open(index_html_path, 'r', encoding=enc) as f:
                html = f.read()
            return bool(_HTML_LANDSCAPE_RE.search(html))
        except UnicodeDecodeError:
            continue
        except OSError:
            return False
    return False


def filter_google_services(source, package):
    """为指定包名筛选 Google Services 配置。"""
    with open(source, encoding="utf-8-sig") as stream:
        document = json.load(stream)
    if not isinstance(document, dict) or not isinstance(document.get("client"), list):
        raise ValueError("Google Services JSON 缺少 client 数组")
    matches = [client for client in document["client"]
               if isinstance(client, dict)
               and client.get("client_info", {}).get("android_client_info", {}).get("package_name") == package]
    if len(matches) != 1:
        raise ValueError(f"Google Services 文件中包名 {package} 匹配到 {len(matches)} 项，应为 1 项")
    document["client"] = matches
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def create_game_project(game_name, game_package,
                        template_path=DEFAULT_TEMPLATE_PATH,
                        output_base=DEFAULT_OUTPUT_PATH,
                        jks_backup_dir=DEFAULT_JKS_BACKUP_DIR,
                        cordova_dir=DEFAULT_CORDOVA_DIR,
                        stage_cb=None,
                        auto_open=True,
                        icon_path=None,
                        run_gradle=True,
                        game_cn_name="",
                        game_asset_dir=None,
                        fallback_asset_dir=DEFAULT_H5_PROJECT_ROOT_DIR,
                        topon_app_id="",
                        topon_app_key="",
                        reward_placement_id="",
                        require_topon=False,
                        init_git=False,
                        git_remote_base=DEFAULT_GIT_REMOTE_BASE,
                        git_branch=DEFAULT_GIT_BRANCH,
                        git_commit_msg=DEFAULT_GIT_COMMIT_MSG,
                        landscape=False,
                        google_services_source="",
                        google_services_output="",
                        google_services_extra=""):
    """创建游戏白包工程的核心函数。

    返回:
        {
            'project_name': str,
            'target_path': str,
            'class_prefix': str,
            'jks_file': str,
            'jks_backup': str,
            'icon_replaced': bool,
            'gradle_result': dict or None,
            'asset_result': dict or None,
            'game_cn_name': str,
            'duration': float,
            'logs': list,
        }
    """
    start_time = time.time()
    logs = []

    if stage_cb:
        stage_cb(5, "校验输入参数与环境...")

    clean_name = game_name.strip()
    clean_package = game_package.strip()
    if not clean_name:
        raise ValueError("项目名称不能为空")
    if not clean_package:
        raise ValueError("应用包名不能为空")

    clean_topon_app_id = (topon_app_id or "").strip()
    clean_topon_app_key = (topon_app_key or "").strip()
    clean_reward_pid = (reward_placement_id or "").strip()
    has_any_topon = any((clean_topon_app_id, clean_topon_app_key, clean_reward_pid))
    if require_topon or has_any_topon:
        missing_topon = _missing_topon_fields(clean_topon_app_id, clean_topon_app_key, clean_reward_pid)
        if missing_topon:
            raise ValueError(f"缺少必填 TopOn 广告参数: {'、'.join(missing_topon)}")

    pkg_pattern = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')
    if not pkg_pattern.match(clean_package):
        raise ValueError(f"包名格式不正确: {clean_package}（例如应为 com.example.game）")

    google_data = None
    if google_services_extra and not google_services_source:
        raise ValueError("请先选择 Google Services 文件和输出目录")
    if google_services_extra:
        if not os.path.isfile(google_services_extra):
            raise ValueError(f"附加文件不存在：{google_services_extra}")
        if os.path.basename(google_services_extra).lower() == "google-services.json":
            raise ValueError("附加文件不能与 google-services.json 同名")
    if bool(google_services_source) != bool(google_services_output):
        raise ValueError("请选择 Google Services 文件并填写输出目录")
    if google_services_source:
        if not os.path.isdir(google_services_output):
            raise ValueError(f"Google Services 输出目录不存在：{google_services_output}")
        google_data = filter_google_services(google_services_source, clean_package)

    if not os.path.exists(template_path):
        raise FileNotFoundError(
            f"模板工程路径不存在: {template_path}\n"
            f"请在 app_tools/paths_config.py 里把 GAME_TEMPLATE_DIR 改成模板所在目录。"
        )

    # 先确认 Android SDK 配好了，别等工程建了一半才发现编译不了
    sdk_dir, sdk_src = build_env.resolve_android_sdk()
    if not sdk_dir:
        raise RuntimeError(
            "没找到 Android SDK：请在 app_tools/paths_config.py 里填 ANDROID_SDK_DIR，"
            "或设系统环境变量 ANDROID_HOME。\n"
            "（点界面上的「环境自检」页签可以看完整体检报告）"
        )
    if not os.path.isdir(sdk_dir):
        raise RuntimeError(
            f"Android SDK 路径不存在: {sdk_dir}（来源: {sdk_src}）\n"
            f"请在 app_tools/paths_config.py 里把 ANDROID_SDK_DIR 改成你机器上真实的 SDK 目录。"
        )

    # 工程名去掉 & 等特殊字符；应用名（strings.xml 的 app_name）保留原样
    project_name = make_project_dir_name(clean_name)
    target_path = os.path.join(output_base, project_name)

    if os.path.exists(target_path):
        raise FileExistsError(f"目标工程目录已存在，已中止创建以防覆盖: {target_path}")

    logs.append(f"项目名称: {clean_name}")
    logs.append(f"目标工程名: {project_name}")
    logs.append(f"应用包名: {clean_package}")
    logs.append(f"输出目标路径: {target_path}")
    if _INVALID_PROJECT_CHARS.sub('', clean_name) != clean_name:
        logs.append("  [√] 工程名里的特殊字符（& 等）已去掉，"
                    "应用名（桌面图标文字）仍按原样显示")

    # 1. 拷贝模板
    if stage_cb:
        stage_cb(20, "正在拷贝模板工程...")
    logs.append("\n[1/6] 拷贝模板工程...")
    # 跳过 local.properties / .gradle / build 等：
    #   local.properties 里写的是模板作者机器的 sdk.dir，拷过来新工程直接构建失败；
    #   .gradle 缓存和 build 产物里全是绝对路径和旧产物，纯粹是包袱。
    # 下面第 1.5 步会按当前机器重新生成 local.properties。
    shutil.copytree(template_path, target_path,
                    ignore=shutil.ignore_patterns(*TEMPLATE_COPY_IGNORE))
    ensure_tree_writable(target_path)
    logs.append(f"  [√] 成功复制模板 -> {target_path}")
    logs.append(f"  [√] 已跳过机器相关文件: {', '.join(TEMPLATE_COPY_IGNORE)}")

    if google_data is not None:
        app_file = os.path.join(target_path, "app", "google-services.json")
        output_folder = os.path.join(google_services_output, project_name)
        os.makedirs(output_folder, exist_ok=True)
        output_file = os.path.join(output_folder, "google-services.json")
        for path in (app_file, output_file):
            with open(path, "wb") as stream:
                stream.write(google_data)
        logs.append(f"  [√] 已写入 Google Services 配置：{app_file}")
        logs.append(f"  [√] 已同步 Google Services 配置：{output_file}")
        if google_services_extra:
            extra_file = os.path.join(output_folder, os.path.basename(google_services_extra))
            if os.path.normcase(os.path.abspath(extra_file)) != os.path.normcase(os.path.abspath(google_services_extra)):
                shutil.copy2(google_services_extra, extra_file)
            logs.append(f"  [√] 已同步附加文件：{extra_file}")

    # 1.5 按当前机器生成 local.properties（写 Android SDK 路径）
    sdk_dir, sdk_src = build_env.resolve_android_sdk()
    if sdk_dir:
        lp = build_env.write_local_properties(target_path, sdk_dir)
        logs.append(f"  [√] 已生成本机 local.properties（SDK: {sdk_dir}，来源: {sdk_src}）")
    else:
        logs.append("  [!] 未配置 Android SDK（paths_config.ANDROID_SDK_DIR 为空），"
                    "新工程将依赖系统环境变量 ANDROID_HOME")

    # 2. 修改 Java 包路径
    if stage_cb:
        stage_cb(40, "正在重构 Java 源码包路径...")
    logs.append("\n[2/6] 重构 Java 源码包路径...")
    package_parts = clean_package.split(".")
    package_path = os.path.join(*package_parts)
    old_java_dir = os.path.join(target_path, ANDROID_APP_JAVA_DIR, OLD_PACKAGE_PATH)
    new_java_dir = os.path.join(target_path, ANDROID_APP_JAVA_DIR, package_path)

    if os.path.exists(old_java_dir):
        os.makedirs(new_java_dir, exist_ok=True)
        for f in os.listdir(old_java_dir):
            src_f = os.path.join(old_java_dir, f)
            dst_f = os.path.join(new_java_dir, f)
            shutil.move(src_f, dst_f)

        # 递归清理旧空目录
        curr = old_java_dir
        while os.path.exists(curr) and os.path.isdir(curr):
            try:
                os.rmdir(curr)
                curr = os.path.dirname(curr)
            except OSError:
                break
        logs.append(f"  [√] Java 文件已迁移到: {package_path}")

    # 3. 替换工程文件内容
    if stage_cb:
        stage_cb(55, "替换工程配置与生成随机类名前缀...")
    logs.append("\n[3/6] 替换工程文件配置...")

    # 随机生成类名前缀 (3-5 字母，首字母大写)
    class_prefix = generate_class_prefix()
    logs.append(f"  [√] 随机生成类名前缀: {class_prefix}")

    settings_file = os.path.join(target_path, ANDROID_SETTINGS_GRADLE_KTS)
    replace_in_file(settings_file, OLD_PROJECT_NAME, project_name)

    app_gradle_file = os.path.join(target_path, ANDROID_APP_BUILD_GRADLE_KTS)
    replace_in_file(app_gradle_file, OLD_PACKAGE, clean_package)
    replace_in_file(app_gradle_file, f"{OLD_PACKAGE}.jks", f"{clean_package}.jks")
    # 替换 classPrefixName
    replaced_prefix = replace_class_prefix_in_gradle(app_gradle_file, class_prefix)
    if replaced_prefix:
        logs.append(f"  [√] 已将 classPrefixName 更新为: arrayOf(\"{class_prefix}\")")
    else:
        logs.append(f"  [!] 未能自动替换 classPrefixName，请检查 build.gradle.kts 模板")

    strings_file = os.path.join(target_path, ANDROID_APP_STRINGS_XML)
    # 应用名保留 & 等字符，但要按 XML / Android 字符串资源的规则转义
    write_app_name(strings_file, clean_name)

    # 替换全部 Java 文件中的旧包名
    java_files = glob_java_files(os.path.join(target_path, ANDROID_APP_JAVA_DIR))
    for jf in java_files:
        replace_in_file(jf, OLD_PACKAGE, clean_package)
    logs.append(f"  [√] 已更新 {len(java_files)} 个 Java 文件中的包名声明")

    manifest_file = os.path.join(target_path, ANDROID_APP_MANIFEST)
    replace_in_file(manifest_file, "${applicationId}", clean_package)
    logs.append(f"  [√] 已更新 AndroidManifest.xml 的 ${{applicationId}} -> {clean_package}")

    # 3.2 替换 TopOn 广告参数（必须在 :app:renameClass 重命名类名之前完成）
    if require_topon or has_any_topon:
        ad_msgs = replace_topon_ad_params(
            target_path,
            clean_topon_app_id,
            clean_topon_app_key,
            clean_reward_pid,
        )
        for am in ad_msgs:
            logs.append(f"  [√] {am}")

    # 3.5 替换游戏图标（若提供）
    clean_icon = (icon_path or "").strip().strip('"').strip("'")
    icon_replaced = False
    if clean_icon and os.path.exists(clean_icon):
        if os.path.isdir(clean_icon):
            candidate = None
            for name in ('icon.png', 'app_icon.png', 'logo.png', 'icon.jpg', 'icon.webp'):
                cand = os.path.join(clean_icon, name)
                if os.path.isfile(cand):
                    candidate = cand
                    break
            clean_icon = candidate

        if clean_icon and os.path.isfile(clean_icon):
            if stage_cb:
                stage_cb(65, "生成与替换一套 Android 游戏图标...")
            logs.append("\n[3+] 缩放生成全套 Android 游戏图标...")
            res_dir = os.path.join(target_path, ANDROID_APP_RES_DIR)
            icon_logs = generate_and_replace_icons(clean_icon, res_dir)
            for il in icon_logs:
                logs.append(il)
            icon_replaced = True
        else:
            logs.append("\n[3+] 指定路径为目录且无可用图片，自动沿用模板默认图标")
    else:
        logs.append("\n[3+] 未指定新图标，沿用模板默认图标")

    # 4. 创建专属 JKS 签名
    if stage_cb:
        stage_cb(70, "生成专属签名文件 (keytool)...")
    logs.append("\n[4/7] 生成专属 JKS 签名...")
    jks_file, jks_backup = create_keystore(target_path, clean_package, backup_dir=jks_backup_dir)
    logs.append(f"  [√] 签名文件已生成: {jks_file}")
    logs.append(f"  [√] 签名备份已存至: {jks_backup}")

    # 5. 拷贝与注入 JS 文件
    if stage_cb:
        stage_cb(82, "拷贝与注入 Cordova / JSJava 交互脚本...")
    logs.append("\n[5/7] 注入 Cordova 与 JS 交互脚本...")
    js_msgs = copy_and_inject_js(target_path, cordova_dir=cordova_dir)
    for jm in js_msgs:
        logs.append(f"  [√] {jm}")

    # 6. 执行 Gradle 任务 :app:renameClass
    gradle_res = None
    if run_gradle:
        if stage_cb:
            stage_cb(90, "正在执行 Gradle 任务 :app:renameClass...")
        logs.append("\n[6/7] 执行 Gradle 任务 :app:renameClass...")
        try:
            gradle_res = run_gradle_task(target_path, ':app:renameClass', log=lambda m: logs.append(f"  {m}"))
            if gradle_res['success']:
                logs.append("  [√] Gradle 任务 :app:renameClass 执行成功！类名混淆重命名已完成")
            else:
                logs.append(f"  [!] Gradle 任务执行失败 (退出码 {gradle_res['returncode']})")
        except Exception as exc:
            logs.append(f"  [!] 执行 Gradle 任务发生异常: {exc}")
            gradle_res = {
                'success': False,
                'returncode': -1,
                'output': str(exc),
                'command': ':app:renameClass',
            }

    # 7. 解压/拷贝游戏资源并适配广告插件（主目录优先，未命中自动回退 H5工程 目录）
    clean_cn_name = (game_cn_name or "").strip()
    clean_asset_dir = (game_asset_dir or "").strip() or DEFAULT_GAME_ASSET_DIR
    clean_fallback_dir = (fallback_asset_dir or "").strip() if fallback_asset_dir is not None else ''
    asset_result = None

    if clean_cn_name or (clean_fallback_dir and game_name):
        label = clean_cn_name or game_name
        if stage_cb:
            stage_cb(95, f"正在准备游戏资源与广告桥接 ({label})...")
        logs.append(f"\n[7/8] 准备游戏资源与广告桥接 ({label})...")
        asset_result = extract_and_inject_game_assets(
            target_path=target_path,
            game_cn_name=clean_cn_name,
            asset_dir=clean_asset_dir,
            cordova_dir=cordova_dir,
            game_name=game_name,
            fallback_asset_dir=clean_fallback_dir,
            log=lambda m: logs.append(f"  {m}"),
        )
    else:
        logs.append("\n[7/8] 未指定游戏中文名称，沿用模板工程资源")

    # 7.2 横屏属性处理（手动勾选或自动检测到 index.html 含 rotdevice / landscape）
    index_html_dst = os.path.join(target_path, ANDROID_APP_ASSETS_GAME_DIR, INDEX_HTML_FILE)
    auto_landscape = (not landscape) and detect_game_html_landscape(index_html_dst)
    if landscape or auto_landscape:
        from .packer import set_manifest_landscape

        manifest_dst = os.path.join(target_path, ANDROID_APP_MANIFEST)
        found, _changed, land_msg = set_manifest_landscape(manifest_dst)
        reason = '手动勾选横屏' if landscape else '检测到 index.html 为横屏/含 rotdevice 遮罩'
        if found:
            logs.append(f"  [√] ({reason}) {land_msg}")
        else:
            logs.append(f"  [!] ({reason}) {land_msg}")

    # 7.5 初始化本地 Git 仓库并首次提交（容错记警告，不阻断工程创建）
    git_result = None
    if init_git:
        if stage_cb:
            stage_cb(97, "正在初始化本地 Git 并提交...")
        logs.append("\n[8/9] 初始化 Git 仓库...")
        git_result = init_local_git(
            project_dir=target_path,
            project_name=project_name,
            remote_base=git_remote_base,
            branch=git_branch,
            commit_message=git_commit_msg,
            log=lambda m: logs.append(f"  {m}"),
        )

    # 8. 完成
    duration = time.time() - start_time
    if stage_cb:
        stage_cb(100, f"工程创建成功 (耗时 {duration:.2f}s)")
    logs.append("\n[完成]!")
    logs.append(f"✅ 游戏白包工程已创建成功！")
    logs.append(f"路径: {target_path}")

    if auto_open:
        opened = open_directory(target_path)
        if opened:
            logs.append(f"  [√] 已自动打开工程文件夹: {target_path}")
        else:
            logs.append(f"  [!] 未能自动打开文件夹，请手动访问: {target_path}")

    return {
        'project_name': project_name,
        'target_path': target_path,
        'package': clean_package,
        'class_prefix': class_prefix,
        'jks_file': jks_file,
        'jks_backup': jks_backup,
        'icon_replaced': icon_replaced,
        'gradle_result': gradle_res,
        'asset_result': asset_result,
        'git_result': git_result,
        'game_cn_name': clean_cn_name,
        'duration': duration,
        'logs': logs,
    }


def game_project_pipeline(text, _template_text='', progress_cb=None):
    """GUI / CLI pipeline: 接收文本输入，解析参数并创建游戏白包工程。"""
    parsed = parse_game_project_input(text)
    game_name = parsed['game_name']
    game_package = parsed['game_package']
    game_icon = parsed.get('game_icon', '')
    game_cn_name = parsed.get('game_cn_name', '')
    game_asset_dir = parsed.get('game_asset_dir', '') or DEFAULT_GAME_ASSET_DIR

    if not game_name or not game_package:
        missing = []
        if not game_name:
            missing.append("项目名称")
        if not game_package:
            missing.append("应用包名")
        err_msg = f"未检测到有效的{' 和 '.join(missing)}，请输入后重试。"
        return {
            'panes': [
                ('说明', HELP_TEXT),
                ('警告', err_msg),
            ],
            'warnings': [err_msg],
            'package': game_package,
            'alert': err_msg,
            'notice': '缺少必要参数',
        }

    warnings = []
    logs = []

    def _stage_cb(pct, msg):
        if progress_cb:
            progress_cb(pct, 100, msg)

    try:
        res = create_game_project(
            game_name, game_package,
            stage_cb=_stage_cb,
            icon_path=game_icon,
            game_cn_name=game_cn_name,
            game_asset_dir=game_asset_dir,
        )
        logs = res['logs']
        gr = res.get('gradle_result')
        if gr and not gr['success']:
            warnings.append(f"Gradle 任务 :app:renameClass 执行失败 (退出码 {gr['returncode']})")

        ar = res.get('asset_result')
        if ar and not ar.get('success'):
            warnings.append(f"游戏资源解压与代码注入失败: {ar.get('error', '')}")
        elif res.get('game_cn_name') and ar and ar.get('skipped'):
            warnings.append(f"游戏资源未解压（{res['game_cn_name']}）: {ar.get('reason', '已跳过')}")

        gradle_desc = '未执行'
        if gr:
            gradle_desc = '成功 [BUILD SUCCESSFUL] (类名混淆重命名已完成)' if gr['success'] else f"失败 (退出码 {gr['returncode']})"

        asset_desc = '沿用模板默认资源'
        if res.get('game_cn_name'):
            if ar and ar.get('success') and not ar.get('skipped'):
                asset_desc = f"已解压并在 index.html 注入 {ar.get('ad_plugin_class', '')} 激励接管"
            elif ar and ar.get('skipped'):
                asset_desc = f"已跳过 ({ar.get('reason', '')})"
            elif ar:
                asset_desc = f"处理失败 ({ar.get('error', '')})"

        summary = [
            "=" * 50,
            "游戏白包工程创建成功",
            "=" * 50,
            f"项目名称:      {game_name}",
            f"游戏中文名称:  {game_cn_name or '（未填写）'}",
            f"工程目录名:    {res['project_name']}",
            f"应用包名:      {res['package']}",
            f"随机类名前缀:  {res['class_prefix']}",
            f"游戏图标:      {game_icon if res.get('icon_replaced') else '（沿用模板默认图标）'}",
            f"游戏资源处理:  {asset_desc}",
            f"工程路径:      {res['target_path']}",
            f"签名文件:      {res['jks_file']}",
            f"签名备份:      {res['jks_backup']}",
            f"Gradle任务:    :app:renameClass -> {gradle_desc}",
            f"总耗时:        {res['duration']:.2f} 秒",
            "=" * 50,
            "\n【下一步指引】",
            "1. 可使用 Android Studio 打开工程:",
            f"   File -> Open -> 选择 {res['target_path']}",
            "2. 类名前缀已生效，可在 app/build.gradle.kts 中查看 classPrefixName 配置;",
            "3. :app:renameClass 已执行完成，源码类名重命名已应用;",
            "4. 打包 APK 时将自动采用专属 JKS 签名并执行 class-res-guard 混淆保护。",
        ]
        panes = [
            ('工程概览', '\n'.join(summary)),
            ('Gradle 日志', gr['output'] if (gr and gr.get('output')) else '(未执行 Gradle 任务)'),
            ('执行日志', '\n'.join(logs)),
            ('使用说明', HELP_TEXT),
        ]
        if warnings:
            panes.append(('警告', '\n'.join(warnings)))
        alert = f"工程已创建，但 Gradle 任务 :app:renameClass 失败" if (gr and not gr['success']) else ""
        notice = f"创建成功: {res['project_name']}"
        target_dir = res['target_path']
    except Exception as exc:
        err_str = str(exc)
        warnings.append(err_str)
        target_dir = ""
        if progress_cb:
            progress_cb(100, 100, f"创建失败: {err_str}")
        logs.append(f"\n[×] 发生错误: {err_str}")
        panes = [
            ('警告', f"创建工程失败:\n\n{err_str}"),
            ('执行日志', '\n'.join(logs)),
            ('使用说明', HELP_TEXT),
        ]
        alert = f"创建工程失败: {err_str}"
        notice = "创建失败"

    return {
        'panes': panes,
        'warnings': warnings,
        'package': game_package,
        'target_dir': target_dir,
        'alert': alert,
        'notice': notice,
    }


# --------------------------------------------------------------------------- #
# 批量创建白包工程引擎
# --------------------------------------------------------------------------- #
_BATCH_PKG_RE = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')
_BATCH_HEADER_KEYWORDS = (
    '项目名称', '游戏名称', '工程名称', 'project_name', 'game_name', 'name',
)
_BATCH_HEADER_PKG_KEYWORDS = (
    '包名', '应用包名', '游戏包名', 'package', 'package_name',
)


def _split_batch_line(line: str):
    """将单行批量文本按优先级拆分为列：Tab > 竖线(|/｜) > 逗号(,/，)。"""
    if '\t' in line:
        parts = line.split('\t')
    elif '|' in line or '｜' in line:
        parts = re.split(r'[|｜]', line)
    elif ',' in line or '，' in line:
        parts = re.split(r'[,，]', line)
    else:
        # 退化：尝试按两个及以上连续空格分列，否则整行作为单列
        parts = re.split(r'\s{2,}', line)
    return [p.strip().strip('"').strip("'") for p in parts]


def _is_batch_header_row(cols):
    if len(cols) < 2:
        return False
    c0 = cols[0].strip().lower()
    c1 = cols[1].strip().lower()
    return (c0 in _BATCH_HEADER_KEYWORDS) and (c1 in _BATCH_HEADER_PKG_KEYWORDS)


def parse_batch_game_project_input(text):
    """解析批量白包工程文本输入为任务项列表。

    支持：
    1. Excel/表格直接复制的 Tab 分隔行：项目名称\\t应用包名\\t游戏中文名(可选)\\t图标路径(可选)
    2. 竖线/全角竖线/逗号分隔行：项目名称 | 应用包名 | 游戏中文名(可选) | 图标路径(可选)
    3. 自动跳过空行、# 注释行与常见表头行
    4. 支持直接传入 list[dict]（透传标准化）

    返回: [{'game_name': str, 'game_package': str, 'game_cn_name': str, 'game_icon': str}, ...]
    """
    if isinstance(text, list):
        items = []
        for raw in text:
            if not isinstance(raw, dict):
                continue
            name = str(raw.get('game_name') or raw.get('name') or raw.get('project_name') or '').strip()
            pkg = str(raw.get('game_package') or raw.get('package') or raw.get('package_name') or '').strip()
            cn = str(raw.get('game_cn_name') or raw.get('cn_name') or '').strip()
            icon = str(raw.get('game_icon') or raw.get('icon') or '').strip().strip('"').strip("'")
            t_id = str(raw.get('topon_app_id') or '').strip()
            t_key = str(raw.get('topon_app_key') or '').strip()
            r_pid = str(raw.get('reward_placement_id') or '').strip()
            if name or pkg or cn or icon or t_id or t_key or r_pid:
                items.append({
                    'game_name': name,
                    'game_package': pkg,
                    'game_cn_name': cn,
                    'topon_app_id': t_id,
                    'topon_app_key': t_key,
                    'reward_placement_id': r_pid,
                    'game_icon': icon,
                })
        return items

    items = []
    for raw_line in (text or '').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        cols = _split_batch_line(line)
        # 去掉末尾连续空白列
        while cols and not cols[-1]:
            cols.pop()
        if not cols:
            continue
        if _is_batch_header_row(cols):
            continue

        game_name = cols[0] if len(cols) >= 1 else ''
        game_package = cols[1] if len(cols) >= 2 else ''
        game_cn_name = cols[2] if len(cols) >= 3 else ''
        topon_app_id = ''
        topon_app_key = ''
        reward_placement_id = ''
        game_icon = ''

        if len(cols) >= 6:
            topon_app_id = cols[3]
            topon_app_key = cols[4]
            reward_placement_id = cols[5]
            game_icon = cols[6] if len(cols) >= 7 else ''
        elif len(cols) == 4:
            game_icon = cols[3]
        elif len(cols) == 5:
            topon_app_id = cols[3]
            topon_app_key = cols[4]

        # 容错：若前两列顺序写反（第1列是包名、第2列不是包名），自动交换
        if (
            game_name
            and game_package
            and _BATCH_PKG_RE.match(game_name)
            and not _BATCH_PKG_RE.match(game_package)
        ):
            game_name, game_package = game_package, game_name

        # 容错：若只有3列且第3列是真实图片路径，则识别为图标路径覆盖
        if (
            game_cn_name
            and not game_icon
            and game_cn_name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))
            and (os.path.sep in game_cn_name or '/' in game_cn_name or os.path.exists(game_cn_name))
        ):
            game_icon = game_cn_name
            game_cn_name = ''

        items.append({
            'game_name': game_name,
            'game_package': game_package,
            'game_cn_name': game_cn_name,
            'topon_app_id': topon_app_id,
            'topon_app_key': topon_app_key,
            'reward_placement_id': reward_placement_id,
            'game_icon': game_icon,
        })
    return items


def validate_batch_items(items, output_base=DEFAULT_OUTPUT_PATH,
                         icon_root_dir=DEFAULT_GAME_ICON_ROOT_DIR,
                         check_icon_fs=False,
                         require_topon=False):
    """对批量任务项执行静态预校验（含批内重复与目标目录冲突检查）。

    返回与 items 等长的列表，每项为:
        {
            'index': int,
            'valid': bool,
            'errors': list[str],
            'warnings': list[str],
            'project_name': str,
            'target_path': str,
            'resolved_icon': str,
        }
    """
    seen_pkgs = {}
    seen_dirs = {}
    results = []

    for idx, item in enumerate(items):
        errors = []
        warnings = []
        name = (item.get('game_name') or '').strip()
        pkg = (item.get('game_package') or '').strip()
        cn_name = (item.get('game_cn_name') or '').strip()
        manual_icon = (item.get('game_icon') or '').strip().strip('"').strip("'")
        enabled = item.get('enabled', True)

        if not name:
            errors.append('缺少项目名称')
        if not pkg:
            errors.append('缺少应用包名')
        elif not _BATCH_PKG_RE.match(pkg):
            errors.append(f'包名格式非法: {pkg}')

        project_name = make_project_dir_name(name) if name else ''
        target_path = os.path.join(output_base, project_name) if project_name else ''

        if pkg and _BATCH_PKG_RE.match(pkg):
            pkg_key = pkg.lower()
            if pkg_key in seen_pkgs:
                errors.append(f'批内包名重复（与第 {seen_pkgs[pkg_key] + 1} 项冲突）')
            else:
                seen_pkgs[pkg_key] = idx

        if project_name:
            dir_key = project_name.lower()
            if dir_key in seen_dirs:
                errors.append(f'批内工程目录名重复（与第 {seen_dirs[dir_key] + 1} 项冲突）')
            else:
                seen_dirs[dir_key] = idx

        if target_path and os.path.exists(target_path):
            errors.append(f'目标目录已存在: {project_name}')

        if require_topon:
            missing_ad = _missing_topon_fields(
                item.get('topon_app_id', ''),
                item.get('topon_app_key', ''),
                item.get('reward_placement_id', ''),
            )
            if missing_ad:
                errors.append(f"缺少必填广告参数: {' / '.join(missing_ad)}")

        resolved_icon = ''
        if manual_icon:
            if os.path.exists(manual_icon):
                resolved_icon = manual_icon
            else:
                warnings.append('指定图标路径不存在，将沿用模板默认图标')
        elif check_icon_fs and name and icon_root_dir:
            try:
                resolved_icon = find_project_icon_file(name, icon_root_dir) or ''
            except Exception:
                resolved_icon = ''

        if not cn_name:
            warnings.append('未填中文名（沿用模板资源）')

        results.append({
            'index': idx,
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'project_name': project_name,
            'target_path': target_path,
            'resolved_icon': resolved_icon,
        })

    return results


def create_game_projects_batch(items,
                               output_base=DEFAULT_OUTPUT_PATH,
                               game_asset_dir=None,
                               game_icon_dir=None,
                               template_path=DEFAULT_TEMPLATE_PATH,
                               jks_backup_dir=DEFAULT_JKS_BACKUP_DIR,
                               cordova_dir=DEFAULT_CORDOVA_DIR,
                               run_gradle=True,
                               item_cb=None,
                               cancel_check=None,
                               require_topon=False,
                               init_git=False,
                               git_remote_base=DEFAULT_GIT_REMOTE_BASE,
                               git_branch=DEFAULT_GIT_BRANCH,
                               git_commit_msg=DEFAULT_GIT_COMMIT_MSG,
                               landscape=False,
                               google_services_source="",
                               google_services_output="",
                               google_services_extra=""):
    """严格串行批量创建白包工程，容错继续执行剩余项。

    item_cb(idx, event, payload):
        event in ('start', 'progress', 'done', 'warn', 'error', 'skip')
        - 'start':    {'name': ..., 'package': ...}
        - 'progress': {'pct': int, 'msg': str}
        - 'done':     res dict
        - 'warn':     res dict (含 warnings)
        - 'error':    {'error': str, 'logs': list[str]}
        - 'skip':     {'reason': str}
    """
    t0 = time.time()
    clean_asset_dir = (game_asset_dir or '').strip() or DEFAULT_GAME_ASSET_DIR
    clean_icon_dir = (game_icon_dir or '').strip() or DEFAULT_GAME_ICON_ROOT_DIR
    total = len(items)
    records = []
    ok_count = 0
    warn_count = 0
    fail_count = 0
    skip_count = 0

    def _record_skip(idx, name, pkg, reason):
        nonlocal skip_count
        records.append({
            'index': idx,
            'status': 'skipped',
            'game_name': name,
            'game_package': pkg,
            'error': reason,
            'warnings': [],
            'result': None,
            'logs': [reason],
        })
        skip_count += 1
        if item_cb:
            item_cb(idx, 'skip', {'reason': reason})

    for idx, item in enumerate(items):
        if cancel_check and cancel_check():
            _record_skip(idx, item.get('game_name', ''), item.get('game_package', ''), '用户已取消剩余队列')
            continue

        game_name = (item.get('game_name') or '').strip()
        game_package = (item.get('game_package') or '').strip()
        game_cn_name = (item.get('game_cn_name') or '').strip()
        manual_icon = (item.get('game_icon') or '').strip().strip('"').strip("'")
        enabled = item.get('enabled', True)

        if not enabled:
            _record_skip(idx, game_name, game_package, '已跳过（未勾选）')
            continue

        if item_cb:
            item_cb(idx, 'start', {'name': game_name, 'package': game_package})

        # 若未显式传图标路径，尝试按图标根目录自动匹配
        icon_path = manual_icon
        if not icon_path and game_name and clean_icon_dir:
            try:
                icon_path = find_project_icon_file(game_name, clean_icon_dir) or ''
            except Exception:
                icon_path = ''

        def _stage(pct, msg, _idx=idx):
            if item_cb:
                item_cb(_idx, 'progress', {'pct': pct, 'msg': msg})

        try:
            res = create_game_project(
                game_name=game_name,
                game_package=game_package,
                template_path=template_path,
                output_base=output_base,
                jks_backup_dir=jks_backup_dir,
                cordova_dir=cordova_dir,
                stage_cb=_stage,
                auto_open=False,
                icon_path=icon_path,
                run_gradle=run_gradle,
                game_cn_name=game_cn_name,
                game_asset_dir=clean_asset_dir,
                topon_app_id=item.get('topon_app_id', ''),
                topon_app_key=item.get('topon_app_key', ''),
                reward_placement_id=item.get('reward_placement_id', ''),
                require_topon=require_topon,
                init_git=init_git,
                git_remote_base=git_remote_base,
                git_branch=git_branch,
                git_commit_msg=git_commit_msg,
                landscape=landscape,
                google_services_source=google_services_source,
                google_services_output=google_services_output,
                google_services_extra=google_services_extra,
            )
            item_warnings = []
            gr = res.get('gradle_result')
            if gr and not gr.get('success'):
                item_warnings.append(f"Gradle :app:renameClass 失败 (退出码 {gr.get('returncode')})")
            ar = res.get('asset_result')
            if ar and not ar.get('success'):
                item_warnings.append(f"游戏资源处理失败: {ar.get('error', '')}")
            elif game_cn_name and ar and ar.get('skipped'):
                item_warnings.append(f"游戏资源未解压（{game_cn_name}）: {ar.get('reason', '已跳过')}")
            gitr = res.get('git_result')
            if gitr and not gitr.get('success'):
                item_warnings.append(gitr.get('error') or 'Git 操作失败')

            if item_warnings:
                status = 'warn'
                warn_count += 1
                if item_cb:
                    item_cb(idx, 'warn', {'result': res, 'warnings': item_warnings})
            else:
                status = 'ok'
                ok_count += 1
                if item_cb:
                    item_cb(idx, 'done', {'result': res, 'warnings': []})

            records.append({
                'index': idx,
                'status': status,
                'game_name': game_name,
                'game_package': game_package,
                'game_cn_name': game_cn_name,
                'error': '',
                'warnings': item_warnings,
                'result': res,
                'logs': res.get('logs', []),
            })
        except Exception as exc:
            err_str = str(exc)
            fail_count += 1
            err_logs = [f"[×] 创建失败 ({game_name} / {game_package}): {err_str}"]
            records.append({
                'index': idx,
                'status': 'error',
                'game_name': game_name,
                'game_package': game_package,
                'game_cn_name': game_cn_name,
                'error': err_str,
                'warnings': [],
                'result': None,
                'logs': err_logs,
            })
            if item_cb:
                item_cb(idx, 'error', {'error': err_str, 'logs': err_logs})

    return {
        'total': total,
        'ok_count': ok_count,
        'warn_count': warn_count,
        'fail_count': fail_count,
        'skip_count': skip_count,
        'duration': time.time() - t0,
        'output_base': output_base,
        'records': records,
    }


def format_batch_summary(batch_res: dict) -> list[str]:
    """统一格式化批量创建白包工程汇总报告（CLI 与 WebUI 共用）。"""
    st_map = {'ok': '[√]', 'warn': '[!]', 'error': '[×]', 'skipped': '[-]'}
    lines = [
        '=' * 58,
        f"批量创建白包工程完成（总耗时 {float(batch_res.get('duration', 0.0)):.1f} 秒）",
        '=' * 58,
        f"总计: {batch_res.get('total', 0)}   成功: {batch_res.get('ok_count', 0)}   "
        f"警告: {batch_res.get('warn_count', 0)}   失败: {batch_res.get('fail_count', 0)}   "
        f"跳过: {batch_res.get('skip_count', 0)}",
        f"输出根目录: {batch_res.get('output_base', DEFAULT_OUTPUT_PATH)}",
        '-' * 58,
    ]
    for rec in batch_res.get('records', []):
        tag = st_map.get(rec.get('status', ''), '[?]')
        line = f"{tag} {rec.get('game_name', '')} ({rec.get('game_package', '')})"
        res = rec.get('result') or {}
        target_path = res.get('target_path') or rec.get('target_path', '')
        class_prefix = res.get('class_prefix') or rec.get('class_prefix', '')
        gitr = res.get('git_result') or {}
        git_hash = gitr.get('commit_hash') or rec.get('git_commit_hash', '')
        git_remote = gitr.get('remote_url') or rec.get('git_remote_url', '')
        if target_path:
            line += f"\n    路径: {target_path} | 前缀: {class_prefix}"
        if git_hash:
            line += f"\n    Git: {git_hash}{f' -> {git_remote}' if git_remote else ''}"
        warns = rec.get('warnings') or []
        if warns:
            line += f"\n    警告: {'；'.join(warns)}"
        if rec.get('status') == 'error' and rec.get('error'):
            line += f"\n    错误: {rec['error']}"
        lines.append(line)
    return lines


def batch_game_project_pipeline(text, _template_text='', progress_cb=None):
    """CLI / 通用 pipeline：解析批量文本并串行创建白包工程。"""
    items = parse_batch_game_project_input(text)
    if not items:
        err_msg = '未解析到任何批量工程条目。每行格式：项目名称 | 应用包名 | 游戏中文名(可选)'
        return {
            'panes': [('说明', HELP_TEXT), ('警告', err_msg)],
            'warnings': [err_msg],
            'package': '',
            'alert': err_msg,
            'notice': '输入为空',
        }

    validations = validate_batch_items(items)
    for item, v in zip(items, validations):
        item['enabled'] = v['valid']

    def _item_cb(idx, event, payload):
        if not progress_cb:
            return
        total = max(1, len(items))
        name = items[idx].get('game_name', f'#{idx + 1}')
        if event == 'progress':
            pct = int(((idx + payload['pct'] / 100.0) / total) * 100)
            progress_cb(pct, 100, f"[{idx + 1}/{total}] {name}: {payload['msg']}")
        elif event == 'done':
            progress_cb(int(((idx + 1) / total) * 100), 100, f"[{idx + 1}/{total}] {name}: 创建完成")
        elif event == 'warn':
            progress_cb(int(((idx + 1) / total) * 100), 100, f"[{idx + 1}/{total}] {name}: 完成（有警告）")
        elif event == 'error':
            progress_cb(int(((idx + 1) / total) * 100), 100, f"[{idx + 1}/{total}] {name}: 失败")

    batch_res = create_game_projects_batch(items, item_cb=_item_cb)
    warnings = []
    summary_lines = format_batch_summary(batch_res)
    all_logs = []
    for rec in batch_res['records']:
        for w in rec.get('warnings', []):
            warnings.append(f"{rec['game_name']}: {w}")
        if rec['status'] == 'error':
            warnings.append(f"{rec['game_name']}: {rec['error']}")
        all_logs.append(f"\n--- {rec['game_name']} ({rec['game_package']}) ---")
        all_logs.extend(rec.get('logs', []))

    panes = [
        ('汇总报告', '\n'.join(summary_lines)),
        ('执行日志', '\n'.join(all_logs).strip()),
    ]
    if warnings:
        panes.append(('警告', '\n'.join(warnings)))

    return {
        'panes': panes,
        'warnings': warnings,
        'package': '',
        'target_dir': batch_res['output_base'],
        'alert': f"完成，但有 {len(warnings)} 条警告/错误" if warnings else '',
        'notice': f"成功 {batch_res['ok_count']} / 共 {batch_res['total']}",
    }


# --------------------------------------------------------------------------- #
# 已有工程替换 / 补换图标（美术后出图场景）
# --------------------------------------------------------------------------- #
_MANIFEST_ICON_RE = re.compile(r'android:icon\s*=\s*"@mipmap/([a-zA-Z0-9_]+)"')
_ICON_DENSITY_ORDER = (
    'mipmap-xxxhdpi',
    'mipmap-xxhdpi',
    'mipmap-xhdpi',
    'mipmap-hdpi',
    'mipmap-mdpi',
    'mipmap-ldpi',
)


def detect_project_icon_name(project_dir: str, default: str = 'icon.png') -> str:
    """从工程 AndroidManifest.xml 读取 android:icon="@mipmap/xxx"，默认返回 icon.png。"""
    manifest_path = os.path.join(project_dir or '', ANDROID_APP_MANIFEST)
    if not manifest_path or not os.path.isfile(manifest_path):
        return default
    try:
        with open(manifest_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        m = _MANIFEST_ICON_RE.search(content)
        if m:
            return f"{m.group(1)}.png"
    except OSError:
        pass
    return default


def find_existing_project_icon(project_dir: str, icon_name: str = None) -> tuple[str, str]:
    """定位目标工程当前最高分辨率的现有图标文件。

    返回: (icon_file_path, icon_name)
    """
    resolved_name = icon_name or detect_project_icon_name(project_dir)
    res_dir = os.path.join(project_dir or '', ANDROID_APP_RES_DIR)
    if not os.path.isdir(res_dir):
        return '', resolved_name

    stem = os.path.splitext(resolved_name)[0]
    candidates = [resolved_name, f'{stem}.webp', f'{stem}.jpg']
    for folder in _ICON_DENSITY_ORDER:
        folder_path = os.path.join(res_dir, folder)
        if not os.path.isdir(folder_path):
            continue
        for cand in candidates:
            fp = os.path.join(folder_path, cand)
            if os.path.isfile(fp):
                return os.path.normpath(fp), resolved_name
    return '', resolved_name


def replace_project_icon(project_dir: str, source_icon_path: str, icon_name: str = None) -> dict:
    """将新美术图标缩放生成 6 档 mipmap-* PNG 并原地覆盖到已有 Android 工程。"""
    clean_proj = (project_dir or '').strip().strip('"').strip("'")
    clean_icon = (source_icon_path or '').strip().strip('"').strip("'")
    if not clean_proj or not os.path.isdir(clean_proj):
        raise FileNotFoundError(f"目标工程目录不存在: {clean_proj}")
    res_dir = os.path.join(clean_proj, ANDROID_APP_RES_DIR)
    if not os.path.isdir(res_dir):
        raise FileNotFoundError(f"未找到 Android 资源目录: {res_dir}")
    if not clean_icon or not os.path.isfile(clean_icon):
        raise FileNotFoundError(f"新图标文件不存在: {clean_icon}")

    target_icon_name = icon_name or detect_project_icon_name(clean_proj)
    logs = generate_and_replace_icons(clean_icon, res_dir, icon_name=target_icon_name)
    return {
        'success': True,
        'project_dir': os.path.normpath(clean_proj),
        'res_dir': os.path.normpath(res_dir),
        'icon_name': target_icon_name,
        'source_icon': os.path.normpath(clean_icon),
        'logs': logs,
    }


def replace_project_icons_batch(tasks: list) -> dict:
    """批量补换多个工程的图标，单项失败不中断其余工程。

    tasks: [{'project_dir': str, 'icon_path': str, 'game_name': str(optional), 'icon_name': str(optional)}]
    """
    t0 = time.time()
    records = []
    ok_count = 0
    fail_count = 0

    for idx, task in enumerate(tasks or []):
        proj = (task.get('project_dir') or '').strip()
        icon_p = (task.get('icon_path') or '').strip()
        label = (task.get('game_name') or os.path.basename(proj) or f'#{idx + 1}').strip()
        try:
            res = replace_project_icon(proj, icon_p, icon_name=task.get('icon_name') or None)
            ok_count += 1
            records.append({
                'index': idx,
                'status': 'ok',
                'game_name': label,
                'project_dir': res['project_dir'],
                'res_dir': res['res_dir'],
                'icon_name': res['icon_name'],
                'source_icon': res['source_icon'],
                'logs': res['logs'],
                'error': '',
            })
        except Exception as exc:
            fail_count += 1
            records.append({
                'index': idx,
                'status': 'error',
                'game_name': label,
                'project_dir': proj,
                'res_dir': os.path.join(proj, ANDROID_APP_RES_DIR) if proj else '',
                'icon_name': '',
                'source_icon': icon_p,
                'logs': [],
                'error': str(exc),
            })

    return {
        'total': len(tasks or []),
        'ok_count': ok_count,
        'fail_count': fail_count,
        'duration': time.time() - t0,
        'records': records,
    }
