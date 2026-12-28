# -*- coding: utf-8 -*-
"""「环境自检」页：一次性检查 JDK / SDK / Gradle / 模板 / 资源 / 网络。

换机器时最花时间的就是「为什么跑不起来」。这个页签把该检查的都列出来，
每一条都写清楚「现在是什么状态」和「不对的话怎么改」。

检测逻辑在 build_env.py，这里只负责摆界面。
"""

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import build_env
from .paths_config import APP_TOOLS_DIR
from .ui.style import F_MONO

# Qt 的 font-family 里带空格的字体名要加引号
_F_MONO_QSS = ', '.join(
    ("'%s'" % f) if ' ' in f else f for f in F_MONO.split(','))

# 配置文件路径 —— 出问题时点一下就能打开改
CONFIG_FILE = os.path.join(APP_TOOLS_DIR, 'paths_config.py')

# 检查项的视觉分级：正常项一律白底安静收敛，
# 只有警告和错误才配底色 + 左侧色条，避免满屏彩色框看着刺眼。
_LEVEL_STYLE = {
    'ok': {
        'dot': '#10B981',
        'bg': '#FFFFFF',
        'border': '#E2E8F0',
        'accent': '',
        'name': '#334155',
    },
    'warn': {
        'dot': '#F59E0B',
        'bg': '#FFFBEB',
        'border': '#FDE68A',
        'accent': '#F59E0B',
        'name': '#92400E',
    },
    'error': {
        'dot': '#EF4444',
        'bg': '#FEF2F2',
        'border': '#FECACA',
        'accent': '#EF4444',
        'name': '#991B1B',
    },
}


class EnvCheckPage(QWidget):
    """环境自检独立页面。"""
    status = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self._init_ui()
        # 开界面时不查网络（连不上的私有仓库要等超时，白白卡住启动）
        self.refresh(check_network=False)

    # ------------------------------------------------------------------
    def _init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        head = QLabel('环境自检')
        head.setObjectName('Title')
        sub = QLabel('检查 JDK、Android SDK、Gradle、模板与资源是否就绪。'
                     '换机器时先改 paths_config.py 第 2 组，再回到这里点「重新检测」。')
        sub.setObjectName('Subtitle')
        sub.setWordWrap(True)
        root.addWidget(head)
        root.addWidget(sub)

        # 操作条
        card = QFrame()
        card.setObjectName('Card')
        c_lay = QHBoxLayout(card)
        c_lay.setContentsMargins(16, 12, 16, 12)
        c_lay.setSpacing(8)

        self.check_btn = QPushButton('🔄 重新检测（含网络仓库）')
        self.check_btn.setObjectName('Primary')
        self.check_btn.setFixedHeight(36)
        self.check_btn.setToolTip('会额外检测私有 Maven 仓库能不能连上（可能要等 2 秒超时）')
        self.check_btn.clicked.connect(lambda: self.refresh(check_network=True))

        self.cfg_btn = QPushButton('📄 打开 paths_config.py')
        self.cfg_btn.setFixedHeight(36)
        self.cfg_btn.setToolTip('所有需要改的路径都在这个文件的第 2 组里')
        self.cfg_btn.clicked.connect(self._open_config)

        self.summary = QLabel('')
        self.summary.setStyleSheet('font-size: 12px; color: #64748B;')
        self.summary.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        c_lay.addWidget(self.check_btn)
        c_lay.addWidget(self.cfg_btn)
        c_lay.addWidget(self.summary, 1)
        root.addWidget(card)

        # 结果区
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setObjectName('SearchScroll')
        # 路径很长时不要横向滚动条 —— 一旦出现，内容宽度超过视口，
        # 文字就不会换行，会直接顶出卡片右边。
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.container = QWidget()
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 10, 0)
        self.container_layout.setSpacing(8)

        self.scroll.setWidget(self.container)
        root.addWidget(self.scroll, 1)

    # ------------------------------------------------------------------
    def refresh(self, check_network=True):
        """重新跑一遍体检并刷新界面。"""
        self.items = build_env.check_build_env(check_network=check_network)
        self._render()
        msg = build_env.summarize(self.items)
        has_error = any(i['level'] == 'error' for i in self.items)
        self.status.emit(msg, not has_error)

    def _render(self):
        while self.container_layout.count():
            item = self.container_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        for it in self.items:
            self.container_layout.addWidget(self._make_row(it))

        n_err = sum(1 for i in self.items if i['level'] == 'error')
        n_warn = sum(1 for i in self.items if i['level'] == 'warn')
        n_ok = sum(1 for i in self.items if i['level'] == 'ok')
        self.summary.setText(
            '共 %d 项 · 正常 %d · 警告 %d · 错误 %d'
            % (len(self.items), n_ok, n_warn, n_err))

    def _make_row(self, it):
        st = _LEVEL_STYLE.get(it['level'], {
            'dot': '#94A3B8', 'bg': '#FFFFFF', 'border': '#E2E8F0',
            'accent': '', 'name': '#334155',
        })

        row = QFrame()
        row.setObjectName('EnvRow')
        # 只给 EnvRow 本身上样式。QLabel 继承自 QFrame，写 "QFrame {...}"
        # 会连每个 QLabel 一起套上边框和底色，看着满屏小方框。
        css = ('QFrame#EnvRow { background: %s; border: 1px solid %s;'
               ' border-radius: 8px; }' % (st['bg'], st['border']))
        if st['accent']:
            css += ' QFrame#EnvRow { border-left: 3px solid %s; }' % st['accent']
        row.setStyleSheet(css)

        lay = QVBoxLayout(row)
        lay.setContentsMargins(14, 9, 14, 9)
        lay.setSpacing(3)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.setContentsMargins(0, 5, 0, 0)

        # 小圆点代替实心徽章，正常项颜色淡、不抢眼
        dot = QLabel()
        dot.setFixedSize(8, 8)
        dot.setStyleSheet(
            'background: %s; border-radius: 4px; border: none;' % st['dot'])

        name = QLabel(it['name'])
        name.setStyleSheet(
            'font-weight: 600; font-size: 13px; color: %s;' % st['name'])

        value = QLabel(it['value'])
        value.setStyleSheet(
            'color: #64748B; font-size: 12px; font-family: %s;' % _F_MONO_QSS)
        value.setWordWrap(True)
        # 横向允许压缩到比内容还窄，配合 wordWrap 让长路径换行而不是顶出边框
        value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        value.setTextInteractionFlags(Qt.TextSelectableByMouse)

        top.addWidget(dot, 0, Qt.AlignTop)
        top.addWidget(name, 0)
        top.addWidget(value, 1)
        lay.addLayout(top)

        if it.get('detail'):
            detail = QLabel(it['detail'])
            detail.setWordWrap(True)
            detail.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            # 左边缩进 16px，和上面的项目名对齐
            detail.setStyleSheet(
                'color: #64748B; font-size: 12px; margin-left: 16px;')
            lay.addWidget(detail)

        return row

    # ------------------------------------------------------------------
    def _open_config(self):
        """用系统默认程序打开 paths_config.py。"""
        if not os.path.isfile(CONFIG_FILE):
            self.status.emit('找不到配置文件: %s' % CONFIG_FILE, False)
            return
        try:
            os.startfile(CONFIG_FILE)
            self.status.emit('已打开 %s，改完记得回来点「重新检测」' % CONFIG_FILE, True)
        except Exception as exc:
            self.status.emit('打开失败：%s（路径: %s）' % (exc, CONFIG_FILE), False)


