"""界面配色、字体与现代高级 QSS 样式表。"""

# ---- 设计变量（现代调色板：Tailwind Slate + Indigo / Blue）----
C_BG            = '#F1F5F9'   # 整体背景：冷浅灰，衬托纯白卡片
C_CARD          = '#FFFFFF'   # 卡片背景
C_CARD_HOVER    = '#FAFCFF'
C_BORDER        = '#E2E8F0'   # 边框：浅 Slate 灰色
C_BORDER_FOCUS  = '#3B82F6'   # 聚焦边框：明亮蓝
C_BORDER_SUBTLE = '#EEF2F6'

C_TEXT          = '#0F172A'   # 正文主色：深灰黑（Slate-900）
C_TEXT_SUB      = '#334155'   # 次级文字（Slate-700）
C_MUTED         = '#64748B'   # 辅助/弱化文字（Slate-500）
C_DISABLED      = '#94A3B8'   # 禁用文字

C_ACCENT        = '#2563EB'   # 主品牌蓝（Royal Blue）
C_ACCENT_HOVER  = '#1D4ED8'   # 主色悬浮
C_ACCENT_DOWN   = '#1E40AF'   # 主色按下
C_ACCENT_LIGHT  = '#EFF6FF'   # 主色浅底

C_SUCCESS       = '#059669'   # 成功绿
C_SUCCESS_BG    = '#ECFDF5'

C_DANGER        = '#DC2626'   # 危险红
C_DANGER_HOVER  = '#B91C1C'
C_DANGER_BG     = '#FEF2F2'
C_DANGER_BORDER = '#FECACA'

C_CODE_BG       = '#F8FAFC'   # 代码输入区背景：纯净淡灰蓝
C_LINE_NUM_BG   = '#F1F5F9'   # 行号区背景
C_LINE_NUM_TEXT = '#94A3B8'   # 行号文字颜色
C_LINE_NUM_CUR  = '#2563EB'   # 当前行号颜色
C_CUR_LINE_BG   = '#F1F5F9'   # 当前行高亮微光

# 顶栏导航胶囊
C_TRACK         = '#E2E8F0'
C_TRACK_BORDER  = '#CBD5E1'
C_TRACK_HOVER   = '#F1F5F9'

# 警告横幅
C_WARN          = '#92400E'
C_WARN_BG       = '#FFFBEB'
C_WARN_BORDER   = '#FDE68A'
C_WARN_EDGE     = '#F59E0B'

F_UI   = 'Microsoft YaHei UI'
F_MONO = 'Cascadia Code, JetBrains Mono, Consolas, Courier New, monospace'

