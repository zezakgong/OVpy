"""项目工程搜索与多路径配置模块。

功能：
1. 默认及持久化配置多个项目搜索根目录（见 paths_config.py 的 GAME_ROOT_DIR）；
2. 扫描指定目录下所有 Android 项目工程；
3. 解析工程 app_name (strings.xml)、包名 namespace (build.gradle.kts)、类名前缀等；
4. 根据输入的关键字（游戏名称、包名、文件夹名等）进行智能匹配与排序；
5. 提供一键打开目录、唤起 Android Studio 与复制路径能力。
"""

import json
import os
import re
import sys
import time

from .paths_config import (
    ANDROID_APP_BUILD_GRADLE,
    ANDROID_APP_BUILD_GRADLE_KTS,
    ANDROID_APP_DIR,
    ANDROID_APP_MANIFEST,
    ANDROID_APP_STRINGS_XML,
    ANDROID_MODULE_STRINGS_XML,
    ANDROID_ROOT_BUILD_GRADLE_KTS,
    ANDROID_SETTINGS_GRADLE_KTS,
    GAME_ROOT_DIR,
    GAME_ROOT_DRIVE,
    PROJECT_SEARCH_CONFIG_FILE,
)

try:
    from .paths_config import ANDROID_STUDIO_EXE
except ImportError:
    ANDROID_STUDIO_EXE = r"D:\DevelopmentSoftware\Android\android-studio-quail3-windows\android-studio\bin\studio64.exe"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 默认扫描目录、配置文件的实际值都在 paths_config.py
DEFAULT_SEARCH_PATHS = [GAME_ROOT_DIR]
CONFIG_FILE = PROJECT_SEARCH_CONFIG_FILE


def load_search_paths(cfg_path: str = None) -> list:
    """加载配置的项目根目录列表，若无配置则返回默认路径列表。"""
    cfg_file = cfg_path or CONFIG_FILE
    if os.path.isfile(cfg_file):
        try:
            with open(cfg_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, list):
                    paths = [os.path.normpath(p.strip()) for p in data if isinstance(p, str) and p.strip()]
                    if paths:
                        return paths
        except Exception:
            pass
    return [os.path.normpath(p) for p in DEFAULT_SEARCH_PATHS]


