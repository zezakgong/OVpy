"""开发模式的文件监控、状态恢复与进程重启。"""

import ast
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from PySide6.QtCore import QTimer, QThread
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

STATE_ENV = "APP_TOOLS_DEV_STATE"


def snapshot(root):
    return {
        str(path): (path.stat().st_mtime_ns, path.stat().st_size)
        for path in root.rglob("*.py")
        if not any(part in (".git", ".venv", "venv", "__pycache__") for part in path.relative_to(root).parts)
    }


def input_widgets(page):
    return [
        widget for widget in page.findChildren(QWidget)
        if isinstance(widget, (QLineEdit, QPlainTextEdit)) and not widget.isReadOnly()
    ]


def install(window):
    root = Path(__file__).resolve().parent
    state_path = os.environ.pop(STATE_ENV, "")
    if state_path:
        try:
            state = json.loads(Path(state_path).read_text(encoding="utf-8"))
            for index, page in enumerate(window.pages):
                name = window.tool_bar.tabText(index)
                saved = state.get("pages", {}).get(name, [])
                for widget, value in zip(input_widgets(page), saved):
                    if isinstance(widget, QLineEdit):
                        widget.setText(value)
                    elif not widget.isReadOnly():
                        widget.setPlainText(value)
            active = state.get("tab", "")
            for index in range(window.tool_bar.count()):
                if window.tool_bar.tabText(index) == active:
                    window.tool_bar.setCurrentIndex(index)
            window.restoreGeometry(bytes.fromhex(state.get("geometry", "")))
        except (OSError, ValueError, TypeError) as exc:
            window.set_status(f"开发模式：恢复输入失败，{exc}")
        finally:
            Path(state_path).unlink(missing_ok=True)

    baseline = snapshot(root)
    pending = None
    changed_at = 0.0
    timer = QTimer(window)

    def check():
        nonlocal baseline, pending, changed_at
        try:
            current = snapshot(root)
            if current == baseline:
                pending = None
                return
            if current != pending:
                pending = current
                changed_at = time.monotonic()
                return
            if time.monotonic() - changed_at < 1.0:
                return
            if any(thread.isRunning() for thread in window.findChildren(QThread)):
                window.set_status("开发模式：发现代码更新，等待当前任务完成")
                return
            for filename in current:
                if current[filename] != baseline.get(filename):
                    ast.parse(Path(filename).read_bytes(), filename=filename)
            pages = {}
            for index, page in enumerate(window.pages):
                pages[window.tool_bar.tabText(index)] = [
                    widget.text() if isinstance(widget, QLineEdit) else widget.toPlainText()
                    for widget in input_widgets(page)
                ]
            state = {
                "pages": pages,
                "tab": window.tool_bar.tabText(window.tool_bar.currentIndex()),
                "geometry": bytes(window.saveGeometry()).hex(),
            }
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json", delete=False) as target:
                json.dump(state, target, ensure_ascii=False)
                filename = target.name
            os.environ[STATE_ENV] = filename
            os.execv(sys.executable, [sys.executable, "-B", str(root / "__main__.py"), "--dev"])
        except (OSError, SyntaxError, ValueError) as exc:
            window.set_status(f"开发模式：暂未重载，{exc}")
            baseline = pending or baseline

    timer.timeout.connect(check)
    timer.start(800)
    window._dev_reload_timer = timer
    window.set_status("开发模式已开启，保存 Python 文件后自动重载")
