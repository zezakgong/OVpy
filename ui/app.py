"""共用图形界面：现代高级桌面质感应用。

包含：
- 顶部导航应用栏（App Header）与胶囊选项卡
- 专业代码编辑器（内置自适应行号区 LineNumberArea 与当前行微高亮）
- 细致平滑的悬浮滚动条与现代卡片
- 拖拽指示手柄（Splitter Handle）
- 结果区智能空状态（Empty State）引导
- 状态栏指示灯与右侧信息统计
"""

import os
import subprocess
import sys
import time
from html import escape

from PySide6.QtCore import QRect, QSize, Qt, Signal, QThread, QTimer
from PySide6.QtGui import (
    QBrush, QColor, QFont, QImage, QKeySequence, QPainter, QPalette, QPen,
    QPixmap, QShortcut, QTextFormat, QTextOption,
)
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter,
    QSplitterHandle, QStackedWidget, QTabBar, QTabWidget, QTextEdit, QVBoxLayout,
    QWidget, QGridLayout, QScrollArea,
)

from . import icon
from ..paths_config import PROJECT_ROOT
from ..game_project import find_game_icon, h5_game_resource_dir

try:
    from ..paths_config import GAME_ASSET_DIR
except ImportError:
    GAME_ASSET_DIR = r"G:\GameAsset\2026-11-16"

try:
    from ..paths_config import QUICK_COPY_FILE, QUICK_COPY_MI_FILE
except ImportError:
    _app_tools_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    QUICK_COPY_FILE = os.path.join(_app_tools_dir, "quick_copy.txt")
    QUICK_COPY_MI_FILE = os.path.join(_app_tools_dir, "quick_copy_mi.txt")
from .style import (
    C_ACCENT, C_BORDER, C_CUR_LINE_BG, C_DANGER, C_DANGER_BG,
    C_LINE_NUM_BG, C_LINE_NUM_CUR, C_LINE_NUM_TEXT, C_MUTED,
    C_SUCCESS, C_WARN, F_MONO, F_UI, QSS,
)

WARN_TAB = '警告'


# --------------------------------------------------------------------------- #
# 专业代码编辑器：带行号区与当前行高亮
# --------------------------------------------------------------------------- #
class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.code_editor = editor

    def sizeHint(self):
        return QSize(self.code_editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.code_editor.line_number_area_paint_event(event)


class CodeEditor(QPlainTextEdit):
    """带自适应行号和当前行高亮的代码/文本编辑器。"""
    text_stats_changed = Signal(int, int)  # (line_count, char_count)

    def __init__(self, read_only=False, parent=None):
        super().__init__(parent)
        self.setReadOnly(read_only)
        self.setFont(QFont('Consolas', 10))
        self.line_number_area = LineNumberArea(self)

        self.blockCountChanged.connect(self.update_line_number_area_width)
        self.updateRequest.connect(self.update_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.textChanged.connect(self._emit_stats)

        self.update_line_number_area_width(0)
        self.highlight_current_line()

    def _emit_stats(self):
        text = self.toPlainText()
        lines = self.blockCount() if text else 0
        chars = len(text)
        self.text_stats_changed.emit(lines, chars)

    def line_number_area_width(self):
        digits = max(1, len(str(max(1, self.blockCount()))))
        space = 14 + self.fontMetrics().horizontalAdvance('9') * max(digits, 2)
        return space

    def update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def update_line_number_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(0, rect.y(), self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(cr.left(), cr.top(), self.line_number_area_width(), cr.height())
        )

    def highlight_current_line(self):
        extra_selections = []
        if not self.isReadOnly():
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(C_CUR_LINE_BG))
            selection.format.setProperty(QTextFormat.FullWidthSelection, True)
            selection.cursor = self.textCursor()
            selection.cursor.clearSelection()
            extra_selections.append(selection)
        self.setExtraSelections(extra_selections)

    def line_number_area_paint_event(self, event):
        painter = QPainter(self.line_number_area)
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.fillRect(event.rect(), QColor(C_LINE_NUM_BG))

        # 绘制分割右边框
        painter.setPen(QPen(QColor(C_BORDER), 1))
        x_border = self.line_number_area.width() - 1
        painter.drawLine(x_border, event.rect().top(), x_border, event.rect().bottom())

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = int(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + int(self.blockBoundingRect(block).height())

        current_block = self.textCursor().blockNumber()
        num_font = self.font()
        num_font.setPointSize(9)
        painter.setFont(num_font)

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                number = str(block_number + 1)
                is_current = (block_number == current_block) and not self.isReadOnly()
                painter.setPen(QColor(C_LINE_NUM_CUR if is_current else C_LINE_NUM_TEXT))
                painter.drawText(
                    0, top, self.line_number_area.width() - 8,
                    self.fontMetrics().height(),
                    Qt.AlignRight | Qt.AlignVCenter, number
                )

            block = block.next()
            top = bottom
            bottom = top + int(self.blockBoundingRect(block).height())
            block_number += 1


# --------------------------------------------------------------------------- #
# 可拖拽 Splitter 控件（带视觉把手胶囊）
# --------------------------------------------------------------------------- #
class ModernSplitter(QSplitter):
    """上下分栏拖拽条，中间绘制一个精致的圆角胶囊手柄。"""
    def __init__(self, orientation=Qt.Vertical, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(12)

    def createHandle(self):
        return ModernSplitterHandle(self.orientation(), self)


class ModernSplitterHandle(QSplitterHandle):
    def __init__(self, orientation, parent):
        super().__init__(orientation, parent)
        self.orientation = orientation
        self.setCursor(Qt.SplitVCursor if orientation == Qt.Vertical else Qt.SplitHCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor('#CBD5E1')))
        pill_w, pill_h = 36, 4
        x = (w - pill_w) // 2
        y = (h - pill_h) // 2
        painter.drawRoundedRect(QRect(x, y, pill_w, pill_h), 2, 2)


# --------------------------------------------------------------------------- #
# 结果区智能空状态（Empty State）
# --------------------------------------------------------------------------- #
class EmptyStateWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignCenter)

        badge_box = QLabel('✧')
        badge_box.setFixedSize(48, 48)
        badge_box.setAlignment(Qt.AlignCenter)
        badge_box.setStyleSheet(
            'background-color: #F1F5F9; color: #3B82F6; '
            'font-size: 24px; font-weight: bold; border-radius: 24px; '
            'border: 1px solid #E2E8F0;'
        )
        layout.addWidget(badge_box, 0, Qt.AlignCenter)

        title_lbl = QLabel('暂无输出结果')
        title_lbl.setStyleSheet('font-size: 14px; font-weight: 600; color: #475569;')
        title_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_lbl)

        desc_lbl = QLabel('在上方输入框粘贴广告参数后，点击「转换 → 生成 JSON」或按快捷键 Ctrl+Enter')
        desc_lbl.setStyleSheet('font-size: 12px; color: #94A3B8;')
        desc_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(desc_lbl)


