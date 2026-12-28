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
import json
import re
import shutil
import string
import subprocess
import sys
import time
import random
import tempfile
import zipfile

from . import build_env
from .gradle_util import run_gradle_task
from .paths_config import (
    ANDROID_APP_ASSETS_GAME_DIR,
    H5_PROJECT_ROOT,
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

OLD_PACKAGE = "com.guyu.sudoku.logic.quest"
OLD_PACKAGE_PATH = os.path.join("com", "guyu", "sudoku", "logic", "quest")
OLD_PROJECT_NAME = "Game-Templete-1"

# 工程目录名 / Gradle rootProject.name 里不能出现的字符。
# '&' 是最常踩的一个：写进 settings.gradle.kts 的 rootProject.name 之后
# Gradle 工程名带 & 会出问题；Windows 目录名也不允许其中几个。
# 注意：这只影响「工程名」，应用名（桌面图标下面的文字）保留用户原始写法。
_INVALID_PROJECT_CHARS = re.compile(r'[&<>:"/\\|?*]')


def make_writable(path: str):
    """确保文件或目录具有写权限（解除 Windows 只读属性）。"""
    if not path or not os.path.exists(path):
        return
    try:
        import stat
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except Exception:
        pass


def ensure_tree_writable(dir_path: str):
    """递归确保目录及其下所有文件、子目录均可写（清除只读属性）。"""
    if not dir_path or not os.path.isdir(dir_path):
        return
    import stat
    for root, dirs, files in os.walk(dir_path):
        for f in files:
            fp = os.path.join(root, f)
            try:
                os.chmod(fp, stat.S_IWRITE | stat.S_IREAD)
            except Exception:
                pass
        for d in dirs:
            dp = os.path.join(root, d)
            try:
                os.chmod(dp, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
            except Exception:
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
    with open(path, encoding="utf-8", newline="") as source:
        content = source.read()
    pattern = r"""(<string\s+[^>]*?\bname\s*=\s*["']app_name["'][^>]*>).*?(</string\s*>)"""
    updated, count = re.subn(pattern, lambda m: m[1] + escape_android_string(name) + m[2],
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
   - 游戏图标（可选）：选择根目录，读取项目同名文件夹中的 Icon.png 或 Icon.jpg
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


def find_game_icon(icon_dir, game_name):
    """先查项目同名目录，再查用下划线代替空格的目录。"""
    root = (icon_dir or "").strip().strip('"').strip("'")
    if os.path.isfile(root) and root.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
        return root
    name = (game_name or "").strip()
    if not root or not name or name in (".", "..") or "/" in name or "\\" in name:
        return None
    folder_names = [name]
    if " " in name:
        folder_names.append(name.replace(" ", "_"))
    for folder_name in folder_names:
        for filename in ("Icon.png", "Icon.jpg"):
            candidate = os.path.join(root, folder_name, filename)
            if os.path.isfile(candidate):
                return candidate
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

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    src_img = QImage(source_icon_path)
    if src_img.isNull():
        raise ValueError(f"无法读取图片或图片格式不受支持: {source_icon_path}")

    w, h = src_img.width(), src_img.height()
    logs = [f"  [√] 成功读取原图标: {w}x{h} ({os.path.basename(source_icon_path)})"]

    for folder, (target_w, target_h) in ANDROID_ICON_DENSITIES.items():
        folder_path = os.path.join(target_res_dir, folder)
        os.makedirs(folder_path, exist_ok=True)
        dest_file = os.path.join(folder_path, icon_name)
        make_writable(dest_file)

        scaled_img = src_img.scaled(target_w, target_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        success = scaled_img.save(dest_file, "PNG")
        if not success:
            raise OSError(f"保存图标失败: {dest_file}")
        logs.append(f"  [√] 生成 {folder}/{icon_name} ({target_w}x{target_h})")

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
            'app_id': str(text.get('app_id') or '').strip(),
            'app_key': str(text.get('app_key') or '').strip(),
        }

    game_name = ""
    game_package = ""
    game_cn_name = ""
    game_asset_dir = ""
    game_icon = ""
    app_id = ""
    app_key = ""

    lines = [line.strip() for line in (text or "").splitlines() if line.strip() and not line.strip().startswith('#')]

    pkg_pattern = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')

    for line in lines:
        m_app_id = re.match(r'^(?:应用ID|app_id)\s*[:：=]\s*(.*)$', line, re.IGNORECASE)
        if m_app_id:
            app_id = m_app_id.group(1).strip()
            continue
        m_app_key = re.match(r'^(?:App Key|app_key)\s*[:：=]\s*(.*)$', line, re.IGNORECASE)
        if m_app_key:
            app_key = m_app_key.group(1).strip()
            continue
        m_name = re.match(r'^(?:项目名称|游戏名称|工程名称|name|game_name|project_name)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_name:
            game_name = m_name.group(1).strip()
            continue

        m_pkg = re.match(r'^(?:包名|游戏包名|应用包名|package|package_name)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_pkg:
            game_package = m_pkg.group(1).strip()
            continue

        m_cn = re.match(r'^(?:游戏中文名称|游戏中文名|游戏中文|中文名|中文名称|cn_name|game_cn_name)\s*[:：=]\s*(.*)$', line, re.IGNORECASE)
        if m_cn:
            game_cn_name = m_cn.group(1).strip()
            continue

        m_asset = re.match(r'^(?:游戏资源目录|资源目录|资源路径|game_asset_dir|asset_dir)\s*[:：=]\s*(.*)$', line, re.IGNORECASE)
        if m_asset:
            game_asset_dir = m_asset.group(1).strip()
            continue

        m_icon = re.match(r'^(?:游戏图标|图标路径|应用图标|图标|icon|game_icon)\s*[:：=]\s*(.*)$', line, re.IGNORECASE)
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
        'app_id': app_id,
        'app_key': app_key,
    }



def update_ad_sdk_config(java_files, app_id, app_key, class_prefix=None):
    """按 Java 字段和调用位置更新广告配置，兼容不同包目录。"""
    string_literal = r'"(?:\\.|[^"\\])*"'
    placement_pattern = re.compile(r'(\bPLACEMENT_ID\s*=\s*)' + string_literal)
    init_pattern = re.compile(
        r'(\b(?:ATSDK|TUSDK)\s*\.\s*init\s*\(\s*this\s*,\s*)'
        + string_literal + r'(\s*,\s*)' + string_literal)
    reward_filename = f"{class_prefix}ReeardAd.java" if class_prefix is not None else None
    app_filename = f"{class_prefix}MyApp.java" if class_prefix is not None else None
    updates = []
    placement_count = 0
    init_count = 0
    for path in java_files:
        filename = os.path.basename(path)
        if class_prefix is not None:
            if filename not in (reward_filename, app_filename):
                continue
        elif not filename.endswith(('ReeardAd.java', 'MyApp.java')):
            continue
        with open(path, 'r', encoding='utf-8', newline='') as source:
            content = source.read()
        if filename.endswith('ReeardAd.java'):
            content, count = placement_pattern.subn(
                lambda match: match.group(1) + json.dumps(app_id, ensure_ascii=False), content)
            placement_count += count
        else:
            content, count = init_pattern.subn(
                lambda match: match.group(1) + json.dumps(app_id, ensure_ascii=False)
                + match.group(2) + json.dumps(app_key, ensure_ascii=False), content)
            init_count += count
        updates.append((path, content))
    if placement_count != 1:
        raise ValueError(f"广告配置定位失败：{reward_filename or '*ReeardAd.java'} 中匹配到 "
                         f"{placement_count} 处 PLACEMENT_ID 赋值，应为 1 处")
    if init_count != 1:
        raise ValueError(f"广告配置定位失败：{app_filename or '*MyApp.java'} 中匹配到 "
                         f"{init_count} 处 ATSDK.init 或 TUSDK.init(this, 应用ID, App Key)，应为 1 处")
    replacement_logs = []
    for path, content in updates:
        make_writable(path)
        with open(path, 'w', encoding='utf-8', newline='') as target:
            target.write(content)
        if os.path.basename(path).endswith('ReeardAd.java'):
            replacement_logs.append(f"  [√] {path}：PLACEMENT_ID 已替换为应用ID {app_id}")
        else:
            replacement_logs.append(f"  [√] {path}：SDK 初始化的应用ID已替换为 {app_id}，App Key 已替换为 {app_key}")
    return replacement_logs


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


def extract_and_inject_game_assets(target_path, game_cn_name, asset_dir=None,
                                   cordova_dir=DEFAULT_CORDOVA_DIR, log=None):
    """把游戏中文对应的压缩包解压到工程的 assets/game 目录，并注入 cordova.js 及激励接管代码。"""
    def _log(msg):
        if log:
            log(msg)

    if not game_cn_name or not game_cn_name.strip():
        _log("未指定游戏中文名称，跳过资源解压与代码注入")
        return {'success': True, 'skipped': True, 'reason': '未提供游戏中文名称'}

    clean_cn = game_cn_name.strip()
    target_asset_dir = asset_dir.strip() if asset_dir and asset_dir.strip() else DEFAULT_GAME_ASSET_DIR

    if not os.path.exists(target_asset_dir):
        _log(f"资源目录不存在: {target_asset_dir}，跳过解压")
        return {'success': True, 'skipped': True, 'reason': f'资源目录不存在: {target_asset_dir}'}

    # 1. 查找匹配的压缩包或目录
    cn_base = os.path.splitext(clean_cn)[0]
    archive_path = None

    # 直接匹配扩展名
    for ext in ['.zip', '.rar', '.7z']:
        candidate = os.path.join(target_asset_dir, f"{cn_base}{ext}")
        if os.path.isfile(candidate):
            archive_path = candidate
            break

    # 若未找到，在目录内不区分大小写匹配
    if not archive_path and os.path.isdir(target_asset_dir):
        try:
            files_in_dir = os.listdir(target_asset_dir)
            target_names = [f"{cn_base.lower()}{e}" for e in ['.zip', '.rar', '.7z']]
            for f in files_in_dir:
                if f.lower() in target_names and os.path.isfile(os.path.join(target_asset_dir, f)):
                    archive_path = os.path.join(target_asset_dir, f)
                    break
        except Exception as exc:
            _log(f"扫描资源目录异常: {exc}")

    # 检查是否有未压缩的同名目录直接可用
    existing_dir = None
    dir_candidate = os.path.join(target_asset_dir, cn_base)
    if os.path.isdir(dir_candidate):
        existing_dir = dir_candidate

    if not archive_path and not existing_dir:
        _log(f"未在资源目录 {target_asset_dir} 找到 {cn_base} 的压缩包 (.zip/.rar/.7z)，跳过资源解压")
        return {'success': True, 'skipped': True, 'reason': '未找到匹配的压缩包'}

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
                if "index.html" in files:
                    game_src_dir = root
                    break
        elif existing_dir:
            # 在现有目录中寻找 index.html
            for root, _, files in os.walk(existing_dir):
                if "index.html" in files:
                    game_src_dir = root
                    break

        if not game_src_dir:
            _log("解压完成但在资源包中未找到 index.html，跳过资源拷贝与注入")
            return {'success': False, 'error': '未找到 index.html'}

        _copy_game_resources(game_src_dir, target_assets_game, cordova_dir, _log)
        result = _inject_game_platform(target_assets_game, target_path, _log)
        if result.get('success'):
            result['archive_path'] = archive_path or existing_dir
        return result


def h5_game_resource_dir(game_name):
    folder = "_".join(game_name.split())
    if not folder or folder in (".", "..") or os.path.basename(folder) != folder or ":" in folder:
        return ""
    return os.path.join(H5_PROJECT_ROOT, folder, ANDROID_APP_ASSETS_GAME_DIR)


def import_h5_game_resources(target_path, game_name, cordova_dir, log):
    source = h5_game_resource_dir(game_name)
    if not source:
        return {"success": False, "error": f"无法按项目名称定位 H5 工程：{game_name}"}
    log(f"查找 H5 游戏资源：{source}")
    if not os.path.isfile(os.path.join(source, INDEX_HTML_FILE)):
        message = f"未找到或无法访问 {os.path.join(source, INDEX_HTML_FILE)}，沿用模板资源"
        log(message)
        return {"success": False, "error": message}
    target = os.path.join(target_path, ANDROID_APP_ASSETS_GAME_DIR)
    bridges = [os.path.relpath(os.path.join(folder, filename), source)
               for folder, _, files in os.walk(source) for filename in files
               if filename == "cordova-ad-bridge.js"]
    if len(bridges) != 1:
        return {"success": False, "error": f"{source} 下找到 {len(bridges)} 个 cordova-ad-bridge.js，应为 1 个"}
    bridge = bridges[0]
    with open(os.path.join(source, bridge), encoding="utf-8", newline="") as stream:
        script = stream.read()
    plugin = find_ad_plugin_class_name(target_path)
    pattern = re.compile(
        r"""(\bexecFn\s*\(\s*function\s*\([^)]*\)\s*\{[^{}]*\}\s*,\s*"""
        r"""function\s*\([^)]*\)\s*\{[^{}]*\}\s*,\s*)(['"])[\w$]*AdPlugin\2"""
        r"""(?=\s*,\s*(['"])showRewardAd\3\s*,\s*\[\s*\]\s*\))"""
    )
    updated, count = pattern.subn(lambda m: m[1] + m[2] + plugin + m[2], script)
    if count != 1:
        return {"success": False, "error": f"{bridge} 中匹配到 {count} 处激励广告 execFn 调用，应为 1 处"}
    os.makedirs(target, exist_ok=True)
    _copy_game_resources(source, target, cordova_dir, log)
    if updated != script:
        with open(os.path.join(target, bridge), "w", encoding="utf-8", newline="") as stream:
            stream.write(updated)
    log(f"已配置 {bridge} 的 showRewardAd 插件：{plugin}")
    return {"success": True, "ad_plugin_class": plugin, "bridge": bridge}


def _copy_game_resources(game_src_dir, target_assets_game, cordova_dir, _log):
    # 3. 拷贝游戏资源文件到 target_assets_game
    _log(f"正在拷贝游戏资源 -> {target_assets_game}...")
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

    # 4. 确保 assets/game/ 目录下有 cordova.js
    src_cordova = os.path.join(cordova_dir, CORDOVA_JS_FILE)
    dst_cordova = os.path.join(target_assets_game, CORDOVA_JS_FILE)
    if os.path.exists(src_cordova):
        safe_copy_file(src_cordova, dst_cordova)
        _log(f"  [√] 已确保 cordova.js 就绪 -> {dst_cordova}")

def _inject_game_platform(target_assets_game, target_path, _log):
    target_index = os.path.join(target_assets_game, INDEX_HTML_FILE)
    if not os.path.exists(target_index):
        _log(f"目标工程中未找到 {target_index}，跳过代码注入")
        return {'success': True, 'warning': '未找到 index.html'}

    make_writable(target_index)

    ad_plugin_class = find_ad_plugin_class_name(target_path)
    _log(f"解析到激励广告插件类名: {ad_plugin_class}")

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
        'ad_plugin_class': ad_plugin_class,
    }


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
                        app_id='',
                        app_key=''):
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

    app_id = (app_id or '').strip()
    app_key = (app_key or '').strip()
    if bool(app_id) != bool(app_key):
        raise ValueError("应用ID 和 App Key 请同时填写")
    clean_name = game_name.strip()
    clean_package = game_package.strip()
    if not clean_name:
        raise ValueError("项目名称不能为空")
    if not clean_package:
        raise ValueError("应用包名不能为空")

    pkg_pattern = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')
    if not pkg_pattern.match(clean_package):
        raise ValueError(f"包名格式不正确: {clean_package}（例如应为 com.example.game）")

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
    logs.append("\n[1/9] 拷贝模板工程...")
    # 跳过 local.properties / .gradle / build 等：
    #   local.properties 里写的是模板作者机器的 sdk.dir，拷过来新工程直接构建失败；
    #   .gradle 缓存和 build 产物里全是绝对路径和旧产物，纯粹是包袱。
    # 下面第 1.5 步会按当前机器重新生成 local.properties。
    shutil.copytree(template_path, target_path,
                    ignore=shutil.ignore_patterns(*TEMPLATE_COPY_IGNORE))
    ensure_tree_writable(target_path)
    logs.append(f"  [√] 成功复制模板 -> {target_path}")
    logs.append(f"  [√] 已跳过机器相关文件: {', '.join(TEMPLATE_COPY_IGNORE)}")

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
    logs.append("\n[2/9] 重构 Java 源码包路径...")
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
    logs.append("\n[3/9] 替换工程文件配置...")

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

    # 3.5 替换游戏图标（若提供）
    clean_icon = find_game_icon(icon_path, clean_name)
    icon_replaced = False
    if clean_icon:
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
        logs.append("\n[3+] 未在图标目录的项目同名文件夹中找到 Icon.png 或 Icon.jpg，沿用模板默认图标")

    # 4. 创建专属 JKS 签名
    if stage_cb:
        stage_cb(70, "生成专属签名文件 (keytool)...")
    logs.append("\n[4/9] 生成专属 JKS 签名...")
    jks_file, jks_backup = create_keystore(target_path, clean_package, backup_dir=jks_backup_dir)
    logs.append(f"  [√] 签名文件已生成: {jks_file}")
    logs.append(f"  [√] 签名备份已存至: {jks_backup}")

    # 5. 拷贝与注入 JS 文件
    if stage_cb:
        stage_cb(82, "拷贝与注入 Cordova / JSJava 交互脚本...")
    logs.append("\n[5/9] 注入 Cordova 与 JS 交互脚本...")
    js_msgs = copy_and_inject_js(target_path, cordova_dir=cordova_dir)
    for jm in js_msgs:
        logs.append(f"  [√] {jm}")

    # 6. 执行 Gradle 任务 :app:renameClass
    gradle_res = None
    if run_gradle:
        if stage_cb:
            stage_cb(90, "正在执行 Gradle 任务 :app:renameClass...")
        logs.append("\n[6/9] 执行 Gradle 任务 :app:renameClass...")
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

    if app_id:
        java_files = glob_java_files(os.path.join(target_path, ANDROID_APP_JAVA_DIR))
        renamed_prefix = class_prefix if gradle_res and gradle_res['success'] else None
        logs.append(f"\n[7/9] 广告配置： 开始替换应用ID和 App Key（类名前缀：{renamed_prefix or '当前模板'}）")
        logs.extend(update_ad_sdk_config(
            java_files, app_id, app_key, class_prefix=renamed_prefix))
        logs.append("  [√] 已更新 PLACEMENT_ID 和 SDK 初始化的应用ID、App Key")
    else:
        logs.append("\n[7/9] 未填写应用ID和 App Key，沿用模板广告配置")

    # 7. 解压游戏资源包并注入 Cordova 与激励接管代码 (若指定游戏中文名)
    clean_cn_name = (game_cn_name or "").strip()
    clean_asset_dir = (game_asset_dir or "").strip() or DEFAULT_GAME_ASSET_DIR
    asset_result = None

    if clean_cn_name:
        if stage_cb:
            stage_cb(95, f"正在解压游戏资源包并注入激励接管代码 ({clean_cn_name})...")
        logs.append(f"\n[8/9] 解压游戏资源包并注入激励接管代码 ({clean_cn_name})...")
        asset_result = extract_and_inject_game_assets(
            target_path=target_path,
            game_cn_name=clean_cn_name,
            asset_dir=clean_asset_dir,
            cordova_dir=cordova_dir,
            log=lambda m: logs.append(f"  {m}"),
        )
    else:
        logs.append("\n[8/9] 按项目名称导入 H5 工程资源")
        if stage_cb:
            stage_cb(95, "正在导入 H5 工程资源...")
        asset_result = import_h5_game_resources(target_path, clean_name, cordova_dir, logs.append)

    # 8. 完成
    duration = time.time() - start_time
    if stage_cb:
        stage_cb(100, f"工程创建成功 (耗时 {duration:.2f}s)")
    logs.append("\n[9/9] 完成!")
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
            app_id=parsed.get('app_id', ''),
            app_key=parsed.get('app_key', ''),
        )
        logs = res['logs']
        gr = res.get('gradle_result')
        if gr and not gr['success']:
            warnings.append(f"Gradle 任务 :app:renameClass 执行失败 (退出码 {gr['returncode']})")

        ar = res.get('asset_result')
        if ar and not ar.get('success'):
            warnings.append(f"游戏资源导入与代码注入失败: {ar.get('error', '')}")

        gradle_desc = '未执行'
        if gr:
            gradle_desc = '成功 [BUILD SUCCESSFUL] (类名混淆重命名已完成)' if gr['success'] else f"失败 (退出码 {gr['returncode']})"

        asset_desc = '沿用模板默认资源'
        if ar:
            if ar.get('bridge'):
                asset_desc = f"已导入 H5 资源，{ar['bridge']} 使用 {ar['ad_plugin_class']}"
            elif ar.get('success') and not ar.get('skipped'):
                asset_desc = f"已导入并在 index.html 注入 {ar.get('ad_plugin_class', '')} 激励接管"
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
