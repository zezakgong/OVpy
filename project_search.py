"""项目工程搜索与多路径配置模块。

功能：
1. 默认及持久化配置多个项目搜索根目录（见 paths_config.py 的 GAME_ROOT_DIR）；
2. 扫描指定目录下所有 Android 项目工程；
3. 解析工程 app_name (strings.xml)、包名 namespace (build.gradle.kts)、类名前缀等；
4. 根据输入的关键字（游戏名称、包名、文件夹名等）进行智能匹配与排序；
5. 提供一键打开目录与复制路径能力。
"""

import json
import os
import re
import sys
import time

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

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
    """扫描所有配置目录下的 Android 工程。"""
    roots = search_paths if search_paths is not None else load_search_paths(cfg_path)
    projects = []
    seen_paths = set()

    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        try:
            with os.scandir(root) as it:
                for entry in it:
                    if entry.is_dir():
                        p_path = os.path.normpath(entry.path)
                        if p_path not in seen_paths:
                            info = parse_project_info(p_path)
                            if info:
                                seen_paths.add(p_path)
                                info['root_dir'] = os.path.normpath(root)
                                projects.append(info)
        except Exception:
            pass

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
    """复制文本至系统剪贴板。"""
    import time
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    cb = QApplication.clipboard()
    if not cb:
        return False
    for _ in range(5):
        try:
            cb.setText(text)
            if app:
                app.processEvents()
            if cb.text() == text:
                return True
            time.sleep(0.02)
        except Exception:
            time.sleep(0.02)
    return True


