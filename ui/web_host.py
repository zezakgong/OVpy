"""pywebview 现代桌面壳启动器（内置本地静态 HTTP 服务，彻底避免 file:// 与 Windows .js MIME 问题）。"""

import functools
import http.server
import mimetypes
import os
import socketserver
import threading

import webview

from . import theme
from .web_bridge import WebBridge

WEB_DIST_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'web_dist',
)
APP_ICON_ICO = os.path.join(WEB_DIST_DIR, 'app_icon.ico')

# Windows 注册表常把 .js 误映射为 text/plain，会导致 WebView2 拒绝加载 ES Module 并白屏。
_EXPLICIT_MIMES = {
    '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.html': 'text/html; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.woff2': 'font/woff2',
    '.ico': 'image/x-icon',
}

for _ext, _mime in _EXPLICIT_MIMES.items():
    mimetypes.add_type(_mime.split(';')[0], _ext)


def has_web_dist() -> bool:
    return os.path.isfile(os.path.join(WEB_DIST_DIR, 'index.html'))


class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    """静默静态文件处理器，强制返回正确的 JS/CSS MIME 类型。"""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        **_EXPLICIT_MIMES,
    }

    def guess_type(self, path):
        _, ext = os.path.splitext(str(path))
        if ext.lower() in _EXPLICIT_MIMES:
            return _EXPLICIT_MIMES[ext.lower()]
        return super().guess_type(path)

    def end_headers(self):
        # Vite 哈希资源长缓存（二次启动秒开），入口 HTML 禁用缓存防旧版本
        path = (self.path or '').split('?', 1)[0]
        if path.startswith('/assets/'):
            self.send_header('Cache-Control', 'public, max-age=31536000, immutable')
        else:
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, _format, *_args):
        # pythonw.exe 下 stdout/stderr 可能为 None，屏蔽日志防止异常
        pass


class _LocalThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _start_static_server(directory: str):
    handler = functools.partial(_QuietStaticHandler, directory=directory)
    server = _LocalThreadingServer(('127.0.0.1', 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f'http://127.0.0.1:{port}/index.html'


def run_web_gui(debug: bool = False, dev: bool = False):
    index_html = os.path.join(WEB_DIST_DIR, 'index.html')
    if not os.path.isfile(index_html):
        raise FileNotFoundError(
            f'未找到前端构建产物: {index_html}\n'
            f'请先在 app_tools/web 目录下执行 npm install && npm run build'
        )

    # 设置独立的 AppUserModelID，避免 Windows 任务栏归入 pythonw.exe 并沿用其旧图标
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('ovtools.desktop.app')
        except Exception:
            pass

    server, url = _start_static_server(WEB_DIST_DIR)
    bridge = WebBridge()
    mode = theme.load_saved_theme_mode()
    bg = '#090D14' if mode == 'dark' else '#F4F6FA'
    icon_path = APP_ICON_ICO if os.path.isfile(APP_ICON_ICO) else None

    try:
        window = webview.create_window(
            title='OV Tools · 海外应用配置与构建台',
            url=url,
            js_api=bridge,
            width=1380,
            height=880,
            min_size=(1040, 700),
            background_color=bg,
            text_select=True,
        )
        bridge.bind_window(window)
        if dev:
            from ..dev_reload import install
            install(window)

        # Windows 上优先使用 Edge WebView2，并传入多尺寸 ICO 替换标题栏与任务栏图标
        webview.start(
            debug=debug,
            gui='edgechromium' if os.name == 'nt' else None,
            icon=icon_path,
        )
    finally:
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
