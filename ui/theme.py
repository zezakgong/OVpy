"""主题偏好持久化（light / dark），供 pywebview 与 React 前端共用。"""

import json
import os

_VALID_MODES = ('light', 'dark')
_PREFS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    '.ui_prefs.json',
)
_CURRENT_MODE = 'light'


def _read_prefs() -> dict:
    try:
        if os.path.isfile(_PREFS_PATH):
            with open(_PREFS_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _write_prefs(data: dict) -> None:
    try:
        with open(_PREFS_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def load_saved_theme_mode() -> str:
    """读取上次保存的主题偏好（light / dark）。"""
    mode = _read_prefs().get('theme', 'light')
    return mode if mode in _VALID_MODES else 'light'


def save_theme_mode(mode: str) -> None:
    """持久化主题偏好到 app_tools/.ui_prefs.json。"""
    if mode not in _VALID_MODES:
        return
    data = _read_prefs()
    data['theme'] = mode
    _write_prefs(data)


def current_mode() -> str:
    return _CURRENT_MODE


def set_current_mode(mode: str) -> str:
    global _CURRENT_MODE
    if mode in _VALID_MODES:
        _CURRENT_MODE = mode
        save_theme_mode(mode)
    return _CURRENT_MODE