# --------------------------------------------------------------------------- #
# 文件拖拽输入控件与图标缩略图预览
# --------------------------------------------------------------------------- #
class DropFileEdit(QLineEdit):
    """支持将文件直接拖拽置入路径的文本框。"""
    file_dropped = Signal(str)

    def __init__(self, filter_exts=None, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.filter_exts = [ext.lower().strip() for ext in (filter_exts or [])]
        self._drag_active = False

    def _set_drag_active(self, active: bool):
        if self._drag_active != active:
            self._drag_active = active
            self.setProperty('dragActive', 'true' if active else 'false')
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def _extract_local_path(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                local_file = url.toLocalFile()
                if local_file and os.path.exists(local_file):
                    if not self.filter_exts or any(local_file.lower().endswith(ext) for ext in self.filter_exts):
                        return os.path.normpath(local_file)
        elif mime.hasText():
            text = mime.text().strip().strip('"').strip("'")
            if text.startswith('file:///'):
                text = text[8:]
            if text and os.path.exists(text):
                if not self.filter_exts or any(text.lower().endswith(ext) for ext in self.filter_exts):
                    return os.path.normpath(text)
        return None

    def dragEnterEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
            self._set_drag_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_active(False)
        event.accept()

    def dropEvent(self, event):
        self._set_drag_active(False)
        path = self._extract_local_path(event)
        if path:
            self.setText(path)
            self.file_dropped.emit(path)
            event.acceptProposedAction()
        else:
            event.ignore()


class IconDropPreview(QFrame):
    """图标缩略图预览与拖拽放置区域。"""
    file_dropped = Signal(str)

    def __init__(self, target_edit=None, filter_exts=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.target_edit = target_edit
        self.filter_exts = [ext.lower().strip() for ext in (filter_exts or ['.png', '.jpg', '.jpeg', '.webp'])]
        self._drag_active = False
        self.setAcceptDrops(True)
        self.setFixedSize(56, 56)
        self.setObjectName('IconDropPreview')
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignCenter)

        self.icon_lbl = QLabel()
        self.icon_lbl.setAlignment(Qt.AlignCenter)
        self.icon_lbl.setWordWrap(True)
        layout.addWidget(self.icon_lbl)

        self._render_placeholder()

    def _render_placeholder(self):
        self.icon_lbl.setText("拖拽图标\n至此")
        self.icon_lbl.setObjectName('IconPlaceholderLabel')
        self.setToolTip("可直接将图标图片文件拖拽至此处，或点击浏览选择")

    def _set_drag_active(self, active: bool):
        if self._drag_active != active:
            self._drag_active = active
            self.setProperty('dragActive', 'true' if active else 'false')
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def _extract_local_path(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                local_file = url.toLocalFile()
                if local_file and os.path.exists(local_file):
                    if not self.filter_exts or any(local_file.lower().endswith(ext) for ext in self.filter_exts):
                        return os.path.normpath(local_file)
        elif mime.hasText():
            text = mime.text().strip().strip('"').strip("'")
            if text.startswith('file:///'):
                text = text[8:]
            if text and os.path.exists(text):
                if not self.filter_exts or any(text.lower().endswith(ext) for ext in self.filter_exts):
                    return os.path.normpath(text)
        return None

    def dragEnterEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
            self._set_drag_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_active(False)
        event.accept()

    def dropEvent(self, event):
        self._set_drag_active(False)
        path = self._extract_local_path(event)
        if path:
            if self.target_edit:
                self.target_edit.setText(path)
            self.file_dropped.emit(path)
            event.acceptProposedAction()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.target_edit:
            cur = self.target_edit.text().strip().strip('"').strip("'")
            if cur and os.path.isdir(cur):
                start_dir = cur
            elif cur and os.path.exists(cur):
                start_dir = os.path.dirname(cur)
            else:
                start_dir = PROJECT_ROOT
            path, _ = QFileDialog.getOpenFileName(
                self, '选择图标文件', start_dir, '图片文件 (*.png *.jpg *.jpeg *.webp);;所有文件 (*.*)'
            )
            if path:
                self.target_edit.setText(os.path.normpath(path))
        super().mousePressEvent(event)

    def update_preview(self, path, info_label=None):
        path = (path or '').strip().strip('"').strip("'")
        if path and os.path.exists(path) and os.path.isfile(path):
            img = QImage(path)
            if not img.isNull():
                scaled = QPixmap.fromImage(img).scaled(54, 54, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.icon_lbl.setText("")
                self.icon_lbl.setPixmap(scaled)
                tip = f"已载入图标: {os.path.basename(path)}\n尺寸: {img.width()} × {img.height()}\n路径: {path}"
                self.setToolTip(tip)
                if info_label:
                    info_label.setText(f"✓ 已载入原图: {img.width()}×{img.height()} ({os.path.basename(path)})")
                    info_label.setStyleSheet("color: #059669; font-size: 11px; font-weight: 500;")
                    info_label.setVisible(True)
                return
        self._render_placeholder()
        if info_label:
            if path and os.path.isdir(path):
                candidate = None
                for name in ('icon.png', 'app_icon.png', 'logo.png', 'icon.jpg', 'icon.webp'):
                    cand = os.path.join(path, name)
                    if os.path.isfile(cand):
                        candidate = name
                        break
                if candidate:
                    info_label.setText(f"✓ 在该目录下检测到可用图标: {candidate}（将自动采用）")
                    info_label.setStyleSheet("color: #059669; font-size: 11px; font-weight: 500;")
                    info_label.setVisible(True)
                else:
                    info_label.setText("")
                    info_label.setVisible(False)
            elif path:
                info_label.setText(f"⚠ 未找到指定图标文件: {path}，将沿用默认图标")
                info_label.setStyleSheet("color: #DC2626; font-size: 11px;")
                info_label.setVisible(True)
            else:
                info_label.setText("")
                info_label.setVisible(False)


class InlineDropBox(QFrame):
    """大尺寸 (76x76) 图标拖拽与清晰预览盒子。"""
    file_dropped = Signal(str)

    def __init__(self, target_edit=None, filter_exts=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.target_edit = target_edit
        self.filter_exts = [ext.lower().strip() for ext in (filter_exts or ['.png', '.jpg', '.jpeg', '.webp'])]
        self._drag_active = False
        self.setAcceptDrops(True)
        self.setFixedSize(76, 76)
        self.setObjectName('InlineDropBox')
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(2)
        layout.setAlignment(Qt.AlignCenter)

        self.thumb_lbl = QLabel()
        self.thumb_lbl.setAlignment(Qt.AlignCenter)
        self.thumb_lbl.setVisible(False)
        layout.addWidget(self.thumb_lbl)

        self.icon_glyph = QLabel("⤓")
        self.icon_glyph.setStyleSheet("font-size: 20px; font-weight: 700; color: #2563EB;")
        self.icon_glyph.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.icon_glyph)

        self.text_lbl = QLabel("拖入图标\n至此")
        self.text_lbl.setObjectName('InlineDropText')
        self.text_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.text_lbl)

        self.setToolTip("可直接将图标图片拖拽至此处或左侧输入框，或点击选择文件")

    def _set_drag_active(self, active: bool):
        if self._drag_active != active:
            self._drag_active = active
            self.setProperty('dragActive', 'true' if active else 'false')
            self.style().unpolish(self)
            self.style().polish(self)
            self.update()

    def _extract_local_path(self, event):
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                local_file = url.toLocalFile()
                if local_file and os.path.exists(local_file):
                    if not self.filter_exts or any(local_file.lower().endswith(ext) for ext in self.filter_exts):
                        return os.path.normpath(local_file)
        elif mime.hasText():
            text = mime.text().strip().strip('"').strip("'")
            if text.startswith('file:///'):
                text = text[8:]
            if text and os.path.exists(text):
                if not self.filter_exts or any(text.lower().endswith(ext) for ext in self.filter_exts):
                    return os.path.normpath(text)
        return None

    def dragEnterEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
            self._set_drag_active(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        path = self._extract_local_path(event)
        if path:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_active(False)
        event.accept()

    def dropEvent(self, event):
        self._set_drag_active(False)
        path = self._extract_local_path(event)
        if path:
            if self.target_edit:
                self.target_edit.setText(path)
            self.file_dropped.emit(path)
            event.acceptProposedAction()
        else:
            event.ignore()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.target_edit:
            cur = self.target_edit.text().strip().strip('"').strip("'")
            if cur and os.path.isdir(cur):
                start_dir = cur
            elif cur and os.path.exists(cur):
                start_dir = os.path.dirname(cur)
            else:
                start_dir = PROJECT_ROOT
            path, _ = QFileDialog.getOpenFileName(
                self, '选择图标文件', start_dir, '图片文件 (*.png *.jpg *.jpeg *.webp);;所有文件 (*.*)'
            )
            if path:
                self.target_edit.setText(os.path.normpath(path))
        super().mousePressEvent(event)

    def update_state(self, path, info_label=None):
        path = (path or '').strip().strip('"').strip("'")
        if path and os.path.exists(path) and os.path.isfile(path):
            img = QImage(path)
            if not img.isNull():
                scaled = QPixmap.fromImage(img).scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.thumb_lbl.setPixmap(scaled)
                self.thumb_lbl.setVisible(True)
                self.icon_glyph.setVisible(False)
                self.text_lbl.setVisible(False)
                tip = f"已载入图标: {os.path.basename(path)}\n尺寸: {img.width()} × {img.height()}\n可拖拽新图片替换，或点击重新选择"
                self.setToolTip(tip)
                if info_label:
                    info_label.setText(f"✓ 已载入原图: {img.width()}×{img.height()} ({os.path.basename(path)})")
                    info_label.setStyleSheet("color: #059669; font-size: 11px; font-weight: 500;")
                    info_label.setVisible(True)
                return
        self.thumb_lbl.clear()
        self.thumb_lbl.setVisible(False)
        self.icon_glyph.setVisible(True)
        self.text_lbl.setText("拖入图标\n至此")
        self.text_lbl.setVisible(True)
        self.setToolTip("可直接将图标图片拖拽至此处或左侧输入框，或点击选择文件")

        if info_label:
            if path and os.path.isdir(path):
                candidate = None
                cand_path = None
                for name in ('icon.png', 'app_icon.png', 'logo.png', 'icon.jpg', 'icon.webp'):
                    cand = os.path.join(path, name)
                    if os.path.isfile(cand):
                        candidate = name
                        cand_path = cand
                        break
                if candidate and cand_path:
                    img = QImage(cand_path)
                    if not img.isNull():
                        scaled = QPixmap.fromImage(img).scaled(68, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        self.thumb_lbl.setPixmap(scaled)
                        self.thumb_lbl.setVisible(True)
                        self.icon_glyph.setVisible(False)
                        self.text_lbl.setVisible(False)
                    info_label.setText(f"✓ 在该目录下检测到可用图标: {candidate}（将自动采用）")
                    info_label.setStyleSheet("color: #059669; font-size: 11px; font-weight: 500;")
                    info_label.setVisible(True)
                else:
                    info_label.setText("")
                    info_label.setVisible(False)
            elif path:
                info_label.setText(f"⚠ 未找到指定图标文件: {path}，将沿用默认图标")
                info_label.setStyleSheet("color: #DC2626; font-size: 11px;")
                info_label.setVisible(True)
            else:
                info_label.setText("")
                info_label.setVisible(False)


# --------------------------------------------------------------------------- #
# 共用卡片与按钮辅助
# --------------------------------------------------------------------------- #
def card(title, meta=None):
    """带标题和元信息栏的现代卡片，返回 (Frame, 内容布局, meta_label)。"""
    frame = QFrame()
    frame.setObjectName('Card')
    root_layout = QVBoxLayout(frame)
    root_layout.setContentsMargins(18, 16, 18, 16)
    root_layout.setSpacing(12)

    meta_lbl = None
    if title:
        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 2)
        head_row.setSpacing(8)

        title_lbl = QLabel(title)
        title_lbl.setObjectName('CardTitle')
        head_row.addWidget(title_lbl)

        head_row.addStretch(1)

        meta_lbl = QLabel(meta or '')
        meta_lbl.setObjectName('CardMeta')
        head_row.addWidget(meta_lbl)

        root_layout.addLayout(head_row)

    return frame, root_layout, meta_lbl


def _button(text, slot, primary=False, danger=False):
    from PySide6.QtWidgets import QPushButton

    btn = QPushButton(text)
    if primary:
        btn.setObjectName('Primary')
    elif danger:
        btn.setObjectName('Danger')
    btn.setCursor(Qt.PointingHandCursor)
    btn.clicked.connect(slot)
    return btn


def _set_clipboard(text: str):
    """安全将文本写入剪贴板，带针对 Windows 瞬时系统锁定的重试保护机制。"""
    cb = QApplication.clipboard()
    if cb is None:
        return
    cb.setText(text)
    app = QApplication.instance()
    if app:
        app.processEvents()
        if cb.text() != text:
            for _ in range(5):
                time.sleep(0.04)
                app.processEvents()
                cb.setText(text)
                app.processEvents()
                if cb.text() == text:
                    break


# --------------------------------------------------------------------------- #
# 后台异步任务线程
# --------------------------------------------------------------------------- #
class PipelineWorker(QThread):
    finished = Signal(dict)
    error = Signal(str)
    progress = Signal(int, int, str)  # (current, total, message)

    def __init__(self, pipeline, text, store_text=None, parent=None):
        super().__init__(parent)
        self.pipeline = pipeline
        self.text = text
        self.store_text = store_text

    def run(self):
        def _on_progress(current, total, msg):
            self.progress.emit(current, total, msg)

        try:
            import inspect
            sig = inspect.signature(self.pipeline)
            kwargs = {}
            if 'progress_cb' in sig.parameters:
                kwargs['progress_cb'] = _on_progress

            if self.store_text is not None:
                res = self.pipeline(self.text, self.store_text, **kwargs)
            else:
                res = self.pipeline(self.text, **kwargs)
            self.finished.emit(res)
        except Exception as exc:
            self.error.emit(str(exc) or type(exc).__name__)


# --------------------------------------------------------------------------- #
# 现代任务进度卡片面板
# --------------------------------------------------------------------------- #
class TaskProgressWidget(QFrame):
    """现代高质感任务进度面板，包含阶段标题、详细说明、耗时统计与平滑渐变进度条。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('ProgressCard')
        self.setVisible(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(6)

        # 顶行：标题与统计信息
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.title_lbl = QLabel("正在执行任务...")
        self.title_lbl.setObjectName('ProgressTitle')
        self.stat_lbl = QLabel("0% · 耗时 0.0s")
        self.stat_lbl.setObjectName('ProgressStat')
        self.stat_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        top_row.addWidget(self.title_lbl, 1)
        top_row.addWidget(self.stat_lbl)
        layout.addLayout(top_row)

        # 详细步骤信息
        self.detail_lbl = QLabel("准备就绪")
        self.detail_lbl.setObjectName('ProgressDetail')
        self.detail_lbl.setWordWrap(True)
        layout.addWidget(self.detail_lbl)

        # 现代渐变进度条
        self.bar = QProgressBar()
        self.bar.setObjectName('TaskProgress')
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)

        # 平滑插值动画与耗时计时器
        self._target_pct = 0
        self._current_pct = 0.0
        self._start_time = 0.0

        self._smooth_timer = QTimer(self)
        self._smooth_timer.setInterval(25)
        self._smooth_timer.timeout.connect(self._on_smooth_tick)

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(200)
        self._elapsed_timer.timeout.connect(self._on_elapsed_tick)

    def start_task(self, title="正在执行任务..."):
        self.title_lbl.setText(f"⚡ {title}")
        self.detail_lbl.setText("正在初始化任务环境...")
        self.stat_lbl.setText("0% · 耗时 0.0s")
        self._target_pct = 0
        self._current_pct = 0.0
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self._start_time = time.time()
        self.setVisible(True)
        self._smooth_timer.start()
        self._elapsed_timer.start()

    def update_progress(self, current, total, msg):
        if total > 0:
            pct = int((current / total) * 100)
            self._target_pct = min(max(pct, 0), 100)
        if msg:
            self.detail_lbl.setText(msg)

    def _on_smooth_tick(self):
        if self._current_pct < self._target_pct:
            diff = self._target_pct - self._current_pct
            step = max(0.4, diff * 0.18)
            self._current_pct = min(self._current_pct + step, float(self._target_pct))
            self.bar.setValue(int(self._current_pct))
            self._update_stat_text()

    def _on_elapsed_tick(self):
        self._update_stat_text()

    def _update_stat_text(self):
        elapsed = time.time() - self._start_time if self._start_time > 0 else 0.0
        pct_display = int(self._current_pct)
        self.stat_lbl.setText(f"{pct_display}% · 耗时 {elapsed:.1f}s")

    def finish_task(self):
        self._target_pct = 100
        self._current_pct = 100.0
        self.bar.setValue(100)
        self._update_stat_text()
        self.detail_lbl.setText("全部步骤执行完成")
        self._smooth_timer.stop()
        self._elapsed_timer.stop()
        try:
            QTimer.singleShot(800, self, lambda: self.setVisible(False))
        except Exception:
            self.setVisible(False)

    def error_task(self, _err_msg=""):
        self._smooth_timer.stop()
        self._elapsed_timer.stop()
        self.setVisible(False)


# --------------------------------------------------------------------------- #
# 单个工具页
# --------------------------------------------------------------------------- #
def build_tool_page(title, subtitle, placeholder, sample, pipeline,
                    stores=None, template=None, convert_label='转换 → 生成 JSON',
                    result_label='转换结果', fields=None, show_sample=True):
    class ToolPage(QWidget):
        status = Signal(str, bool)

        def __init__(self):
            super().__init__()
            self.has_run = False
            self.package = ''
            self.views = []
            self._convert_label = convert_label
            self.bar = None
            self.worker = None
            self.fields = fields
            self.field_edits = {}
            self.target_dir = ''
            self.show_sample = show_sample

            root = QVBoxLayout(self)
            root.setContentsMargins(0, 0, 0, 0)
            root.setSpacing(0)

            if not template:
                root.addWidget(self._make_main(placeholder))
                return

            # ---- 子页签条（模板与参数配置切换）----
            self.bar = QTabBar()
            self.bar.setObjectName('SubBar')
            self.bar.setDocumentMode(True)
            self.bar.setExpanding(False)
            self.bar.currentChanged.connect(self._fit_bar)

            stack = QStackedWidget()
            self.bar.currentChanged.connect(stack.setCurrentIndex)

            stack.addWidget(self._make_main(placeholder))
            self.bar.addTab(title)
            tpl_page = build_template_page(
                template['title'], template['subtitle'], template['load'],
                template['save'], stores[template['store']])
            tpl_page.status.connect(self.status)
            stack.addWidget(tpl_page)
            self.bar.addTab(template.get('tab', '模板'))
            self.stack = stack
            self.tpl_page = tpl_page

            bar_row = QHBoxLayout()
            bar_row.setContentsMargins(20, 12, 20, 0)
            bar_row.setSpacing(0)
            bar_row.addWidget(self.bar)
            bar_row.addStretch(1)
            root.addLayout(bar_row)
            root.addWidget(stack, 1)
            self._fit_bar(0)

        def _fit_bar(self, _index=0):
            if self.bar is None:
                return
            need = sum(self.bar.tabRect(i).width() for i in range(self.bar.count()))
            if need:
                self.bar.setFixedWidth(need + 16)

        def showEvent(self, ev):
            super().showEvent(ev)
            self._fit_bar()

        def _make_main(self, placeholder):
            page = QWidget()
            root = QVBoxLayout(page)
            root.setContentsMargins(0, 14, 0, 10)
            root.setSpacing(12)

            head = QLabel(title)
            head.setObjectName('Title')
            sub = QLabel(subtitle)
            sub.setObjectName('Subtitle')
            sub.setWordWrap(True)
            root.addWidget(head)
            root.addWidget(sub)

            side_by_side = bool(self.fields and any(f['id'] == 'game_icon' for f in self.fields))
            splitter = ModernSplitter(Qt.Horizontal if side_by_side else Qt.Vertical)
            root.addWidget(splitter, 1)

            # ---- 上半部分：输入卡片 ----
            if self.fields:
                in_card, in_layout, self.in_meta = card('参数输入', '表单输入')
                in_layout.setContentsMargins(18, 12, 18, 12)
                in_layout.setSpacing(8)
                spacious_form = any(f['id'] == 'game_icon' for f in self.fields)
                in_card.setMinimumHeight(380)
                form_content = QWidget()
                form_content.setObjectName('ParameterForm')
                form_content.setStyleSheet("QWidget#ParameterForm { background: white; }")
                form_layout = QGridLayout(form_content)
                form_layout.setContentsMargins(0, 0, 8, 0)
                form_layout.setHorizontalSpacing(20)
                form_layout.setVerticalSpacing(8 if side_by_side else 14)
                form_layout.setColumnStretch(0, 1)
                form_layout.setColumnStretch(1, 1)
                self.field_edits = {}
                for field_index, f in enumerate(self.fields):
                    field_widget = QWidget()
                    field_box = QVBoxLayout(field_widget)
                    field_box.setContentsMargins(0, 0, 0, 0)
                    field_box.setSpacing(3 if side_by_side else 6)
                    field_box.setAlignment(Qt.AlignTop)

                    lbl = QLabel(f['label'])
                    lbl.setObjectName('FormLabel')
                    field_box.addWidget(lbl)

                    if f.get('type') == 'file':
                        field_widget.setMinimumHeight(96)
                        edit = DropFileEdit(filter_exts=['.png', '.jpg', '.jpeg', '.webp'])
                        edit.setFixedHeight(max(38, edit.sizeHint().height()))
                        edit.setClearButtonEnabled(True)
                        edit.setPlaceholderText(f.get('placeholder', ''))
                        edit.returnPressed.connect(self.do_convert)
                        edit.textChanged.connect(self._update_form_meta)

                        btn_filter = f.get('filter', '所有文件 (*.*)')
                        browse_btn = _button('浏览…', lambda _=False, e=edit, filt=btn_filter: self._browse_file(e, filt))
                        browse_btn.setFixedSize(70, 32 if len(self.fields) >= 4 else 34)

                        file_layout = QHBoxLayout()
                        file_layout.setContentsMargins(0, 0, 0, 0)
                        file_layout.setSpacing(10)

                        v_left = QVBoxLayout()
                        v_left.setContentsMargins(0, 0, 0, 0)
                        v_left.setSpacing(3 if len(self.fields) >= 4 else 6)

                        h_edit_row = QHBoxLayout()
                        h_edit_row.setContentsMargins(0, 0, 0, 0)
                        h_edit_row.setSpacing(8)
                        h_edit_row.addWidget(edit, 1)
                        h_edit_row.addWidget(browse_btn)
                        v_left.addLayout(h_edit_row)

                        if f.get('hint'):
                            hint_lbl = QLabel(f['hint'])
                            hint_lbl.setObjectName('FormHint')
                            v_left.addWidget(hint_lbl)

                        info_lbl = QLabel()
                        info_lbl.setObjectName('FormHint')
                        info_lbl.setVisible(False)
                        v_left.addWidget(info_lbl)

                        file_layout.addLayout(v_left, 1)

                        drop_box = InlineDropBox(edit, filter_exts=['.png', '.jpg', '.jpeg', '.webp'])
                        file_layout.addWidget(drop_box)

                        field_box.addLayout(file_layout)

                        edit.textChanged.connect(lambda txt, db=drop_box, il=info_lbl: db.update_state(txt, il))
                        if f.get('default'):
                            edit.setText(f['default'])
                            drop_box.update_state(f['default'], info_lbl)
                    elif f.get('type') == 'dir':
                        edit = QLineEdit()
                        edit.setFixedHeight(max(38, edit.sizeHint().height()))
                        edit.setClearButtonEnabled(True)
                        edit.setPlaceholderText(f.get('placeholder', ''))
                        edit.returnPressed.connect(self.do_convert)
                        edit.textChanged.connect(self._update_form_meta)
                        if f.get('default'):
                            edit.setText(f['default'])

                        browse_btn = _button('浏览…', lambda _=False, e=edit: self._browse_dir(e))
                        browse_btn.setFixedSize(70, 32 if len(self.fields) >= 4 else 34)

                        h_edit_row = QHBoxLayout()
                        h_edit_row.setContentsMargins(0, 0, 0, 0)
                        h_edit_row.setSpacing(8)
                        h_edit_row.addWidget(edit, 1)
                        h_edit_row.addWidget(browse_btn)
                        if f['id'] == 'game_asset_dir':
                            self.asset_browse = browse_btn
                            self.h5_path_preview = QLineEdit()
                            self.h5_path_preview.setReadOnly(True)
                            self.h5_path_preview.setFixedHeight(edit.height())
                            self.h5_path_preview.setPlaceholderText('输入项目名称后显示 H5 游戏资源目录')
                            h_edit_row.addWidget(self.h5_path_preview, 1)
                        if f['id'] == 'game_icon':
                            self.game_icon_preview = InlineDropBox(edit)
                            h_edit_row.addWidget(self.game_icon_preview)
                        field_box.addLayout(h_edit_row)

                        if f.get('hint'):
                            hint_lbl = QLabel(f['hint'])
                            hint_lbl.setObjectName('FormHint')
                            field_box.addWidget(hint_lbl)
                    else:
                        edit = QLineEdit()
                        edit.setFixedHeight(max(38, edit.sizeHint().height()))
                        edit.setClearButtonEnabled(True)
                        edit.setPlaceholderText(f.get('placeholder', ''))
                        edit.returnPressed.connect(self.do_convert)
                        edit.textChanged.connect(self._update_form_meta)
                        if f.get('default'):
                            edit.setText(f['default'])
                        field_box.addWidget(edit)

                        if f.get('hint'):
                            hint_lbl = QLabel(f['hint'])
                            hint_lbl.setObjectName('FormHint')
                            field_box.addWidget(hint_lbl)

                    for hint in field_widget.findChildren(QLabel):
                        if hint.objectName() == 'FormHint' and hint is not getattr(self, 'game_icon_preview', None):
                            hint.setWordWrap(True)
                    field_widget.setMinimumHeight(field_widget.sizeHint().height())
                    if spacious_form and field_index < 4:
                        form_layout.addWidget(field_widget, field_index // 2, field_index % 2)
                    else:
                        row_index = field_index - 2 if spacious_form else field_index
                        form_layout.addWidget(field_widget, row_index, 0, 1, 2)
                    self.field_edits[f['id']] = edit
                form_layout.setRowStretch(form_layout.rowCount(), 1)
                form_scroll = QScrollArea()
                form_scroll.setObjectName('ParameterScroll')
                form_scroll.setStyleSheet(
                    "QScrollArea#ParameterScroll { background: white; border: none; }")
                form_scroll.viewport().setStyleSheet("background: white;")
                form_scroll.setWidgetResizable(True)
                form_scroll.setFrameShape(QFrame.NoFrame)
                form_scroll.setWidget(form_content)
                form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                in_layout.addWidget(form_scroll, 1)
                if hasattr(self, 'h5_path_preview'):
                    self.field_edits['game_name'].textChanged.connect(self._update_asset_directory)
                    self.field_edits['game_cn_name'].textChanged.connect(self._update_asset_directory)
                    self._update_asset_directory()
                if 'game_icon' in self.field_edits and 'game_name' in self.field_edits:
                    self._game_icon_root = self.field_edits['game_icon'].text()
                    self.field_edits['game_icon'].textChanged.connect(self._remember_icon_root)
                    self.field_edits['game_name'].textChanged.connect(self._find_project_icon)
                    self._find_project_icon()
                self._update_form_meta()
            else:
                in_card, in_layout, self.in_meta = card('参数输入', '0 行 · 0 字符')
                self.input_edit = CodeEditor()
                self.input_edit.setPlaceholderText(placeholder)
                self.input_edit.setTabChangesFocus(True)
                self.input_edit.text_stats_changed.connect(self._update_in_meta)
                in_layout.addWidget(self.input_edit, 1)

            in_layout.addSpacing(8 if self.fields and len(self.fields) >= 4 else 12)
            row = QHBoxLayout()
            row.setSpacing(10)
            self.convert_btn = _button(self._convert_label, self.do_convert, primary=True)
            self.convert_btn.setToolTip('按上面输入执行（Ctrl+Enter）')
            row.addWidget(self.convert_btn)
            if self.show_sample:
                self.sample_btn = _button('载入示例', self.do_sample)
                row.addWidget(self.sample_btn)
            self.clear_input_btn = _button('一键清理输入框', self.do_clear_inputs)
            self.clear_input_btn.setToolTip('清空所有输入框内容（保留已生成的工程/结果）')
            row.addWidget(self.clear_input_btn)
            self.open_dir_btn = _button('打开工程目录', self.do_open_dir)
            self.open_dir_edit = next((self.field_edits[f['id']] for f in self.fields or []
                                       if f.get('open_directory')), None)
            self.open_dir_btn.setVisible(self.open_dir_edit is not None)
            if self.open_dir_edit is not None:
                self.open_dir_btn.setEnabled(bool(self.open_dir_edit.text().strip()))
                self.open_dir_edit.textChanged.connect(
                    lambda path: self.open_dir_btn.setEnabled(bool(path.strip())))
            row.addWidget(self.open_dir_btn)
            row.addStretch(1)
            if side_by_side:
                in_layout.addLayout(row)
                row = QHBoxLayout()
                row.setSpacing(10)
                row.addStretch(1)
            self.copy_cur_btn = _button('复制当前页', self.do_copy)
            row.addWidget(self.copy_cur_btn)
            row.addWidget(_button('保存为文件…', self.do_save))
            clear_all_btn = _button('清空', self.do_clear, danger=True)
            clear_all_btn.setToolTip('清空输入框及下方所有生成结果')
            row.addWidget(clear_all_btn)
            in_layout.addLayout(row)

            # 现代任务进度面板（默认隐藏，执行时展开）
            self.progress_panel = TaskProgressWidget()
            self.progress_bar = self.progress_panel.bar
            in_layout.addWidget(self.progress_panel)

            splitter.addWidget(in_card)

            # ---- 下半部分：输出结果卡片 ----
            out_card, out_layout, self.out_meta = card(result_label, '就绪')

            self.warn_banner = QLabel()
            self.warn_banner.setObjectName('WarnBanner')
            self.warn_banner.setWordWrap(True)
            self.warn_banner.setVisible(False)
            self.warn_banner.setTextInteractionFlags(Qt.TextBrowserInteraction)
            out_layout.addWidget(self.warn_banner)

            self.result_stack = QStackedWidget()
            self.empty_state = EmptyStateWidget()
            self.result_stack.addWidget(self.empty_state)

            self.tabs = QTabWidget()
            self.tabs.setObjectName('ResultTabs')
            self.tabs.setDocumentMode(True)
            self.tabs.tabBar().setObjectName('ResultBar')
            self.result_stack.addWidget(self.tabs)

            out_layout.addWidget(self.result_stack, 1)
            out_card.setMinimumHeight(120 if (self.fields and len(self.fields) >= 4) else 140)
            splitter.addWidget(out_card)
            splitter.setCollapsible(0, False)
            if side_by_side:
                in_card.setMinimumWidth(520)
                out_card.setMinimumWidth(360)
                splitter.setStretchFactor(0, 1)
                splitter.setStretchFactor(1, 1)
            splitter.setSizes([680, 680] if side_by_side else [540, 280] if (self.fields and len(self.fields) >= 4) else ([420, 230] if self.fields else [350, 450]))

            QShortcut(QKeySequence('Ctrl+Return'), page).activated.connect(self.do_convert)
            return page

        def _browse_dir(self, target_edit):
            cur = target_edit.text().strip().strip('"').strip("'")
            if cur and os.path.isdir(cur):
                start_dir = cur
            elif cur and os.path.exists(cur):
                start_dir = os.path.dirname(cur)
            else:
                start_dir = GAME_ASSET_DIR if os.path.isdir(GAME_ASSET_DIR) else PROJECT_ROOT
            path = QFileDialog.getExistingDirectory(self, '选择目录', start_dir)
            if path:
                target_edit.setText(os.path.normpath(path))
                self._update_form_meta()

        def _browse_file(self, target_edit, filt):
            cur = target_edit.text().strip().strip('"').strip("'")
            if cur and os.path.isdir(cur):
                start_dir = cur
            elif cur and os.path.exists(cur):
                start_dir = os.path.dirname(cur)
            else:
                start_dir = PROJECT_ROOT
            path, _ = QFileDialog.getOpenFileName(self, '选择文件', start_dir, filt)
            if path:
                target_edit.setText(os.path.normpath(path))
                self._update_form_meta()

        def _update_in_meta(self, lines, chars):
            self.in_meta.setText(f'{lines} 行 · {chars} 字符' if chars else '0 行 · 0 字符')

        def _update_asset_directory(self):
            use_archive = bool(self.field_edits['game_cn_name'].text().strip())
            self.field_edits['game_asset_dir'].setVisible(use_archive)
            self.asset_browse.setVisible(use_archive)
            self.h5_path_preview.setVisible(not use_archive)
            path = h5_game_resource_dir(self.field_edits['game_name'].text())
            self.h5_path_preview.setText(path)
            self.h5_path_preview.setToolTip(path)

        def _remember_icon_root(self, value):
            path = value.strip().strip('"').strip("'")
            if os.path.isdir(path):
                self._game_icon_root = path

        def _find_project_icon(self, _name=None):
            name = self.field_edits['game_name'].text()
            path = find_game_icon(self._game_icon_root, name)
            if path:
                self.field_edits['game_icon'].setText(path)

        def _update_form_meta(self):
            if not self.fields:
                return
            req_fields = [f for f in self.fields if f.get('required', True)]
            filled = len([f for f in req_fields if self.field_edits[f['id']].text().strip()])
            total = len(req_fields)
            if 'game_icon' not in self.field_edits:
                self.in_meta.setText(f'{filled}/{total} 项必填已填写')
                return
            icon_edit = self.field_edits.get('game_icon')
            icon_val = icon_edit.text().strip().strip('"').strip("'") if icon_edit else ""
            name_edit = self.field_edits.get('game_name')
            game_name = name_edit.text() if name_edit else ""
            icon_path = find_game_icon(icon_val, game_name)
            preview = getattr(self, 'game_icon_preview', None)
            if preview is not None:
                preview.update_state(icon_path or '')
            if icon_path:
                extra = " · 含自定义图标"
            else:
                extra = " · 沿用默认图标"
            self.in_meta.setText(f'{filled}/{total} 项必填已填写{extra}')

        def _get_input_text(self):
            if self.fields:
                lines = []
                for f in self.fields:
                    val = self.field_edits[f['id']].text().strip()
                    lines.append(f"{f['label']}：{val}")
                return '\n'.join(lines)
            return self.input_edit.toPlainText()

        def say(self, text, ok=False):
            self.status.emit(text, ok)

        def do_convert(self):
            if self.worker is not None and self.worker.isRunning():
                self.say('正在执行中，请稍候…')
                return

            text = self._get_input_text()
            if self.fields:
                empty = [f['label'] for f in self.fields if f.get('required', True) and not self.field_edits[f['id']].text().strip()]
                if empty:
                    msg = f"请填写必要参数：{'、'.join(empty)}"
                    self.say(msg)
                    QMessageBox.information(self, '提示', msg)
                    return
            else:
                if not text.strip():
                    self.say('输入框为空 —— 先粘贴参数，或点「载入示例」看格式')
                    QMessageBox.information(
                        self, '提示',
                        '请先把参数粘贴到上方输入框，或者点「载入示例」快速体验。'
                    )
                    return

            store = stores[template['store']] if template else None
            store_text = store['text'] if store is not None else None

            action_title = self._convert_label.replace('→', '').strip()
            self.convert_btn.setEnabled(False)
            self.convert_btn.setText('处理中…')
            self.progress_panel.start_task(f"正在执行: {action_title}")
            self.say('正在执行，请稍候…')
            self.out_meta.setText('正在处理…')

            worker = PipelineWorker(pipeline, text, store_text, self)
            worker.progress.connect(self._on_worker_progress)
            worker.finished.connect(self._on_worker_finished)
            worker.error.connect(self._on_worker_error)
            self.worker = worker
            worker.start()

        def _on_worker_progress(self, current, total, msg):
            self.progress_panel.update_progress(current, total, msg)
            self.say(msg)

        def _on_worker_finished(self, result):
            self.convert_btn.setEnabled(True)
            self.convert_btn.setText(self._convert_label)
            self.progress_panel.finish_task()

            panes, warnings = result['panes'], result['warnings']
            self._fill_panes(panes, warnings)
            self._show_banner(result.get('alert', ''), warnings, result.get('notice', ''))
            self.package = result.get('package', '')
            self.target_dir = result.get('target_dir', '')
            if self.open_dir_edit is None:
                self.open_dir_btn.setVisible(bool(self.target_dir and os.path.exists(self.target_dir)))
            self.has_run = True

            self.result_stack.setCurrentWidget(self.tabs)
            if warnings:
                self.say('执行完成，有 %d 条警告（点「警告」页签查看）' % len(warnings))
                self.out_meta.setText(f'已生成 · {len(warnings)} 条警告')
            else:
                self.say('执行成功，可以复制或保存文件', ok=True)
                self.out_meta.setText('执行成功 · 正常')

        def _on_worker_error(self, err_msg):
            self.convert_btn.setEnabled(True)
            self.convert_btn.setText(self._convert_label)
            self.progress_panel.error_task(err_msg)
            self.out_meta.setText('执行失败')
            self.say(f'执行出错: {err_msg}')
            QMessageBox.critical(self, '执行出错', f'执行任务过程中发生异常：\n{err_msg}')

        def _show_banner(self, alert, warnings, notice):
            if not alert:
                self.warn_banner.setVisible(False)
                return
            rest = [r for r in (notice,) if r]
            if len(warnings) > 1:
                rest.append('共 %d 条警告，点下方「警告」页签查看全部' % len(warnings))
            self.warn_banner.setText(
                '<div style="font-weight:600"><span style="color:#D97706;font-weight:bold;">[!]</span> %s</div>%s'
                % (escape(alert),
                   '<div style="font-size:12px; margin-top:3px">%s</div>'
                   % escape(' · '.join(rest)) if rest else ''))
            self.warn_banner.setVisible(True)

        def _fill_panes(self, panes, warnings):
            for view in self.views:
                self.tabs.removeTab(self.tabs.indexOf(view))
            self.views = []
            warn_at = -1
            for label, content in panes:
                view = CodeEditor(read_only=True)
                if label == '执行日志':
                    view.setLineWrapMode(QPlainTextEdit.WidgetWidth)
                    view.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
                else:
                    view.setLineWrapMode(QPlainTextEdit.NoWrap)
                view.setPlainText(content)
                if label == WARN_TAB:
                    warn_at = len(self.views)
                    if warnings:
                        view.setStyleSheet('color: %s; background-color: %s;'
                                           % (C_DANGER, C_DANGER_BG))
                self.tabs.addTab(view, label)
                self.views.append(view)
            if warn_at >= 0:
                warn_text = f'{WARN_TAB} ({len(warnings)})' if warnings else WARN_TAB
                self.tabs.setTabText(warn_at, warn_text)
            self.tabs.setCurrentIndex(0)

        def do_copy(self):
            if not self.has_run or not self.views:
                self.say('还没有可复制的内容，请先执行转换')
                return
            label = self.tabs.tabText(self.tabs.currentIndex())
            _set_clipboard(self._current_text())
            self.say('已复制「%s」内容到剪贴板' % label, ok=True)
            if hasattr(self, 'copy_cur_btn') and self.copy_cur_btn:
                orig_text = self.copy_cur_btn.text()
                self.copy_cur_btn.setText('✓ 已复制')
                def _reset():
                    try:
                        self.copy_cur_btn.setText(orig_text)
                    except Exception:
                        pass
                QTimer.singleShot(1500, self, _reset)

        def do_save(self):
            if not self.has_run or not self.views:
                self.say('还没有可保存的内容，请先执行转换')
                return
            path, _ = QFileDialog.getSaveFileName(
                self, '保存 JSON', '广告配置_%s.json' % (self.package or '参数'),
                'JSON 文件 (*.json);;所有文件 (*.*)')
            if not path:
                return
            try:
                with open(path, 'w', encoding='utf-8') as fh:
                    fh.write(self.views[0].toPlainText())
            except OSError as exc:
                QMessageBox.critical(self, '保存失败', str(exc))
                return
            self.say('已成功保存至 %s' % path, ok=True)

        def do_sample(self):
            if self.fields:
                for f in self.fields:
                    self.field_edits[f['id']].setText(f.get('sample', ''))
                self._update_form_meta()
                self.say('已载入示例参数 —— 确认后点击「%s」' % self._convert_label)
            else:
                self.input_edit.setPlainText(sample)
                self.say('已载入示例参数 —— 替换为实际参数后点击转换')

        def do_clear_inputs(self):
            if self.worker is not None and self.worker.isRunning():
                self.say('当前任务正在执行中，无法清空')
                return
            if self.fields:
                for f in self.fields:
                    edit = self.field_edits.get(f['id'])
                    if edit:
                        default_val = f.get('default', '')
                        edit.setText(default_val)
                self._update_form_meta()
                if self.fields and self.fields[0]['id'] in self.field_edits:
                    self.field_edits[self.fields[0]['id']].setFocus()
                self.say('已清空所有输入框', ok=True)
            else:
                self.input_edit.clear()
                self.input_edit.setFocus()
                self.say('已清空输入框内容', ok=True)

        def do_clear(self):
            if self.worker is not None and self.worker.isRunning():
                self.say('当前任务正在执行中，无法清空')
                return
            self.do_clear_inputs()
            for view in self.views:
                view.clear()
            self.tabs.clear()
            self.views = []
            self.warn_banner.setVisible(False)
            self.has_run = False
            self.package = ''
            self.target_dir = ''
            self.open_dir_btn.setVisible(self.open_dir_edit is not None)
            self.result_stack.setCurrentWidget(self.empty_state)
            self.out_meta.setText('已清空')
            self.say('已清空所有内容')

        def do_open_dir(self):
            path = (self.open_dir_edit.text().strip().strip('"') if self.open_dir_edit is not None
                    else self.target_dir)
            if not path or not os.path.isdir(path):
                self.say('工程目录尚未生成或不存在')
                return
            try:
                if os.name == 'nt':
                    os.startfile(os.path.normpath(path))
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', path])
                else:
                    subprocess.Popen(['xdg-open', path])
                self.say(f'已打开工程目录: {path}', ok=True)
            except Exception as exc:
                self.say(f'打开目录失败: {exc}')

        def _current_text(self):
            idx = self.tabs.currentIndex()
            if 0 <= idx < len(self.views):
                return self.views[idx].toPlainText()
            return ''

    return ToolPage()


# --------------------------------------------------------------------------- #
# 模板编辑页
# --------------------------------------------------------------------------- #
def build_template_page(title, subtitle, load, save, store):
    class TemplatePage(QWidget):
        status = Signal(str, bool)

        def __init__(self):
            super().__init__()
            self.load, self.save = load, save

            root = QVBoxLayout(self)
            root.setContentsMargins(0, 14, 0, 10)
            root.setSpacing(12)

            head = QLabel(title)
            head.setObjectName('Title')
            sub = QLabel(subtitle)
            sub.setObjectName('Subtitle')
            sub.setWordWrap(True)
            root.addWidget(head)
            root.addWidget(sub)

            card_frame, card_layout, self.meta_lbl = card('模板代码', 'JSON')
            self.edit = CodeEditor()
            self.edit.setTabChangesFocus(True)
            self.edit.setLineWrapMode(QPlainTextEdit.NoWrap)
            self.edit.text_stats_changed.connect(
                lambda l, c: self.meta_lbl.setText(f'{l} 行 · {c} 字符')
            )
            card_layout.addWidget(self.edit, 1)

            row = QHBoxLayout()
            row.setSpacing(8)
            row.addWidget(_button('保存模板', self.do_save, primary=True))
            row.addWidget(_button('重新载入', self.do_reload))
            self.copy_tpl_btn = _button('复制模板', self.do_copy)
            row.addWidget(self.copy_tpl_btn)
            row.addStretch(1)
            row.addWidget(_button('格式化 JSON', self.do_format))
            card_layout.addLayout(row)

            root.addWidget(card_frame, 1)

            self.edit.setPlainText(store['text'])
            self.saved_text = self.edit.toPlainText()

            self.edit.textChanged.connect(
                lambda: store.__setitem__('text', self.edit.toPlainText()))

        def say(self, text, ok=False):
            self.status.emit(text, ok)

        def do_save(self):
            err = self.save(self.edit.toPlainText())
            if err:
                self.say(err)
                QMessageBox.warning(self, '模板保存未成功', err)
                return
            self.saved_text = self.edit.toPlainText()
            self.say('模板已成功保存 —— 后续转换将采用此配置', ok=True)

        def do_reload(self):
            if (self.edit.toPlainText() != self.saved_text
                    and QMessageBox.question(
                        self, '重新载入',
                        '当前模板有尚未保存的更改，重新载入将丢弃这些更改，是否继续？'
                    ) != QMessageBox.Yes):
                return
            text, err = self.load()
            if text:
                self.edit.setPlainText(text)
                self.saved_text = text
            self.say('已重新载入模板' + ('（%s）' % err if err else ''), ok=not err)

        def do_copy(self):
            text = self.edit.toPlainText().strip()
            if not text:
                self.say('模板内容为空，暂无内容可复制')
                return
            _set_clipboard(self.edit.toPlainText())
            self.say('模板内容已复制到剪贴板', ok=True)
            if hasattr(self, 'copy_tpl_btn') and self.copy_tpl_btn:
                orig_text = self.copy_tpl_btn.text()
                self.copy_tpl_btn.setText('✓ 已复制')
                def _reset():
                    try:
                        self.copy_tpl_btn.setText(orig_text)
                    except Exception:
                        pass
                QTimer.singleShot(1500, self, _reset)

        def do_format(self):
            import json
            try:
                data = json.loads(self.edit.toPlainText())
            except ValueError as exc:
                self.say('模板非有效 JSON 格式：%s' % exc)
                return
            self.edit.setPlainText(json.dumps(data, ensure_ascii=False, indent=4))
            self.say('已按 4 空格缩进格式化完成', ok=True)

    return TemplatePage()


# --------------------------------------------------------------------------- #
# 主窗口
# --------------------------------------------------------------------------- #
def build_window(tools):
    class MainWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle('广告参数配置工具')
            self.resize(1180, 840)
            self.setMinimumSize(960, 680)

            self.setWindowIcon(icon.for_window())
            qapp = QApplication.instance()
            if qapp is not None:
                qapp.setWindowIcon(icon.pixmap())

            # ---- 顶部一体化导航应用栏 ----
            header = QFrame()
            header.setObjectName('AppHeader')
            header_layout = QHBoxLayout(header)
            header_layout.setContentsMargins(20, 10, 20, 10)
            header_layout.setSpacing(16)

            # Logo & 标题区
            brand_box = QHBoxLayout()
            brand_box.setSpacing(8)

            logo_lbl = QLabel()
            logo_lbl.setPixmap(icon.pixmap().scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            brand_box.addWidget(logo_lbl)

            title_lbl = QLabel('广告配置中心')
            title_lbl.setObjectName('AppLogoTitle')
            brand_box.addWidget(title_lbl)

            self.pro_btn = QPushButton('PRO')
            self.pro_btn.setObjectName('AppBadge')
            self.pro_btn.setCursor(Qt.PointingHandCursor)
            self.pro_btn.setToolTip('点击：快速复制 quick_copy.txt 内容到剪贴板\n右键：打开/编辑快速拷贝文件')
            self.pro_btn.clicked.connect(self._on_pro_btn_clicked)
            self.pro_btn.setContextMenuPolicy(Qt.CustomContextMenu)
            self.pro_btn.customContextMenuRequested.connect(self._on_pro_btn_menu)

            self.mi_btn = QPushButton('MI')
            self.mi_btn.setObjectName('AppBadgeMi')
            self.mi_btn.setCursor(Qt.PointingHandCursor)
            self.mi_btn.setToolTip('点击：快速复制 quick_copy_mi.txt 内容到剪贴板\n右键：打开/编辑快速拷贝文件')
            self.mi_btn.clicked.connect(self._on_mi_btn_clicked)
            self.mi_btn.setContextMenuPolicy(Qt.CustomContextMenu)
            self.mi_btn.customContextMenuRequested.connect(self._on_mi_btn_menu)

            brand_box.setContentsMargins(0, 0, 8, 0)
            brand_box.addWidget(self.pro_btn)
            brand_box.addWidget(self.mi_btn)
            header_layout.addLayout(brand_box)

            # 工具栏胶囊 Tabs
            self.tool_bar = QTabBar()
            self.tool_bar.setObjectName('ToolBar')
            self.tool_bar.setDocumentMode(True)
            self.tool_bar.setExpanding(False)
            self.tool_bar.setUsesScrollButtons(True)
            self.tool_bar.setElideMode(Qt.ElideNone)
            header_layout.addWidget(self.tool_bar, 1)

            # ---- 内容栈 ----
            self.stack = QStackedWidget()
            self.tool_bar.currentChanged.connect(self.stack.setCurrentIndex)

            body = QWidget()
            body_layout = QVBoxLayout(body)
            body_layout.setContentsMargins(20, 6, 20, 14)
            body_layout.setSpacing(0)
            body_layout.addWidget(self.stack)

            host = QWidget()
            host_layout = QVBoxLayout(host)
            host_layout.setContentsMargins(0, 0, 0, 0)
            host_layout.setSpacing(0)
            host_layout.addWidget(header)
            host_layout.addWidget(body, 1)
            self.setCentralWidget(host)

            # ---- 底部现代状态栏 ----
            status_container = QWidget()
            status_row = QHBoxLayout(status_container)
            status_row.setContentsMargins(0, 0, 0, 0)
            status_row.setSpacing(8)

            self.status_dot = QLabel()
            self.status_dot.setFixedSize(8, 8)
            status_row.addWidget(self.status_dot)

            self._status = QLabel('就绪')
            self._status.setObjectName('Status')
            status_row.addWidget(self._status)

            self.statusBar().addWidget(status_container, 1)

            right_info = QLabel('Ctrl + Enter 执行  |  UTF-8')
            right_info.setObjectName('StatusRight')
            self.statusBar().addPermanentWidget(right_info)

            self.set_status('就绪 —— 选择上方功能页签，粘贴参数后点击「转换 → 生成 JSON」')

            self.pages = []

            for spec in tools:
                if spec.get('custom_page_builder'):
                    page = spec['custom_page_builder']()
                else:
                    template = spec.get('template')
                    stores = ({template['store']: {'text': template['load']()[0]}}
                              if template else None)
                    page = build_tool_page(
                        spec['title'], spec['subtitle'], spec.get('placeholder', ''),
                        spec.get('sample', ''), spec['pipeline'], stores, template,
                        convert_label=spec.get('convert_label', '转换 → 生成 JSON'),
                        result_label=spec.get('result_label', '转换结果'),
                        fields=spec.get('fields'),
                        show_sample=spec.get('show_sample', True))
                if hasattr(page, 'status'):
                    page.status.connect(self.set_status)

                self.tool_bar.addTab(spec['tab'])
                self.stack.addWidget(page)
                self.pages.append(page)

        def showEvent(self, event):
            super().showEvent(event)
            self._fit_tool_bar()

        def _fit_tool_bar(self):
            bar = self.tool_bar
            need = sum(bar.tabRect(i).width() for i in range(bar.count()))
            if need:
                bar.setFixedWidth(need + 16)

        def _get_or_create_quick_copy_file(self, target_file=QUICK_COPY_FILE):
            if not os.path.exists(target_file):
                try:
                    os.makedirs(os.path.dirname(target_file), exist_ok=True)
                    with open(target_file, 'w', encoding='utf-8') as f:
                        f.write('')
                except Exception:
                    pass
            return target_file

        def _open_quick_copy_file(self, target_file=QUICK_COPY_FILE):
            file_path = self._get_or_create_quick_copy_file(target_file)
            try:
                if os.name == 'nt':
                    os.startfile(file_path)
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', file_path])
                else:
                    subprocess.Popen(['xdg-open', file_path])
                self.set_status(f'已打开快速拷贝文件: {file_path}', ok=True)
            except Exception as exc:
                self.set_status(f'打开文件失败: {exc}')

        def _open_quick_copy_dir(self, target_file=QUICK_COPY_FILE):
            file_path = self._get_or_create_quick_copy_file(target_file)
            dir_path = os.path.dirname(file_path)
            try:
                if os.name == 'nt':
                    os.startfile(dir_path)
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', dir_path])
                else:
                    subprocess.Popen(['xdg-open', dir_path])
            except Exception as exc:
                self.set_status(f'打开目录失败: {exc}')

        def _open_quick_copy_mi_file(self):
            self._open_quick_copy_file(QUICK_COPY_MI_FILE)

        def _open_quick_copy_mi_dir(self):
            self._open_quick_copy_dir(QUICK_COPY_MI_FILE)

        def _execute_quick_copy(self, target_file, btn_widget, file_label, btn_name):
            file_path = self._get_or_create_quick_copy_file(target_file)
            content = ''
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except UnicodeDecodeError:
                try:
                    with open(file_path, 'r', encoding='gbk') as f:
                        content = f.read()
                except Exception as exc:
                    self.set_status(f'读取快速拷贝文件失败: {exc}')
                    return
            except Exception as exc:
                self.set_status(f'读取快速拷贝文件失败: {exc}')
                return

            if not content.strip():
                self.set_status(f'{file_label} 内容为空，请先在文件中写入要拷贝的内容（右键 {btn_name} 可编辑）')
                reply = QMessageBox.information(
                    self, '提示',
                    f'快速拷贝文件内容为空！\n\n'
                    f'文件路径：\n{file_path}\n\n'
                    '点击「确定」将自动为您打开该文件，写入要快速拷贝的内容后保存即可。',
                    QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Ok
                )
                if reply == QMessageBox.Ok:
                    self._open_quick_copy_file(target_file)
                return

            _set_clipboard(content)
            char_count = len(content)
            line_count = len(content.splitlines())
            self.set_status(f'已复制 {file_label} 内容到剪贴板 ({line_count} 行 · {char_count} 字符)', ok=True)
            orig_text = btn_widget.text()
            btn_widget.setText('✓ 已复制')
            def _reset():
                try:
                    btn_widget.setText(orig_text)
                except Exception:
                    pass
            QTimer.singleShot(1500, self, _reset)

        def _on_pro_btn_menu(self, pos):
            menu = QMenu(self)
            act_edit = menu.addAction('📝 编辑快速拷贝内容 (quick_copy.txt)')
            act_edit.triggered.connect(self._open_quick_copy_file)
            act_dir = menu.addAction('📂 打开文件所在文件夹')
            act_dir.triggered.connect(self._open_quick_copy_dir)
            menu.exec(self.pro_btn.mapToGlobal(pos))

        def _on_pro_btn_clicked(self):
            self._execute_quick_copy(QUICK_COPY_FILE, self.pro_btn, 'quick_copy.txt', 'PRO')

        def _on_mi_btn_menu(self, pos):
            menu = QMenu(self)
            act_edit = menu.addAction('📝 编辑快速拷贝内容 (quick_copy_mi.txt)')
            act_edit.triggered.connect(self._open_quick_copy_mi_file)
            act_dir = menu.addAction('📂 打开文件所在文件夹')
            act_dir.triggered.connect(self._open_quick_copy_mi_dir)
            menu.exec(self.mi_btn.mapToGlobal(pos))

        def _on_mi_btn_clicked(self):
            self._execute_quick_copy(QUICK_COPY_MI_FILE, self.mi_btn, 'quick_copy_mi.txt', 'MI')

        def set_status(self, text, ok=False):
            self._status.setText(text)
            if ok:
                self._status.setObjectName('StatusOk')
                self.status_dot.setStyleSheet('background-color: #10B981; border-radius: 4px;')
            elif '警告' in text or '⚠' in text:
                self._status.setObjectName('StatusWarn')
                self.status_dot.setStyleSheet('background-color: #F59E0B; border-radius: 4px;')
            elif '错误' in text or '失败' in text:
                self._status.setObjectName('Status')
                self.status_dot.setStyleSheet('background-color: #EF4444; border-radius: 4px;')
            else:
                self._status.setObjectName('Status')
                self.status_dot.setStyleSheet('background-color: #94A3B8; border-radius: 4px;')

            self._status.style().unpolish(self._status)
            self._status.style().polish(self._status)

    return MainWindow()


def run(tools):
    """启动图形界面应用。"""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName('广告参数配置工具')
    app.setFont(QFont(F_UI, 10))
    app.setStyleSheet(QSS)
    win = build_window(tools)
    icon.apply(app, win)
    win.show()
    if '--dev' in sys.argv:
        from ..dev_reload import install
        install(win)
    app.exec()
