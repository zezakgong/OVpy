"""程序图标：用 QPainter 在内存里画一个 64×64 的小徽标。

不需要外部文件，pyinstaller 打包时也省得挂资源。

设计：圆角蓝底 + 橙色 ⚙ 字 + 底部一道下划线（"配置"两个字太挤，画不下，
用一道横线暗示）。色值取 style.py 里 accent / bg 那个调色板，视觉上跟主
界面搭得上。
"""
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap,
)


# 跟 style.py 里 accent / track 同色域；硬编码避免启动时再去 import style
_C_BG_TOP    = QColor('#3b82f6')   # 主蓝
_C_BG_BOTTOM = QColor('#1d4ed8')   # 深蓝
_C_GEAR      = QColor('#fb923c')   # 橙
_C_RIM       = QColor('#1e3a8a')   # 描边深蓝
_C_LINE      = QColor('#fde68a')   # 浅黄 — 底部"配置"横线


def _draw(size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setRenderHint(QPainter.TextAntialiasing, True)

    r = QRectF(2, 2, size - 4, size - 4)

    # 圆角蓝底（从顶到下渐变，比纯色看着活一点）
    grad = QLinearGradient(0, 0, 0, size)
    grad.setColorAt(0, _C_BG_TOP)
    grad.setColorAt(1, _C_BG_BOTTOM)
    path = QPainterPath()
    path.addRoundedRect(r, 12, 12)
    p.fillPath(path, QBrush(grad))
    p.setPen(QPen(_C_RIM, 1.5))
    p.drawPath(path)

    # 齿轮：取一个能稳稳塞进圆角方框里的字号，居中
    gear_font = QFont()
    gear_font.setPointSize(int(size * 0.55))
    gear_font.setBold(True)
    p.setFont(gear_font)
    p.setPen(_C_GEAR)
    p.drawText(QRectF(0, int(size * 0.05), size, size * 0.75),
               Qt.AlignCenter, '⚙')   # ⚙

    # 底部"配置"暗示：一条短黄线，居中靠下
    p.setPen(QPen(_C_LINE, max(2, size // 16), Qt.SolidLine, Qt.RoundCap))
    line_y = int(size * 0.84)
    line_w = int(size * 0.42)
    p.drawLine((size - line_w) // 2, line_y, (size + line_w) // 2, line_y)

    p.end()
    return pm


# 缓存一份 64×64，QApplication 和 QMainWindow 都用同一张，避免重复画
_PIXMAP = None


def pixmap():
    global _PIXMAP
    if _PIXMAP is None:
        _PIXMAP = _draw(64)
    return _PIXMAP


def for_window():
    """给 QMainWindow 用：Windows 上任务栏/标题栏更认这个尺寸的图标。"""
    return _draw(64)


def apply(app, window=None):
    """一步到位：在 QApplication 上设图标（这样所有顶层窗口都认），主
    窗口再显式 setWindowIcon 一次（PySide6 + Windows 主题下有时不吃
    QApplication 那一套）。"""
    app.setWindowIcon(pixmap())
    if window is not None:
        window.setWindowIcon(for_window())