class PathConfigDialog(QDialog):
    """搜索根目录管理弹窗。"""
    paths_changed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('管理项目搜索目录')
        self.setFixedSize(600, 420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        title = QLabel('管理项目搜索目录')
        title.setObjectName('Title')
        sub = QLabel('配置扫描 Android 工程的根目录，支持添加多个路径。')
        sub.setObjectName('Subtitle')
        layout.addWidget(title)
        layout.addWidget(sub)

        self.path_list = QListWidget()
        self.path_list.setObjectName('PathList')
        self.path_list.setStyleSheet('''
            QListWidget#PathList {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                padding: 6px;
                outline: none;
            }
            QListWidget#PathList::item {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                margin-bottom: 6px;
                padding: 2px;
            }
            QListWidget#PathList::item:hover {
                background-color: #FAFCFF;
                border-color: #94A3B8;
            }
        ''')
        layout.addWidget(self.path_list, 1)

        bot_row = QHBoxLayout()
        add_btn = QPushButton('➕ 添加新目录…')
        add_btn.setObjectName('Primary')
        add_btn.clicked.connect(self._on_add_clicked)
        bot_row.addWidget(add_btn)

        reset_btn = QPushButton('恢复默认')
        reset_btn.clicked.connect(self._on_reset_clicked)
        bot_row.addWidget(reset_btn)

        bot_row.addStretch(1)

        close_btn = QPushButton('完成')
        close_btn.setFixedWidth(80)
        close_btn.clicked.connect(self.accept)
        bot_row.addWidget(close_btn)

        layout.addLayout(bot_row)

        self._refresh_list()

    def _refresh_list(self):
        self.path_list.clear()
        paths = load_search_paths()
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QWidget, QLabel, QPushButton, QHBoxLayout, QListWidgetItem
        for p in paths:
            item_widget = QWidget()
            iw_lay = QHBoxLayout(item_widget)
            iw_lay.setContentsMargins(10, 6, 10, 6)
            iw_lay.setSpacing(10)

            p_lbl = QLabel(p)
            p_lbl.setStyleSheet('font-weight: 600; font-size: 13px; color: #1E293B;')
            iw_lay.addWidget(p_lbl, 1)

            del_btn = QPushButton('删除')
            del_btn.setObjectName('Danger')
            del_btn.setFixedSize(65, 30)
            del_btn.clicked.connect(lambda _=False, path=p: self._on_delete_clicked(path))
            iw_lay.addWidget(del_btn)

            item = QListWidgetItem()
            item.setSizeHint(QSize(self.path_list.width() - 20, 50))
            self.path_list.addItem(item)
            self.path_list.setItemWidget(item, item_widget)

    def _on_add_clicked(self):
        from PySide6.QtWidgets import QFileDialog
        start_dir = GAME_ROOT_DRIVE if os.path.exists(GAME_ROOT_DRIVE) else ''
        chosen = QFileDialog.getExistingDirectory(self, '选择项目工程根目录', start_dir)
        if chosen:
            paths = add_search_path(chosen)
            self._refresh_list()
            self.paths_changed.emit(paths)

    def _on_delete_clicked(self, path):
        paths = remove_search_path(path)
        self._refresh_list()
        self.paths_changed.emit(paths)

    def _on_reset_clicked(self):
        save_search_paths(DEFAULT_SEARCH_PATHS)
        paths = load_search_paths()
        self._refresh_list()
        self.paths_changed.emit(paths)


class ProjectSearchPage(QWidget):
    """项目工程搜索专属独立页面。"""
    status = Signal(str, bool)

    def __init__(self, parent=None):
        from PySide6.QtWidgets import QWidget
        super().__init__(parent)
        self.cached_projects = []
        self._init_ui()
        self.refresh_projects()

    def _init_ui(self):
        from PySide6.QtWidgets import (
            QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
            QPushButton, QFrame, QScrollArea, QWidget
        )
        from PySide6.QtCore import Qt

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        # 头部标题
        head = QLabel('项目工程搜索')
        head.setObjectName('Title')
        sub = QLabel('支持匹配游戏名称、应用包名、工程目录名；提供一键打开工程目录、一键复制路径，支持多搜索目录配置。')
        sub.setObjectName('Subtitle')
        sub.setWordWrap(True)
        root.addWidget(head)
        root.addWidget(sub)

        # 搜索与操作卡片
        card = QFrame()
        card.setObjectName('Card')
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setFixedHeight(36)
        self.search_edit.setPlaceholderText('输入游戏名称、包名或目录名搜索（例如: Arrow, Sudoku, com.xxx）...')
        self.search_edit.textChanged.connect(self._on_search_text_changed)
        self.search_edit.returnPressed.connect(self._do_search)
        top_bar.addWidget(self.search_edit, 1)

        search_btn = QPushButton('🔍 搜索')
        search_btn.setObjectName('Primary')
        search_btn.setFixedHeight(36)
        search_btn.clicked.connect(self._do_search)
        top_bar.addWidget(search_btn)

        self.cfg_btn = QPushButton()
        self.cfg_btn.setFixedHeight(36)
        self.cfg_btn.clicked.connect(self._open_path_config)
        top_bar.addWidget(self.cfg_btn)
        self._update_cfg_btn_text()

        refresh_btn = QPushButton('🔄 刷新')
        refresh_btn.setFixedHeight(36)
        refresh_btn.setToolTip('重新扫描所有配置目录下的工程')
        refresh_btn.clicked.connect(self.refresh_projects)
        top_bar.addWidget(refresh_btn)

        c_lay.addLayout(top_bar)
        root.addWidget(card)

        # 状态统计栏
        self.stat_label = QLabel('正在加载项目列表...')
        self.stat_label.setStyleSheet('font-size: 13px; font-weight: 600; color: #334155; margin-top: 2px;')
        root.addWidget(self.stat_label)

        # 滚动结果区
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setObjectName('SearchScroll')

        self.result_container = QWidget()
        self.result_layout = QVBoxLayout(self.result_container)
        self.result_layout.setContentsMargins(0, 0, 10, 0)
        self.result_layout.setSpacing(8)
        self.scroll.setWidget(self.result_container)

        root.addWidget(self.scroll, 1)

    def _update_cfg_btn_text(self):
        paths = load_search_paths()
        self.cfg_btn.setText(f'⚙ 搜索路径 ({len(paths)} 个)')

    def refresh_projects(self):
        """重新扫描配置目录下的所有工程。"""
        self.stat_label.setText('正在扫描工程目录...')
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()

        self.cached_projects = scan_projects()
        self._update_cfg_btn_text()
        self._do_search()
        self.status.emit(f'已扫描 {len(self.cached_projects)} 个工程', True)

    def _on_search_text_changed(self, _text):
        self._do_search()

    def _do_search(self):
        kw = self.search_edit.text().strip()
        matched = search_projects(kw, projects_cache=self.cached_projects)
        self._render_results(matched, kw)

    def _render_results(self, projects: list, keyword: str):
        from PySide6.QtWidgets import (
            QWidget, QLabel, QPushButton, QFrame, QVBoxLayout, QHBoxLayout
        )
        from PySide6.QtCore import Qt, QTimer

        # 清理旧卡片（立即解绑并销毁，避免出现旧组件残留虚影）
        while self.result_layout.count():
            item = self.result_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

        total = len(self.cached_projects)
        count = len(projects)
        if keyword:
            self.stat_label.setText(f'匹配到 {count} 个工程（全部库中共 {total} 个）')
        else:
            self.stat_label.setText(f'共扫描到 {total} 个工程（显示全部）')

        if not projects:
            empty_card = QFrame()
            empty_card.setObjectName('Card')
            e_lay = QVBoxLayout(empty_card)
            e_lay.setContentsMargins(24, 28, 24, 28)
            e_lay.setAlignment(Qt.AlignCenter)
            t_emp = QLabel(f'未找到与 "{keyword}" 匹配的项目工程')
            t_emp.setStyleSheet('font-size: 14px; font-weight: 600; color: #64748B;')
            t_emp.setAlignment(Qt.AlignCenter)
            h_emp = QLabel('请尝试使用拼音、英文或包名关键字搜索，或点击右上角「搜索路径」添加新的工程根目录')
            h_emp.setStyleSheet('font-size: 12px; color: #94A3B8; margin-top: 4px;')
            h_emp.setAlignment(Qt.AlignCenter)
            e_lay.addWidget(t_emp)
            e_lay.addWidget(h_emp)
            self.result_layout.addWidget(empty_card)
            self.result_layout.addStretch(1)
            return

        for p in projects:
            item_card = QFrame()
            item_card.setObjectName('Card')
            i_lay = QHBoxLayout(item_card)
            i_lay.setContentsMargins(18, 14, 18, 14)
            i_lay.setSpacing(18)

            # 左侧详情
            v_info = QVBoxLayout()
            v_info.setSpacing(5)

            # 顶行：应用名称 + 文件夹名 + 前缀 + 修改时间
            r1 = QHBoxLayout()
            r1.setSpacing(8)
            name_lbl = QLabel(p['app_name'])
            name_lbl.setStyleSheet('font-size: 15px; font-weight: 700; color: #0F172A;')
            r1.addWidget(name_lbl)

            folder_badge = QLabel(p['folder_name'])
            folder_badge.setStyleSheet('background-color: #F1F5F9; color: #475569; border: 1px solid #E2E8F0; border-radius: 4px; padding: 2px 7px; font-size: 11px; font-weight: 600;')
            r1.addWidget(folder_badge)

            if p.get('class_prefix'):
                pfx_badge = QLabel(f'前缀: {p["class_prefix"]}')
                pfx_badge.setStyleSheet('background-color: #EFF6FF; color: #2563EB; border: 1px solid #BFDBFE; border-radius: 4px; padding: 2px 7px; font-size: 11px; font-weight: 600;')
                r1.addWidget(pfx_badge)

            r1.addStretch(1)
            if p.get('mtime_str'):
                mtime_lbl = QLabel(f'修改于 {p["mtime_str"]}')
                mtime_lbl.setStyleSheet('font-size: 11.5px; color: #94A3B8;')
                mtime_lbl.setMinimumWidth(160)
                mtime_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                r1.addWidget(mtime_lbl)
                r1.addSpacing(6)
            v_info.addLayout(r1)

            # 包名 + 复制包名按钮
            pkg_str = p['package_name'] if p['package_name'] else '(未指定包名)'
            pkg_row = QHBoxLayout()
            pkg_row.setContentsMargins(0, 0, 0, 0)
            pkg_row.setSpacing(8)
            pkg_lbl = QLabel(f'包名: {pkg_str}')
            pkg_lbl.setStyleSheet('font-size: 12px; color: #2563EB; font-family: Cascadia Code, JetBrains Mono, Consolas, monospace; font-weight: 500;')
            pkg_row.addWidget(pkg_lbl)

            copy_pkg_btn = QPushButton('📋 复制包名')
            copy_pkg_btn.setFixedSize(100, 24)
            copy_pkg_btn.setStyleSheet('font-size: 11.5px; font-weight: 600; padding: 0;')
            copy_pkg_btn.setCursor(Qt.PointingHandCursor)
            copy_pkg_btn.setEnabled(bool(p['package_name']))
            copy_pkg_btn.setToolTip(f'复制包名到剪贴板：\n{p["package_name"]}' if p['package_name'] else '该工程未指定包名')
            copy_pkg_btn.clicked.connect(
                lambda _=False, pkg=p['package_name'], b=copy_pkg_btn: self._on_copy_pkg_clicked(pkg, b))
            pkg_row.addWidget(copy_pkg_btn)
            pkg_row.addStretch(1)
            v_info.addLayout(pkg_row)

            # 路径
            path_lbl = QLabel(p['path'])
            path_lbl.setStyleSheet('font-size: 12px; color: #64748B; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 5px; padding: 5px 10px;')
            path_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v_info.addWidget(path_lbl)

            i_lay.addLayout(v_info, 1)

            # 右侧操作按钮组（尺寸统一、排版紧凑）
            v_btns = QVBoxLayout()
            v_btns.setSpacing(6)
            v_btns.setAlignment(Qt.AlignCenter)

            as_btn = QPushButton(' AS 打开')
            ico_path = find_android_studio_icon()
            if ico_path and os.path.isfile(ico_path):
                from PySide6.QtGui import QIcon
                as_btn.setIcon(QIcon(ico_path))
                as_btn.setIconSize(QSize(16, 16))
            else:
                as_btn.setText('🤖 AS 打开')
            as_btn.setFixedSize(124, 32)
            as_btn.setStyleSheet('''
                QPushButton {
                    background-color: #F8FAFC;
                    border: 1px solid #CBD5E1;
                    color: #0F172A;
                    font-size: 13px;
                    font-weight: 600;
                    border-radius: 6px;
                }
                QPushButton:hover {
                    background-color: #EFF6FF;
                    border-color: #3B82F6;
                    color: #1D4ED8;
                }
            ''')
            as_btn.setCursor(Qt.PointingHandCursor)
            as_btn.setToolTip(f'使用 Android Studio 打开工程：\n{p["path"]}')
            as_btn.clicked.connect(lambda _=False, path=p['path']: self._on_as_clicked(path))
            v_btns.addWidget(as_btn)

            open_btn = QPushButton('📁 打开目录')
            open_btn.setFixedSize(124, 32)
            open_btn.setStyleSheet('font-size: 13px; font-weight: 600;')
            open_btn.setCursor(Qt.PointingHandCursor)
            open_btn.setToolTip(f'在资源管理器中打开：\n{p["path"]}')
            open_btn.clicked.connect(lambda _=False, path=p['path']: self._on_open_clicked(path))
            v_btns.addWidget(open_btn)

            copy_btn = QPushButton('📋 复制路径')
            copy_btn.setFixedSize(124, 32)
            copy_btn.setStyleSheet('font-size: 13px; font-weight: 600;')
            copy_btn.setCursor(Qt.PointingHandCursor)
            copy_btn.setToolTip(f'复制路径到剪贴板：\n{p["path"]}')
            copy_btn.clicked.connect(lambda _=False, path=p['path'], b=copy_btn: self._on_copy_clicked(path, b))
            v_btns.addWidget(copy_btn)

            i_lay.addLayout(v_btns)
            self.result_layout.addWidget(item_card)

        self.result_layout.addStretch(1)

    def _on_as_clicked(self, path):
        exe = find_android_studio_exe()
        if not exe:
            from PySide6.QtWidgets import QFileDialog, QMessageBox
            ans = QMessageBox.question(
                self, '未检测到 Android Studio',
                '未能自动检测到 Android Studio，是否手动选择 studio64.exe？',
                QMessageBox.Yes | QMessageBox.No,
            )
            if ans == QMessageBox.Yes:
                chosen, _ = QFileDialog.getOpenFileName(
                    self, '选择 Android Studio 启动程序 (studio64.exe)',
                    r'D:\DevelopmentSoftware\Android',
                    'Android Studio (studio64.exe studio.exe);;所有文件 (*.*)',
                )
                if chosen and os.path.isfile(chosen):
                    global _CUSTOM_STUDIO_EXE
                    _CUSTOM_STUDIO_EXE = chosen
                    exe = chosen
        if exe:
            ok, msg = open_in_android_studio(path, exe)
            self.status.emit(msg, ok)
        else:
            self.status.emit('⚠ 未能启动 Android Studio，请在 paths_config.py 中配置 ANDROID_STUDIO_EXE', False)

    def _on_open_clicked(self, path):
        ok = open_directory(path)
        if ok:
            self.status.emit(f'已打开目录: {path}', True)
        else:
            self.status.emit(f'⚠ 无法打开目录: {path}', False)

    def _on_copy_pkg_clicked(self, pkg, btn):
        from PySide6.QtCore import QTimer
        if not pkg:
            self.status.emit('⚠ 该工程未指定包名', False)
            return
        copy_to_clipboard(pkg)
        btn.setText('✓ 已复制')
        btn.setStyleSheet('color: #059669; font-weight: 600; padding: 0;')
        self.status.emit(f'已复制包名到剪贴板: {pkg}', True)

        def restore():
            btn.setText('📋 复制包名')
            btn.setStyleSheet('font-size: 11.5px; font-weight: 600; padding: 0;')

        QTimer.singleShot(1500, restore)

    def _on_copy_clicked(self, path, btn):
        from PySide6.QtCore import QTimer
        copy_to_clipboard(path)
        btn.setText('✓ 已复制')
        btn.setStyleSheet('color: #059669; font-weight: 600;')
        self.status.emit(f'已复制路径到剪贴板: {path}', True)

        def restore():
            btn.setText('📋 复制路径')
            btn.setStyleSheet('')

        QTimer.singleShot(1500, restore)

    def _open_path_config(self):
        dlg = PathConfigDialog(self)
        dlg.paths_changed.connect(lambda _paths: self.refresh_projects())
        dlg.exec()


def build_project_search_page():
    """工厂函数，供主窗口加载页面。"""
    return ProjectSearchPage()