QSS = """
/* 全局基础设置 */
QWidget#Root {
    background-color: %(bg)s;
}

QMainWindow {
    background-color: %(bg)s;
}

QWidget {
    font-family: "%(f_ui)s", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    color: %(text)s;
}

/* 顶部应用栏 Header */
QFrame#AppHeader {
    background-color: #FFFFFF;
    border-bottom: 1px solid %(border)s;
}

QLabel#AppLogoTitle {
    font-size: 15px;
    font-weight: 700;
    color: %(text)s;
    letter-spacing: 0.2px;
}

QLabel#AppBadge, QPushButton#AppBadge {
    background-color: %(accent_light)s;
    color: %(accent)s;
    border: 1px solid #BFDBFE;
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
    min-height: 18px;
    max-height: 22px;
}

QPushButton#AppBadge:hover {
    background-color: #DBEAFE;
    border-color: #93C5FD;
    color: %(accent_h)s;
}

QPushButton#AppBadge:pressed {
    background-color: #BFDBFE;
    border-color: #60A5FA;
    color: %(accent_d)s;
}

QLabel#AppBadgeMi, QPushButton#AppBadgeMi {
    background-color: #FFF7ED;
    color: #EA580C;
    border: 1px solid #FED7AA;
    border-radius: 4px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
    min-height: 18px;
    max-height: 22px;
}

QPushButton#AppBadgeMi:hover {
    background-color: #FFEDD5;
    border-color: #FDBA74;
    color: #C2410C;
}

QPushButton#AppBadgeMi:pressed {
    background-color: #FED7AA;
    border-color: #FB923C;
    color: #9A3412;
}

QLabel#HeaderHint {
    font-size: 12px;
    color: %(muted)s;
    background-color: %(bg)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 4px 10px;
}

/* 页面标题 & 描述 */
QLabel#Title {
    font-size: 17px;
    font-weight: 700;
    color: %(text)s;
    letter-spacing: -0.2px;
}

QLabel#Subtitle {
    font-size: 12px;
    color: %(muted)s;
    line-height: 1.5;
}

/* 现代化卡片 */
QFrame#Card {
    background: %(card)s;
    border: 1px solid %(border)s;
    border-radius: 10px;
}

/* 卡片内部标题栏 */
QLabel#CardTitle {
    font-size: 13px;
    font-weight: 600;
    color: %(text)s;
}

QLabel#CardMeta {
    font-size: 11px;
    color: %(muted)s;
}

/* 普通按钮：白底 + 柔和边框 + 细腻悬浮 */
QPushButton {
    background-color: #FFFFFF;
    color: %(text_sub)s;
    border: 1px solid %(border)s;
    border-radius: 7px;
    padding: 7px 15px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #CBD5E1;
    color: %(text)s;
}

QPushButton:pressed {
    background-color: #F1F5F9;
    border-color: #94A3B8;
}

QPushButton:disabled {
    color: %(disabled)s;
    background-color: #F8FAFC;
    border-color: %(border)s;
}

/* 危险/清空按钮：红淡底 hover */
QPushButton#Danger {
    background-color: #FFFFFF;
    color: #64748B;
    border: 1px solid %(border)s;
}

QPushButton#Danger:hover {
    background-color: %(danger_bg)s;
    border-color: %(danger_border)s;
    color: %(danger)s;
}

QPushButton#Danger:pressed {
    background-color: #FEE2E2;
}

/* 主操作按钮：渐变蓝 + 高光微边 */
QPushButton#Primary {
    background-color: %(accent)s;
    color: #FFFFFF;
    border: 1px solid #1D4ED8;
    border-radius: 7px;
    padding: 8px 24px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton#Primary:hover {
    background-color: %(accent_h)s;
    border-color: #1E40AF;
}

QPushButton#Primary:pressed {
    background-color: %(accent_d)s;
}

QPushButton#Primary:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #EFF6FF;
}

/* 代码与文本编辑框 */
QPlainTextEdit {
    background-color: %(code_bg)s;
    color: %(text)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 8px;
    selection-background-color: %(accent)s;
    selection-color: #FFFFFF;
}

QPlainTextEdit:focus {
    border: 1.5px solid %(accent)s;
    background-color: #FFFFFF;
}

/* 单行输入框 */
QLineEdit {
    background-color: %(code_bg)s;
    color: %(text)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    selection-background-color: %(accent)s;
    selection-color: #FFFFFF;
}

QLineEdit:focus {
    border: 1.5px solid %(accent)s;
    background-color: #FFFFFF;
}

QLineEdit[dragActive="true"] {
    border: 2px dashed %(accent)s;
    background-color: %(accent_light)s;
}

/* 图标拖拽预览盒与占位提示 */
QFrame#IconDropPreview {
    background-color: #F8FAFC;
    border: 1.5px dashed #CBD5E1;
    border-radius: 8px;
}

QFrame#IconDropPreview:hover {
    border-color: %(accent)s;
    background-color: #F1F5F9;
}

QFrame#IconDropPreview[dragActive="true"] {
    border: 2px dashed %(accent)s;
    background-color: %(accent_light)s;
}

QFrame#InlineDropBox {
    background-color: #F8FAFC;
    border: 1.5px dashed %(accent)s;
    border-radius: 8px;
}

QFrame#InlineDropBox:hover {
    background-color: %(accent_light)s;
    border-color: %(accent_h)s;
}

QFrame#InlineDropBox[dragActive="true"] {
    border: 2px dashed %(accent_h)s;
    background-color: #DBEAFE;
}

QLabel#InlineDropText {
    color: %(muted)s;
    font-size: 11px;
    font-weight: 600;
}

QLabel#IconPlaceholderLabel {
    font-size: 11px;
    color: %(muted)s;
    font-weight: 500;
}

QLabel#FormLabel {
    font-size: 13px;
    font-weight: 600;
    color: %(text_sub)s;
}

QLabel#FormHint {
    font-size: 11px;
    color: %(muted)s;
    margin-top: 2px;
}

/* ---- 现代纤细滚动条（去灰框、去上下老式箭头）---- */
QScrollBar:vertical {
    border: none;
    background: transparent;
    width: 8px;
    margin: 4px 1px 4px 1px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 28px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94A3B8;
}

QScrollBar::handle:vertical:pressed {
    background: #64748B;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    background: none;
    border: none;
}

QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

QScrollBar:horizontal {
    border: none;
    background: transparent;
    height: 8px;
    margin: 1px 4px 1px 4px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal {
    background: #CBD5E1;
    min-width: 28px;
    border-radius: 4px;
}

QScrollBar::handle:horizontal:hover {
    background: #94A3B8;
}

QScrollBar::handle:horizontal:pressed {
    background: #64748B;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
    background: none;
    border: none;
}

QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
}

/* 顶部工具页签：胶囊外轨 + 白色激活药丸 */
QTabBar#ToolBar {
    background: #E2E8F0;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 2px;
    qproperty-drawBase: 0;
}

QTabBar#ToolBar::tab {
    background: transparent;
    color: %(muted)s;
    padding: 7px 12px;
    margin: 2px 2px;
    border: none;
    border-radius: 6px;
    font-size: 13px;
    font-weight: 500;
}

QTabBar#ToolBar::tab:hover {
    background: rgba(255, 255, 255, 0.6);
    color: %(text)s;
}

QTabBar#ToolBar::tab:selected {
    background: #FFFFFF;
    color: %(accent)s;
    font-weight: 600;
    border: 1px solid #CBD5E1;
}

/* 结果区页签 */
QTabWidget#ResultTabs::pane {
    border: none;
    background: transparent;
    top: -1px;
}

QTabBar#ResultBar {
    qproperty-drawBase: 0;
    background: transparent;
}

QTabBar#ResultBar::tab {
    background: transparent;
    color: %(muted)s;
    padding: 8px 12px;
    margin-right: 12px;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    font-size: 13px;
    font-weight: 500;
}

QTabBar#ResultBar::tab:hover {
    color: %(text)s;
}

QTabBar#ResultBar::tab:selected {
    background: transparent;
    color: %(accent)s;
    border: none;
    border-bottom: 2px solid %(accent)s;
    font-weight: 600;
}

/* 子页签（如模板编辑） */
QTabBar#SubBar {
    qproperty-drawBase: 0;
    background: transparent;
}

QTabBar#SubBar::tab {
    background: transparent;
    color: %(muted)s;
    padding: 6px 14px;
    margin-right: 8px;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    font-size: 13px;
    font-weight: 500;
}

QTabBar#SubBar::tab:hover {
    color: %(text)s;
}

QTabBar#SubBar::tab:selected {
    background: transparent;
    color: %(accent)s;
    border: none;
    border-bottom: 2px solid %(accent)s;
    font-weight: 600;
}

/* 警告横幅 */
QLabel#WarnBanner {
    background-color: %(warn_bg)s;
    color: %(warn)s;
    border: 1px solid %(warn_border)s;
    border-left: 4px solid %(warn_edge)s;
    border-radius: 7px;
    padding: 10px 14px;
    font-size: 12.5px;
}

/* 分割条 Handle 样式 */
QSplitter::handle {
    background-color: transparent;
    height: 12px;
}

/* 状态栏 */
QStatusBar {
    background-color: #FFFFFF;
    border-top: 1px solid %(border)s;
    min-height: 26px;
    padding: 2px 12px;
}

QLabel#Status {
    font-size: 12px;
    color: %(muted)s;
}

QLabel#StatusOk {
    font-size: 12px;
    font-weight: 600;
    color: %(success)s;
}

QLabel#StatusWarn {
    font-size: 12px;
    font-weight: 600;
    color: %(warn)s;
}

QLabel#StatusRight {
    font-size: 11px;
    color: #94A3B8;
    padding-right: 8px;
}

/* 进度卡片容器与细节 */
QFrame#ProgressCard {
    background-color: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    padding: 6px 12px;
}

QLabel#ProgressTitle {
    font-size: 12px;
    font-weight: 600;
    color: %(accent)s;
}

QLabel#ProgressDetail {
    font-size: 11px;
    color: %(text_sub)s;
}

QLabel#ProgressStat {
    font-size: 11px;
    font-weight: 600;
    color: %(muted)s;
}

/* 进度条：现代高质感微渐变药丸条 */
QProgressBar#TaskProgress {
    border: none;
    border-radius: 4px;
    background-color: #E2E8F0;
    text-align: center;
    min-height: 8px;
    max-height: 8px;
}

QProgressBar#TaskProgress::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3B82F6, stop:1 #6366F1);
    border-radius: 4px;
}
""" % {
    'bg': C_BG, 'card': C_CARD, 'card_hover': C_CARD_HOVER, 'border': C_BORDER,
    'text': C_TEXT, 'text_sub': C_TEXT_SUB, 'muted': C_MUTED, 'disabled': C_DISABLED,
    'accent': C_ACCENT, 'accent_h': C_ACCENT_HOVER, 'accent_d': C_ACCENT_DOWN,
    'accent_light': C_ACCENT_LIGHT, 'success': C_SUCCESS, 'danger': C_DANGER,
    'danger_bg': C_DANGER_BG, 'danger_border': C_DANGER_BORDER,
    'code_bg': C_CODE_BG, 'track': C_TRACK, 'track_border': C_TRACK_BORDER,
    'track_hover': C_TRACK_HOVER, 'warn': C_WARN, 'warn_bg': C_WARN_BG,
    'warn_border': C_WARN_BORDER, 'warn_edge': C_WARN_EDGE,
    'f_ui': F_UI,
    'f_mono': F_MONO,
}