def build_env_check_page():
    """工厂函数，供主窗口加载页面。"""
    return EnvCheckPage()


def env_check_pipeline(text=None, _template_text='', progress_cb=None):
    """CLI / GUI 通用：跑一遍自检，返回标准 pipeline 结果。"""
    if progress_cb:
        progress_cb(30, 100, '正在检查构建环境...')
    items = build_env.check_build_env(check_network=True)
    report = build_env.format_report(items)
    if progress_cb:
        progress_cb(100, 100, '检查完成')

    n_err = sum(1 for i in items if i['level'] == 'error')
    return {
        'panes': [
            ('环境自检', report),
            ('改哪里', _FIX_HELP),
        ],
        'warnings': [i['detail'] for i in items if i['level'] == 'error' and i.get('detail')],
        'package': '',
        'target_dir': '',
        'alert': '环境有 %d 项待处理，详见「环境自检」页签' % n_err if n_err else '',
        'notice': build_env.summarize(items),
    }


_FIX_HELP = """\
要改的东西都在一个文件里：app_tools/paths_config.py 的「2. 外部绝对路径」。

换一台机器，按这个顺序来：

1. 打开 paths_config.py，改第 2 组里的路径：
     GAME_ROOT_DIR        游戏工程放哪
     GAME_TEMPLATE_DIR    白包工程模板在哪
     AD_CSV_DIR           Adsurge 的 csv 在哪
     GOOGLE_KEY_DIR       Google 私钥和 pepk.jar 在哪
     ANDROID_SDK_DIR      Android SDK 在哪（空 = 用系统 ANDROID_HOME）
     JAVA_HOME_DIR        JDK 在哪（空 = 用系统 JAVA_HOME）
     GRADLE_USER_HOME_DIR  Gradle 缓存目录（空 = 用系统变量 / 默认值）

2. 回到「环境自检」页签点「重新检测」，把所有红色项处理掉。

3. 常见红色项怎么处理：
     · 没找到 JDK            → 装 JDK 17+，或把 JAVA_HOME_DIR 指过去
     · Android SDK 路径不存在 → 改成你机器上真实的 SDK 目录
     · 没装 platform 35      → 用 Android Studio 的 SDK Manager 装
     · 私有 Maven 连不上     → 连上公司内网 / VPN（内部 SDK 只在那里）
     · 模板路径不存在        → 把模板整个目录拷过去再改路径
     · pepk.jar 缺失        → 把 pepk.jar 放到 GOOGLE_KEY_DIR 下
"""