def save_search_paths(paths: list, cfg_path: str = None) -> bool:
    """持久化保存搜索路径列表。"""
    cfg_file = cfg_path or CONFIG_FILE
    try:
        norm_paths = []
        for p in paths:
            if isinstance(p, str) and p.strip():
                np = os.path.normpath(p.strip())
                if np not in norm_paths:
                    norm_paths.append(np)
        os.makedirs(os.path.dirname(os.path.abspath(cfg_file)), exist_ok=True)
        with open(cfg_file, 'w', encoding='utf-8') as f:
            json.dump(norm_paths, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def add_search_path(new_path: str, cfg_path: str = None) -> list:
    """添加单个搜索路径并保存。"""
    paths = load_search_paths(cfg_path)
    if new_path and isinstance(new_path, str):
        np = os.path.normpath(new_path.strip())
        if np not in paths:
            paths.append(np)
            save_search_paths(paths, cfg_path)
    return paths


def remove_search_path(path_to_remove: str, cfg_path: str = None) -> list:
    """移除搜索路径并保存。"""
    paths = load_search_paths(cfg_path)
    if path_to_remove:
        np = os.path.normpath(path_to_remove.strip())
        paths = [p for p in paths if p != np]
        save_search_paths(paths, cfg_path)
    return paths


def parse_project_info(project_dir: str) -> dict:
    """解析单个目录下的 Android 工程信息。若非工程目录则返回 None。"""
    if not os.path.isdir(project_dir):
        return None

    app_dir = os.path.join(project_dir, ANDROID_APP_DIR)
    build_kts = os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE_KTS)
    build_groovy = os.path.join(project_dir, ANDROID_APP_BUILD_GRADLE)
    root_kts = os.path.join(project_dir, ANDROID_ROOT_BUILD_GRADLE_KTS)
    settings_kts = os.path.join(project_dir, ANDROID_SETTINGS_GRADLE_KTS)

    # 判断是否为典型 Android 工程
    if not (os.path.isfile(build_kts) or os.path.isfile(build_groovy) or os.path.isfile(root_kts) or os.path.isfile(settings_kts)):
        return None

    folder_name = os.path.basename(os.path.normpath(project_dir))
    app_name = ""
    package_name = ""
    class_prefix = ""

    # 1. 尝试从 strings.xml 中提取 app_name
    strings_candidates = [
        os.path.join(project_dir, ANDROID_APP_STRINGS_XML),
        os.path.join(project_dir, ANDROID_MODULE_STRINGS_XML),
    ]
    for s_path in strings_candidates:
        if os.path.isfile(s_path):
            try:
                with open(s_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    m = re.search(r'<string\s+name=["\']app_name["\']>(.*?)</string>', content, re.DOTALL)
                    if m:
                        app_name = m.group(1).strip()
                        break
            except Exception:
                pass

    # 2. 尝试从 build.gradle[.kts] 提取 namespace / applicationId / classPrefixName
    for b_path in (build_kts, build_groovy, root_kts):
        if os.path.isfile(b_path):
            try:
                with open(b_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    if not package_name:
                        m_ns = re.search(r'namespace\s*=\s*["\']([^"\']+)["\']', content)
                        if m_ns:
                            package_name = m_ns.group(1).strip()
                        else:
                            m_app = re.search(r'applicationId\s*=\s*["\']([^"\']+)["\']', content)
                            if m_app:
                                package_name = m_app.group(1).strip()
                    if not class_prefix:
                        m_prefix = re.search(r'classPrefixName\s*=\s*arrayOf\(["\']([^"\']+)["\']\)', content)
                        if m_prefix:
                            class_prefix = m_prefix.group(1).strip()
            except Exception:
                pass

    # 3. 兜底从 AndroidManifest.xml 提取 package
    if not package_name:
        manifest_path = os.path.join(project_dir, ANDROID_APP_MANIFEST)
        if os.path.isfile(manifest_path):
            try:
                with open(manifest_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    m_pkg = re.search(r'package=["\']([^"\']+)["\']', content)
                    if m_pkg and '${' not in m_pkg.group(1):
                        package_name = m_pkg.group(1).strip()
            except Exception:
                pass

    try:
        mtime = os.path.getmtime(project_dir)
        mtime_str = time.strftime('%Y-%m-%d %H:%M', time.localtime(mtime))
    except Exception:
        mtime = 0.0
        mtime_str = ""

    return {
        'path': os.path.normpath(project_dir),
        'folder_name': folder_name,
        'app_name': app_name or folder_name,
        'package_name': package_name,
        'class_prefix': class_prefix,
        'mtime': mtime,
        'mtime_str': mtime_str,
    }


def scan_projects(search_paths: list = None, cfg_path: str = None) -> list:
    """并发扫描所有配置目录下的 Android 工程（I/O 密集型提速）。"""
    from concurrent.futures import ThreadPoolExecutor

    roots = search_paths if search_paths is not None else load_search_paths(cfg_path)
    candidates = []
    seen_paths = set()

    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        norm_root = os.path.normpath(root)
        try:
            with os.scandir(root) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            p_path = os.path.normpath(entry.path)
                            if p_path not in seen_paths:
                                seen_paths.add(p_path)
                                candidates.append((p_path, norm_root))
                    except OSError:
                        pass
        except OSError:
            pass

    if not candidates:
        return []

    def _parse_one(pair):
        p_path, norm_root = pair
        info = parse_project_info(p_path)
        if info:
            info['root_dir'] = norm_root
        return info

    if len(candidates) >= 12:
        workers = min(8, len(candidates))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            projects = [p for p in pool.map(_parse_one, candidates) if p]
    else:
        projects = [p for p in (_parse_one(c) for c in candidates) if p]

    # 按修改时间倒序排列（最近修改的排前面）
    projects.sort(key=lambda p: p.get('mtime', 0.0), reverse=True)
    return projects


def normalize_compact(text: str) -> str:
    """去除所有空格、特殊字符、标点符号，仅保留英文字母、数字和中文，并转为小写。
    与白包工程创建逻辑（去除空格和特殊字符）保持一致。
    """
    if not text:
        return ''
    return re.sub(r'[^a-zA-Z0-9一-龥]+', '', str(text)).lower()


def calculate_project_match_score(keyword: str, project: dict) -> int:
    """按游戏名称去空格和特殊字符进行精确/前缀/包含匹配：
    1. 完全匹配：输入去掉空格和特殊字符 == 目录名/应用名去掉空格和特殊字符 (100)
    2. 包名完全匹配 (95)
    3. 前缀匹配：目录名/应用名以输入开头 (85)
    4. 包名前缀匹配 (80)
    5. 包含匹配：输入是目录名或应用名的子串 (70)
    6. 包名包含匹配 (60)
    7. 反向包含：工程目录名全包含在输入中 (65)
    未命中则得分为 0（杜绝无关联词泛化匹配）。
    """
    kw_raw = (keyword or '').strip()
    if not kw_raw:
        return 1

    clean_kw = normalize_compact(kw_raw)
    if not clean_kw:
        return 0

    fn = project.get('folder_name', '')
    an = project.get('app_name', '')
    pn = project.get('package_name', '')

    clean_fn = normalize_compact(fn)
    clean_an = normalize_compact(an)
    clean_pn = normalize_compact(pn)

    # 1. 完全精确匹配（输入去空格特殊字符 与 目录名/应用名去空格特殊字符一致）
    if clean_kw == clean_fn or clean_kw == clean_an:
        return 100
    if clean_kw == clean_pn:
        return 95

    # 2. 前缀匹配
    if clean_fn.startswith(clean_kw) or clean_an.startswith(clean_kw):
        return 85
    if clean_pn.startswith(clean_kw):
        return 80

    # 3. 包含匹配 (输入是目录名或应用名的子串)
    if clean_kw in clean_fn or clean_kw in clean_an:
        return 70
    if clean_kw in clean_pn:
        return 60

    # 4. 反向包含 (目录名或应用名是输入的子串，至少3个字符)
    if len(clean_fn) >= 3 and clean_fn in clean_kw:
        return 65
    if len(clean_an) >= 3 and clean_an in clean_kw:
        return 65

    return 0


def search_projects(keyword: str, search_paths: list = None, cfg_path: str = None, projects_cache: list = None) -> list:
    """根据关键字匹配工程（匹配应用名称、项目名、包名等，去空格和特殊字符精确与包含匹配）。"""
    all_projects = projects_cache if projects_cache is not None else scan_projects(search_paths, cfg_path)
    kw = (keyword or '').strip()
    if not kw:
        return all_projects

    matched = []
    for p in all_projects:
        score = calculate_project_match_score(kw, p)
        if score > 0:
            matched.append((score, p))

    # 按匹配得分降序，得分相同按修改时间倒序
    matched.sort(key=lambda x: (x[0], x[1].get('mtime', 0.0)), reverse=True)
    return [p for _, p in matched]
    kw = (keyword or '').strip()
    if not kw:
        return all_projects

    matched = []
    for p in all_projects:
        score = calculate_project_match_score(kw, p)
        if score > 0:
            matched.append((score, p))

    # 按匹配得分降序，得分相同按修改时间倒序
    matched.sort(key=lambda x: (x[0], x[1].get('mtime', 0.0)), reverse=True)
    return [p for _, p in matched]


def project_search_pipeline(input_data, search_paths: list = None, cfg_path: str = None) -> dict:
    """标准管道函数，供 app_tools 注册使用。"""
    keyword = ""
    if isinstance(input_data, dict):
        keyword = input_data.get('game_name') or input_data.get('keyword') or ""
    elif isinstance(input_data, str):
        lines = [line.strip() for line in input_data.splitlines() if line.strip()]
        for line in lines:
            if line.startswith(('游戏名称：', '游戏名称:', '项目名称：', '项目名称:', '关键字：', '关键字:')):
                keyword = line.split('：', 1)[-1].split(':', 1)[-1].strip()
                break
        if not keyword and lines:
            keyword = lines[0]

    roots = search_paths if search_paths is not None else load_search_paths(cfg_path)
    results = search_projects(keyword, search_paths=roots, cfg_path=cfg_path)

    warnings = []
    missing_roots = [r for r in roots if not os.path.exists(r)]
    if missing_roots:
        warnings.append(f"部分搜索路径不存在或无法访问: {', '.join(missing_roots)}")

    summary_lines = [
        f"搜索关键词：{'【全部工程】' if not keyword else keyword}",
        f"搜索目录 ({len(roots)} 个)：{', '.join(roots)}",
        f"匹配结果：共找到 {len(results)} 个匹配工程",
        "",
    ]

    target_dir = None
    if results:
        target_dir = results[0]['path']
        for idx, p in enumerate(results, 1):
            summary_lines.append(f"[{idx}] {p['app_name']} ({p['folder_name']})")
            summary_lines.append(f"    包名：{p['package_name'] or '未知'}")
            if p.get('class_prefix'):
                summary_lines.append(f"    类名前缀：{p['class_prefix']}")
            summary_lines.append(f"    修改时间：{p['mtime_str']}")
            summary_lines.append(f"    路径：{p['path']}")
            summary_lines.append("")
    else:
        summary_lines.append(f"未找到与 \"{keyword}\" 匹配的 Android 工程。")

    summary_text = "\n".join(summary_lines)
    panes = [("搜索结果", summary_text)]

    return {
        'panes': panes,
        'summary': summary_text,
        'warnings': warnings,
        'projects': results,
        'target_dir': target_dir,
    }


# --------------------------------------------------------------------------- #
# 系统交互与图形界面组件
# --------------------------------------------------------------------------- #

def open_directory(path: str) -> bool:
    """在文件资源管理器中打开指定目录。"""
    if not path or not os.path.exists(path):
        return False
    try:
        norm = os.path.normpath(path)
        if hasattr(os, 'startfile'):
            os.startfile(norm)
        elif sys.platform == 'darwin':
            import subprocess
            subprocess.Popen(['open', norm])
        else:
            import subprocess
            subprocess.Popen(['xdg-open', norm])
        return True
    except Exception:
        return False


_CUSTOM_STUDIO_EXE = None


def find_android_studio_exe(custom_path: str = None) -> str:
    """查找 Android Studio 可执行文件路径。"""
    global _CUSTOM_STUDIO_EXE
    target = custom_path or _CUSTOM_STUDIO_EXE or ANDROID_STUDIO_EXE
    if target and isinstance(target, str):
        c = os.path.normpath(target.strip().strip('"').strip("'"))
        if os.path.isfile(c):
            return c
        if os.path.isdir(c):
            for sub in ['studio64.exe', 'studio.exe', os.path.join('bin', 'studio64.exe'), os.path.join('bin', 'studio.exe')]:
                cand = os.path.join(c, sub)
                if os.path.isfile(cand):
                    return cand

    candidates = [
        r"D:\DevelopmentSoftware\Android\android-studio-quail3-windows\android-studio\bin\studio64.exe",
        r"D:\DevelopmentSoftware\Android\Android Studio1\bin\studio64.exe",
        r"C:\Program Files\Android\Android Studio\bin\studio64.exe",
        r"C:\Program Files\Android\Android Studio1\bin\studio64.exe",
        r"C:\Program Files (x86)\Android\android-studio\bin\studio64.exe",
        r"D:\Android\Android Studio\bin\studio64.exe",
        r"D:\Android\android-studio\bin\studio64.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Android Studio\bin\studio64.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Android\android-studio\bin\studio64.exe"),
    ]
    for cand in candidates:
        if os.path.isfile(cand):
            return cand

    try:
        import winreg
        for root in [winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER]:
            for subkey in [r"SOFTWARE\Android Studio", r"SOFTWARE\WOW6432Node\Android Studio"]:
                try:
                    with winreg.OpenKey(root, subkey) as k:
                        base_path, _ = winreg.QueryValueEx(k, "Path")
                        if base_path:
                            for sub in ["studio64.exe", "studio.exe", os.path.join("bin", "studio64.exe")]:
                                cand = os.path.join(base_path, sub)
                                if os.path.isfile(cand):
                                    return cand
                except Exception:
                    pass
    except Exception:
        pass

    import shutil
    for cmd in ["studio64.exe", "studio.exe"]:
        which = shutil.which(cmd)
        if which and os.path.isfile(which):
            return which

    return ""


def find_android_studio_icon() -> str:
    """获取 Android Studio 图标路径（优先官方 studio.ico）。"""
    exe = find_android_studio_exe()
    if exe:
        exe_dir = os.path.dirname(exe)
        for icon_name in ['studio.ico', 'studio.svg', 'studio.png']:
            p = os.path.join(exe_dir, icon_name)
            if os.path.isfile(p):
                return p
    return ""


def open_in_android_studio(project_path: str, studio_exe: str = None) -> tuple[bool, str]:
    """使用 Android Studio 打开指定工程目录。"""
    if not project_path or not os.path.exists(project_path):
        return False, f"工程目录不存在: {project_path}"

    exe = studio_exe or find_android_studio_exe()
    if not exe or not os.path.isfile(exe):
        return False, "未找到 Android Studio 安装路径，请在 paths_config.py 中配置 ANDROID_STUDIO_EXE"

    try:
        import subprocess
        norm_proj = os.path.normpath(project_path)
        subprocess.Popen([exe, norm_proj], close_fds=True)
        return True, f"已在 Android Studio 中打开: {os.path.basename(norm_proj)}"
    except Exception as e:
        return False, f"唤起 Android Studio 失败: {e}"


def copy_to_clipboard(text: str) -> bool:
    """复制文本至系统剪贴板（零 Qt 依赖）。"""
    import subprocess
    if not text:
        return False
    try:
        if os.name == 'nt':
            proc = subprocess.Popen(['clip'], stdin=subprocess.PIPE)
            proc.communicate(text.encode('utf-16-le'))
            return proc.returncode == 0
        elif sys.platform == 'darwin':
            proc = subprocess.Popen(['pbcopy'], stdin=subprocess.PIPE)
            proc.communicate(text.encode('utf-8'))
            return proc.returncode == 0
        else:
            proc = subprocess.Popen(['xclip', '-selection', 'clipboard'], stdin=subprocess.PIPE)
            proc.communicate(text.encode('utf-8'))
            return proc.returncode == 0
    except Exception:
        return False
