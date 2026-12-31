"""pywebview <-> Python 业务层桥接 API。

所有耗时操作（pipeline 执行、批量白包工程创建）均在后台线程运行，
并通过 `window.evaluate_js("window.__ovBridgeEvent && window.__ovBridgeEvent(...)")`
向前端实时推送事件。
"""

import base64
import hashlib
import inspect
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

from . import theme
from .. import (
    DKJ_SAMPLE_TEXT, GOOGLE_SAMPLE_TEXT, MI_SAMPLE_TEXT, OV_SAMPLE_TEXT,
    INPUT_PLACEHOLDER, MI_INPUT_PLACEHOLDER, DKJ_INPUT_PLACEHOLDER,
    GOOGLE_INPUT_PLACEHOLDER,
)
from .. import build_env
from ..env_check import CONFIG_FILE as ENV_CONFIG_FILE
from ..image_util import (
    ALLOWED_IMAGE_EXTS, MAX_IMAGE_BYTES, image_to_thumbnail_data_url,
)
from ..game_project import (
    DEFAULT_GAME_ASSET_DIR, DEFAULT_GAME_ICON_ROOT_DIR, DEFAULT_H5_PROJECT_ROOT_DIR, DEFAULT_GIT_BRANCH,
    DEFAULT_GIT_COMMIT_MSG, DEFAULT_GIT_REMOTE_BASE, DEFAULT_OUTPUT_PATH,
    create_game_projects_batch, find_existing_project_icon,
    find_project_icon_file, format_batch_summary, parse_batch_game_project_input,
    parse_topon_ad_text, replace_project_icon, replace_project_icons_batch,
    validate_batch_items, _resolve_game_asset_source,
)
from ..mi_ads import load_template as load_mi_template, save_template as save_mi_template
from ..ov_dkj import ov_dkj_pipeline
from ..mi_ads import mi_pipeline
from ..packer import (
    DEFAULT_PACKER_COMMIT_MSG,
    apply_manifest_landscape as run_apply_manifest_landscape,
    check_project_ready as check_packer_ready,
    commit_packer_git as run_commit_packer_git,
    detect_manifest_landscape,
    detect_package as detect_packer_package,
    packer_pipeline,
)
from ..google_sign import google_sign_pipeline
from ..honor_jks import honor_jks_pipeline
from ..privacy_update import privacy_update_pipeline
from ..version_bump import (
    DEFAULT_COMMIT_MESSAGE, check_project_match, version_bump_pipeline,
)
from ..project_search import (
    find_android_studio_exe, load_search_paths, open_in_android_studio,
    save_search_paths, scan_projects as ps_scan_projects,
    search_projects as ps_search_projects,
)

try:
    from ..paths_config import QUICK_COPY_FILE, QUICK_COPY_MI_FILE
except ImportError:
    _app_tools_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    QUICK_COPY_FILE = os.path.join(_app_tools_dir, 'quick_copy.txt')
    QUICK_COPY_MI_FILE = os.path.join(_app_tools_dir, 'quick_copy_mi.txt')

_PIPELINES = {
    'ov': ov_dkj_pipeline,
    'mi': mi_pipeline,
    'packer': packer_pipeline,
    'google': google_sign_pipeline,
    'honor': honor_jks_pipeline,
    'privacy_update': privacy_update_pipeline,
    'version': version_bump_pipeline,
}


def _open_os_path(path: str) -> bool:
    if not path or not os.path.exists(path):
        return False
    try:
        if os.name == 'nt':
            os.startfile(os.path.normpath(path))
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
        return True
    except Exception:
        return False


_THUMB_CACHE: dict[tuple[str, float, int], str] = {}
_ICON_LOOKUP_CACHE: dict[tuple[str, str], tuple[str, float]] = {}
_CACHE_LOCK = threading.Lock()
_ICON_CACHE_TTL = 60.0
_THUMB_CACHE_MAX = 256
_THUMB_SIZE = 96


def _image_to_data_url(path: str, max_size: int = _THUMB_SIZE) -> str:
    """将本地图标缩略为 96×96 WebP data URL 并线程安全缓存，IPC 传输体积降低百倍以上。"""
    if not path or not os.path.isfile(path):
        return ''
    try:
        st = os.stat(path)
        if st.st_size > MAX_IMAGE_BYTES:
            return ''
        key = (os.path.normpath(path), st.st_mtime, st.st_size)
        with _CACHE_LOCK:
            cached = _THUMB_CACHE.get(key)
        if cached is not None:
            return cached

        data_url = image_to_thumbnail_data_url(path, max_size=max_size)
        if data_url:
            with _CACHE_LOCK:
                if len(_THUMB_CACHE) >= _THUMB_CACHE_MAX:
                    _THUMB_CACHE.pop(next(iter(_THUMB_CACHE)), None)
                _THUMB_CACHE[key] = data_url
        return data_url
    except Exception:
        return ''


class WebBridge:
    """暴露给前端 `window.pywebview.api` 的全部方法。"""

    def __init__(self):
        self._window = None
        self._batch_cancel = threading.Event()
        self._batch_running = False
        self._batch_lock = threading.Lock()
        self._scan_lock = threading.Lock()
        self._projects_cache = []

    def bind_window(self, window):
        self._window = window

    def _emit(self, event_name: str, payload: dict):
        win = self._window
        if win is None:
            return
        try:
            data_json = json.dumps(
                {'type': event_name, 'payload': payload},
                ensure_ascii=False,
            )
            win.evaluate_js(
                f'window.__ovBridgeEvent && window.__ovBridgeEvent({data_json});'
            )
        except Exception:
            pass

    # ------------------------------------------------------------------ Bootstrap & Theme
    def get_bootstrap(self):
        saved_mode = theme.load_saved_theme_mode()
        theme.set_current_mode(saved_mode)
        tpl_text, tpl_err = load_mi_template()
        return {
            'theme': saved_mode,
            'defaults': {
                'game_asset_dir': DEFAULT_GAME_ASSET_DIR,
                'game_icon_dir': DEFAULT_GAME_ICON_ROOT_DIR,
                'game_output_dir': DEFAULT_OUTPUT_PATH,
                'git_remote_base': DEFAULT_GIT_REMOTE_BASE,
                'git_branch': DEFAULT_GIT_BRANCH,
                'git_commit_msg': DEFAULT_GIT_COMMIT_MSG,
                'commit_message': DEFAULT_COMMIT_MESSAGE,
            },
            'samples': {
                'ov': OV_SAMPLE_TEXT,
                'mi': MI_SAMPLE_TEXT,
                'dkj': DKJ_SAMPLE_TEXT,
                'google': GOOGLE_SAMPLE_TEXT,
                'packer': r'E:\path\to\AndroidProject',
            },
            'placeholders': {
                'ov': INPUT_PLACEHOLDER,
                'mi': MI_INPUT_PLACEHOLDER,
                'dkj': DKJ_INPUT_PLACEHOLDER,
                'google': GOOGLE_INPUT_PLACEHOLDER,
                'packer': '输入游戏名称（如 Endless Spin）或 Android 工程根目录路径',
            },
            'strategy_template': tpl_text or '',
            'strategy_template_error': tpl_err or '',
            'search_paths': load_search_paths(),
        }

    def set_theme(self, mode: str):
        if mode in ('light', 'dark'):
            theme.set_current_mode(mode)
        return {'theme': theme.current_mode()}

    # ------------------------------------------------------------------ Generic Pipelines
    def run_pipeline(self, job_id: str, tool_id: str, text: str, template_text: str = '', options: dict = None):
        fn = _PIPELINES.get(tool_id)
        if fn is None:
            return {'ok': False, 'error': f'未知工具标识: {tool_id}'}

        opts = options if isinstance(options, dict) else {}

        def _worker():
            def _progress(cur, total, msg):
                self._emit('pipeline_progress', {
                    'job_id': job_id,
                    'current': cur,
                    'total': total,
                    'message': msg,
                })

            try:
                sig = inspect.signature(fn)
                kwargs = {}
                if 'progress_cb' in sig.parameters:
                    kwargs['progress_cb'] = _progress
                if 'landscape' in sig.parameters and 'landscape' in opts:
                    kwargs['landscape'] = bool(opts.get('landscape'))
                if tool_id == 'mi':
                    res = fn(text, template_text, **kwargs)
                else:
                    res = fn(text, **kwargs)

                # 统一序列化 panes 为 [{label, content}]
                panes = [{'label': lbl, 'content': content} for lbl, content in res.get('panes', [])]
                self._emit('pipeline_done', {
                    'job_id': job_id,
                    'tool_id': tool_id,
                    'result': {
                        'panes': panes,
                        'warnings': res.get('warnings', []),
                        'package': res.get('package', ''),
                        'target_dir': res.get('target_dir', ''),
                        'alert': res.get('alert', ''),
                        'notice': res.get('notice', ''),
                        'error_popup': res.get('error_popup', ''),
                    },
                })
            except Exception as exc:
                self._emit('pipeline_error', {
                    'job_id': job_id,
                    'tool_id': tool_id,
                    'error': str(exc) or type(exc).__name__,
                })

        threading.Thread(target=_worker, daemon=True, name='ovtools-worker').start()
        return {'ok': True, 'job_id': job_id}

    # ------------------------------------------------------------------ Strategy Template
    def load_strategy_template(self):
        text, err = load_mi_template()
        return {'text': text or '', 'error': err or ''}

    def save_strategy_template(self, text: str):
        err = save_mi_template(text)
        return {'ok': not err, 'error': err or ''}

    # ------------------------------------------------------------------ Batch Game Projects
    def parse_batch_games(self, text: str):
        return {'items': parse_batch_game_project_input(text)}

    def parse_topon_ad_text(self, text: str):
        return parse_topon_ad_text(text or '')

    def parse_game_batch_text(self, text: str):
        import re

        lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
        if not lines:
            return {'ok': False, 'error': '请输入游戏参数'}
        first = lines[0]
        name_match = re.match(r'^(?:项目名称|游戏名称|应用名称)\s*[:：=]\s*(.+)$', first)
        name = name_match.group(1).strip() if name_match else first
        if re.match(r'^(?:(?:包名|应用包名|链接)\s*[:：=]|topon\s*$)', name, re.I):
            return {'ok': False, 'error': '请在第一行填写项目名称'}
        sections = re.split(r'^\s*topon\s*$', text, maxsplit=1, flags=re.I | re.M)
        if len(sections) < 2:
            return {'ok': False, 'error': '未找到 TopOn 参数段'}
        topon = re.split(r'^\s*(?:pangle|admob|adsurge|appicad)\s*$', sections[1],
                         maxsplit=1, flags=re.I | re.M)[0]
        parsed = parse_topon_ad_text(sections[0] + '\n' + topon)
        fields = [name, parsed.get('game_package', ''), '', parsed.get('topon_app_id', ''),
                  parsed.get('topon_app_key', ''), parsed.get('reward_placement_id', '')]
        labels = ['项目名称', '应用包名', '', 'TopOn AppID', 'AppKey', '外部激励广告位']
        missing = [label for value, label in zip(fields, labels) if label and not value]
        if missing:
            return {'ok': False, 'error': '未识别到：' + '、'.join(missing)}
        if any('|' in value or '\n' in value for value in fields):
            return {'ok': False, 'error': '字段不能包含竖线或换行'}
        return {'ok': True, 'line': ' | '.join(fields)}

    def validate_batch_games(self, items: list, icon_dir: str = ''):
        results = validate_batch_items(
            items or [],
            output_base=DEFAULT_OUTPUT_PATH,
            icon_root_dir=icon_dir or DEFAULT_GAME_ICON_ROOT_DIR,
            check_icon_fs=False,
            require_topon=True,
        )
        return {'results': results}

    def lookup_game_asset(self, game_name: str, game_cn_name: str = '', asset_dir: str = ''):
        archive, directory, _ = _resolve_game_asset_source(
            (asset_dir or '').strip() or DEFAULT_GAME_ASSET_DIR,
            game_cn_name, game_name, DEFAULT_H5_PROJECT_ROOT_DIR)
        return {'path': archive or directory or ''}

    def lookup_game_icon(self, game_name: str, icon_dir: str = ''):
        root = (icon_dir or '').strip() or DEFAULT_GAME_ICON_ROOT_DIR
        name = (game_name or '').strip()
        if not name or not root:
            return {'path': '', 'data_url': ''}
        cache_key = (name.lower(), os.path.normpath(root).lower())
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _ICON_LOOKUP_CACHE.get(cache_key)
        if cached is not None and (now - cached[1]) < _ICON_CACHE_TTL:
            path = cached[0]
        else:
            try:
                path = find_project_icon_file(name, root) or ''
            except Exception:
                path = ''
            with _CACHE_LOCK:
                if len(_ICON_LOOKUP_CACHE) >= 512:
                    _ICON_LOOKUP_CACHE.pop(next(iter(_ICON_LOOKUP_CACHE)), None)
                _ICON_LOOKUP_CACHE[cache_key] = (path, now)
        return {
            'path': path,
            'data_url': _image_to_data_url(path) if path else '',
        }

    def load_icon_preview(self, path: str):
        clean = (path or '').strip().strip('"').strip("'")
        if not clean or not os.path.isfile(clean):
            return {'ok': False, 'path': clean, 'data_url': ''}
        return {'ok': True, 'path': clean, 'data_url': _image_to_data_url(clean)}

    def save_dropped_icon(self, filename: str, data_url: str):
        """将前端拖拽上传的图片 data URL 落盘到临时目录，供生成 6 档 mipmap 图标复用。"""
        raw = (data_url or '').strip()
        if not raw.startswith('data:image/') or ';base64,' not in raw:
            return {'ok': False, 'error': '仅支持拖入图片文件（PNG / JPG / WEBP / BMP）'}
        header, b64_data = raw.split(';base64,', 1)
        mime = header[5:].lower()
        mime_ext_map = {
            'image/png': '.png',
            'image/jpeg': '.jpg',
            'image/webp': '.webp',
            'image/bmp': '.bmp',
        }
        ext = os.path.splitext(os.path.basename(filename or ''))[1].lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            ext = mime_ext_map.get(mime, '')
        if not ext:
            return {'ok': False, 'error': f'不支持的图片格式: {mime}'}
        try:
            content = base64.b64decode(b64_data, validate=True)
        except Exception:
            return {'ok': False, 'error': '图片数据解析失败'}
        if not content or len(content) > MAX_IMAGE_BYTES:
            return {'ok': False, 'error': '图片为空或超过 16MB 限制'}

        digest = hashlib.sha1(content).hexdigest()[:12]
        drop_dir = os.path.join(tempfile.gettempdir(), 'ovtools_dropped_icons')
        os.makedirs(drop_dir, exist_ok=True)
        safe_base = os.path.splitext(os.path.basename(filename or 'icon'))[0]
        safe_base = ''.join(ch for ch in safe_base if ch.isalnum() or ch in ('-', '_'))[:32] or 'icon'
        out_path = os.path.normpath(os.path.join(drop_dir, f'{safe_base}_{digest}{ext}'))
        with open(out_path, 'wb') as f:
            f.write(content)
        return {'ok': True, 'path': out_path, 'data_url': _image_to_data_url(out_path)}

    def start_batch_games(self, items: list, asset_dir: str = '', icon_dir: str = '',
                          git_opts: dict = None):
        with self._batch_lock:
            if self._batch_running:
                return {'ok': False, 'error': '当前已有批量创建任务在运行中'}
            self._batch_running = True
            self._batch_cancel.clear()

        opts = git_opts if isinstance(git_opts, dict) else {}
        init_git = bool(opts.get('init_git', True))
        landscape = bool(opts.get('landscape', False))
        git_remote_base = str(opts.get('git_remote_base', DEFAULT_GIT_REMOTE_BASE)).strip()
        git_branch = str(opts.get('git_branch', DEFAULT_GIT_BRANCH)).strip() or DEFAULT_GIT_BRANCH
        git_commit_msg = str(opts.get('git_commit_msg', DEFAULT_GIT_COMMIT_MSG)).strip() or DEFAULT_GIT_COMMIT_MSG

        def _worker():
            try:
                def _item_cb(idx, event, payload):
                    clean_payload = {}
                    if event in ('done', 'warn'):
                        res = payload.get('result') or {}
                        gr = res.get('gradle_result') or {}
                        gitr = res.get('git_result') or {}
                        clean_payload = {
                            'warnings': payload.get('warnings', []),
                            'target_path': res.get('target_path', ''),
                            'project_name': res.get('project_name', ''),
                            'class_prefix': res.get('class_prefix', ''),
                            'duration': res.get('duration', 0.0),
                            'logs': res.get('logs', []),
                            'gradle_output': gr.get('output', ''),
                            'git_result': gitr,
                            'jks_file': res.get('jks_file', ''),
                            'jks_backup': res.get('jks_backup', ''),
                            'icon_replaced': bool(res.get('icon_replaced')),
                        }
                    else:
                        clean_payload = dict(payload or {})
                    self._emit('batch_item_event', {
                        'idx': idx,
                        'event': event,
                        'payload': clean_payload,
                    })

                batch_res = create_game_projects_batch(
                    items,
                    output_base=DEFAULT_OUTPUT_PATH,
                    game_asset_dir=(asset_dir or '').strip() or DEFAULT_GAME_ASSET_DIR,
                    game_icon_dir=(icon_dir or '').strip() or DEFAULT_GAME_ICON_ROOT_DIR,
                    run_gradle=True,
                    item_cb=_item_cb,
                    cancel_check=self._batch_cancel.is_set,
                    require_topon=True,
                    init_git=init_git,
                    google_services_source=str(opts.get('google_services_source', '')).strip().strip('"'),
                    google_services_output=str(opts.get('google_services_output', '')).strip().strip('"'),
                    google_services_extra=str(opts.get('google_services_extra', '')).strip().strip('"'),
                    git_remote_base=git_remote_base,
                    git_branch=git_branch,
                    git_commit_msg=git_commit_msg,
                    landscape=landscape,
                )

                # 瘦身序列化
                records_out = []
                for rec in batch_res.get('records', []):
                    r = rec.get('result') or {}
                    gitr = r.get('git_result') or {}
                    records_out.append({
                        'index': rec.get('index', 0),
                        'status': rec.get('status', ''),
                        'game_name': rec.get('game_name', ''),
                        'game_package': rec.get('game_package', ''),
                        'error': rec.get('error', ''),
                        'warnings': rec.get('warnings', []),
                        'target_path': r.get('target_path', ''),
                        'class_prefix': r.get('class_prefix', ''),
                        'git_remote_url': gitr.get('remote_url', ''),
                        'git_commit_hash': gitr.get('commit_hash', ''),
                        'duration': r.get('duration', 0.0),
                    })
                self._emit('batch_done', {
                    'total': batch_res.get('total', 0),
                    'ok_count': batch_res.get('ok_count', 0),
                    'warn_count': batch_res.get('warn_count', 0),
                    'fail_count': batch_res.get('fail_count', 0),
                    'skip_count': batch_res.get('skip_count', 0),
                    'duration': batch_res.get('duration', 0.0),
                    'output_base': batch_res.get('output_base', DEFAULT_OUTPUT_PATH),
                    'summary_text': '\n'.join(format_batch_summary(batch_res)),
                    'records': records_out,
                })
            except Exception as exc:
                self._emit('batch_error', {'error': str(exc)})
            finally:
                with self._batch_lock:
                    self._batch_running = False

        threading.Thread(target=_worker, daemon=True, name='ovtools-worker').start()
        return {'ok': True}

    def stop_batch_games(self):
        self._batch_cancel.set()
        return {'ok': True}

    # ------------------------------------------------------------------ Replace Existing Project Icons
    def inspect_project_icon(self, project_dir: str, game_name: str = '', icon_dir: str = ''):
        """读取目标工程现有旧图标 + 自动尝试匹配美术新图标（用于防呆对比预览）。"""
        clean_proj = (project_dir or '').strip().strip('"').strip("'")
        old_path, icon_name = find_existing_project_icon(clean_proj)
        root = (icon_dir or '').strip() or DEFAULT_GAME_ICON_ROOT_DIR
        lookup_name = (game_name or '').strip() or (os.path.basename(clean_proj) if clean_proj else '')
        new_path = ''
        if lookup_name and root:
            try:
                new_path = find_project_icon_file(lookup_name, root) or ''
            except Exception:
                new_path = ''
        return {
            'project_dir': clean_proj,
            'icon_name': icon_name,
            'old_icon_path': old_path,
            'old_icon_data_url': _image_to_data_url(old_path) if old_path else '',
            'matched_icon_path': new_path,
            'matched_icon_data_url': _image_to_data_url(new_path) if new_path else '',
        }

    def scan_icon_replace_candidates(self, icon_dir: str = '', only_matched: bool = True):
        """扫描已有工程并尝试与图标素材目录匹配，供批量补图标列表使用。"""
        from concurrent.futures import ThreadPoolExecutor

        root = (icon_dir or '').strip() or DEFAULT_GAME_ICON_ROOT_DIR
        with self._scan_lock:
            if not self._projects_cache:
                self._projects_cache = ps_scan_projects()
            projects = list(self._projects_cache)

        def _check_one(p):
            app_name = p.get('app_name') or p.get('folder_name') or ''
            folder_name = p.get('folder_name') or ''
            matched = ''
            if root and os.path.isdir(root):
                try:
                    matched = find_project_icon_file(app_name, root) or ''
                    if not matched and folder_name and folder_name != app_name:
                        matched = find_project_icon_file(folder_name, root) or ''
                except Exception:
                    matched = ''
            if only_matched and not matched:
                return None
            old_path, icon_name = find_existing_project_icon(p['path'])
            return {
                'project_dir': p['path'],
                'app_name': app_name,
                'folder_name': folder_name,
                'package_name': p.get('package_name', ''),
                'icon_name': icon_name,
                'old_icon_path': old_path,
                'old_icon_data_url': _image_to_data_url(old_path) if old_path else '',
                'new_icon_path': matched,
                'new_icon_data_url': _image_to_data_url(matched) if matched else '',
            }

        results = []
        if projects:
            with ThreadPoolExecutor(max_workers=min(8, len(projects))) as pool:
                results = [r for r in pool.map(_check_one, projects) if r]
        return {'items': results, 'total_projects': len(projects)}

    def replace_project_icon(self, project_dir: str, icon_path: str, icon_name: str = ''):
        try:
            res = replace_project_icon(project_dir, icon_path, icon_name=icon_name or None)
            old_path, resolved_name = find_existing_project_icon(res['project_dir'], res['icon_name'])
            return {
                'ok': True,
                **res,
                'icon_name': resolved_name,
                'updated_icon_data_url': _image_to_data_url(old_path) if old_path else '',
            }
        except Exception as exc:
            return {'ok': False, 'error': str(exc)}

    def replace_project_icons_batch(self, tasks: list):
        res = replace_project_icons_batch(tasks or [])
        return {'ok': res['fail_count'] == 0, **res}

    def resolve_privacy_project(self, text: str):
        from ..project_search import calculate_project_match_score

        clean = (text or '').strip().strip('"').strip("'")
        if not clean:
            return {'path': '', 'candidates': [], 'message': ''}
        if os.path.isdir(clean):
            return {'path': os.path.normpath(clean), 'candidates': [], 'message': '已选择工程目录'}
        if os.path.isabs(clean) or '/' in clean or '\\' in clean:
            return {'path': '', 'candidates': [], 'message': '工程目录不存在'}
        with self._scan_lock:
            if not self._projects_cache:
                self._projects_cache = ps_scan_projects()
            cached = list(self._projects_cache)
        matches = ps_search_projects(clean, projects_cache=cached)
        if not matches:
            return {'path': '', 'candidates': [], 'message': f'未找到匹配「{clean}」的工程'}
        best_score = calculate_project_match_score(clean, matches[0])
        best = [p for p in matches if calculate_project_match_score(clean, p) == best_score]
        if len(best) > 1:
            candidates = [{'name': p.get('app_name') or p.get('folder_name') or '',
                           'path': p['path'], 'package': p.get('package_name', '')}
                          for p in best]
            return {'path': '', 'candidates': candidates, 'message': '找到多个同分工程，请选择'}
        path = os.path.normpath(best[0]['path'])
        return {'path': path, 'candidates': [], 'message': f'已匹配：{path}'}

    # ------------------------------------------------------------------ Packer Project Check
    def check_packer_project(self, project_dir: str):
        from ..project_search import calculate_project_match_score

        clean = (project_dir or '').strip().strip('"').strip("'")
        if not clean:
            return {
                'level': 'idle',
                'message': '',
                'package': '',
                'exists': False,
                'resolved_path': '',
                'candidates': [],
            }

        matched_name = ''
        if os.path.isdir(clean):
            resolved = os.path.normpath(clean)
        elif os.path.isabs(clean) or ('\\' in clean) or ('/' in clean):
            return {
                'level': 'error',
                'message': f'目录不存在：{clean}',
                'package': '',
                'exists': False,
                'resolved_path': '',
                'candidates': [],
            }
        else:
            with self._scan_lock:
                if not self._projects_cache:
                    self._projects_cache = ps_scan_projects()
                cached = list(self._projects_cache)
            matches = ps_search_projects(clean, projects_cache=cached)
            if not matches:
                return {
                    'level': 'error',
                    'message': f'未找到匹配「{clean}」的工程',
                    'package': '',
                    'exists': False,
                    'resolved_path': '',
                    'candidates': [],
                }
            if len(matches) > 1:
                top_score = calculate_project_match_score(clean, matches[0])
                second_score = calculate_project_match_score(clean, matches[1])
                if top_score == second_score:
                    tied = [
                        {
                            'app_name': p.get('app_name', '') or p.get('folder_name', ''),
                            'folder_name': p.get('folder_name', ''),
                            'package_name': p.get('package_name', ''),
                            'path': p.get('path', ''),
                        }
                        for p in matches
                        if calculate_project_match_score(clean, p) == top_score
                    ]
                    return {
                        'level': 'warn',
                        'message': f'匹配到 {len(tied)} 个同分工程，请点击选择要使用的工程：',
                        'package': '',
                        'exists': False,
                        'resolved_path': '',
                        'candidates': tied,
                    }
            best = matches[0]
            resolved = os.path.normpath(best['path'])
            matched_name = best.get('app_name') or best.get('folder_name') or ''

        prefix = f'已匹配 {matched_name} → {resolved}' if matched_name else f'工程就绪'
        is_landscape = detect_manifest_landscape(resolved)
        try:
            pkg = detect_packer_package(resolved)
        except Exception as exc:
            return {
                'level': 'error',
                'message': f'{prefix} · {exc}' if matched_name else str(exc),
                'package': '',
                'exists': True,
                'resolved_path': resolved,
                'landscape': is_landscape,
                'candidates': [],
            }
        problems = check_packer_ready(resolved)
        errors = [msg for lvl, msg in problems if lvl == 'error']
        warns = [msg for lvl, msg in problems if lvl == 'warn']
        if errors:
            suffix = f'（另有 {len(errors) - 1} 项问题）' if len(errors) > 1 else ''
            return {
                'level': 'error',
                'message': f'{prefix} · 包名 {pkg} · {errors[0]}{suffix}',
                'package': pkg,
                'exists': True,
                'resolved_path': resolved,
                'landscape': is_landscape,
                'candidates': [],
            }
        if warns:
            return {
                'level': 'warn',
                'message': f'{prefix} · 包名 {pkg} · {warns[0]}',
                'package': pkg,
                'exists': True,
                'resolved_path': resolved,
                'landscape': is_landscape,
                'candidates': [],
            }
        orient_tag = ' · 横屏' if is_landscape else ''
        return {
            'level': 'ok',
            'message': f'{prefix} · 包名 {pkg}{orient_tag}',
            'package': pkg,
            'exists': True,
            'resolved_path': resolved,
            'landscape': is_landscape,
            'candidates': [],
        }

    def apply_packer_landscape(self, project_dir: str):
        return run_apply_manifest_landscape(project_dir)

    def commit_packer_git(self, project_dir: str, commit_message: str = DEFAULT_PACKER_COMMIT_MSG, push: bool = True):
        return run_commit_packer_git(project_dir, commit_message=commit_message, push=bool(push))

    # ------------------------------------------------------------------ Version Bump
    def check_version_project(self, target: str):
        try:
            level, msg = check_project_match(target or '')
            return {'level': level, 'message': msg}
        except Exception as exc:
            return {'level': 'error', 'message': f'检测失败: {exc}'}

    # ------------------------------------------------------------------ Project Search
    def get_search_paths(self):
        return {'paths': load_search_paths()}

    def set_search_paths(self, paths: list):
        ok = save_search_paths(paths or [])
        if ok:
            with self._scan_lock:
                self._projects_cache = ps_scan_projects()
        return {'ok': ok, 'paths': load_search_paths(), 'projects': self._projects_cache}

    def scan_projects(self):
        with self._scan_lock:
            self._projects_cache = ps_scan_projects()
            cached = list(self._projects_cache)
        return {'projects': cached, 'search_paths': load_search_paths()}

    def search_projects(self, keyword: str = ''):
        with self._scan_lock:
            if not self._projects_cache:
                self._projects_cache = ps_scan_projects()
            cached = list(self._projects_cache)
        matched = ps_search_projects(keyword or '', projects_cache=cached)
        return {'projects': matched, 'total': len(cached)}

    def open_in_studio(self, project_path: str):
        exe = find_android_studio_exe()
        if not exe:
            return {'ok': False, 'message': '未检测到 Android Studio，请在 paths_config.py 中配置 ANDROID_STUDIO_EXE'}
        ok, msg = open_in_android_studio(project_path, exe)
        return {'ok': ok, 'message': msg}

    # ------------------------------------------------------------------ Env Check
    def check_env(self, check_network: bool = False):
        items = build_env.check_build_env(check_network=bool(check_network))
        return {
            'items': items,
            'summary': build_env.summarize(items),
            'config_file': ENV_CONFIG_FILE,
        }

    def open_paths_config(self):
        ok = _open_os_path(ENV_CONFIG_FILE)
        return {'ok': ok, 'path': ENV_CONFIG_FILE}

    # ------------------------------------------------------------------ Quick Copy (PRO / MI)
    def _quick_copy_path(self, which: str) -> str:
        target = QUICK_COPY_MI_FILE if which == 'mi' else QUICK_COPY_FILE
        if not os.path.exists(target):
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, 'w', encoding='utf-8') as f:
                    f.write('')
            except Exception:
                pass
        return target

    def quick_copy_read(self, which: str = 'pro'):
        fp = self._quick_copy_path(which)
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                content = f.read()
        except UnicodeDecodeError:
            try:
                with open(fp, 'r', encoding='gbk') as f:
                    content = f.read()
            except Exception as exc:
                return {'ok': False, 'path': fp, 'content': '', 'error': str(exc)}
        except Exception as exc:
            return {'ok': False, 'path': fp, 'content': '', 'error': str(exc)}
        return {'ok': True, 'path': fp, 'content': content}

    def quick_copy_open(self, which: str = 'pro', open_dir: bool = False):
        fp = self._quick_copy_path(which)
        target = os.path.dirname(fp) if open_dir else fp
        return {'ok': _open_os_path(target), 'path': target}

    # ------------------------------------------------------------------ OS Dialogs & Shell
    def read_clipboard_text(self):
        """由用户点击触发，读取 Windows 剪贴板中的 Unicode 文本。"""
        if os.name != 'nt':
            return {'ok': False, 'error': '当前系统暂不支持直接读取剪贴板'}
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL('user32', use_last_error=True)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL
        for _ in range(5):
            if user32.OpenClipboard(None):
                break
            time.sleep(0.05)
        else:
            return {'ok': False, 'error': '剪贴板正被其他程序占用，请重试'}
        try:
            if not user32.IsClipboardFormatAvailable(13):
                return {'ok': True, 'text': ''}
            handle = user32.GetClipboardData(13)
            if not handle:
                return {'ok': False, 'error': '无法获取剪贴板文本'}
            pointer = kernel32.GlobalLock(handle)
            if not pointer:
                return {'ok': False, 'error': '无法读取剪贴板文本'}
            try:
                return {'ok': True, 'text': ctypes.wstring_at(pointer)}
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def open_path(self, path: str):
        ok = _open_os_path(path)
        return {'ok': ok, 'path': path}

    def pick_directory(self, initial_dir: str = ''):
        if self._window is None:
            return {'path': ''}
        import webview
        start = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else ''
        res = self._window.create_file_dialog(webview.FileDialog.FOLDER, directory=start)
        if res and len(res) > 0:
            return {'path': os.path.normpath(res[0])}
        return {'path': ''}

    def pick_file(self, initial_dir: str = '', file_type: str = 'image'):
        if self._window is None:
            return {'path': '', 'data_url': ''}
        import webview
        start = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else ''
        types = ('图片文件 (*.png;*.jpg;*.jpeg;*.webp)', '所有文件 (*.*)') if file_type == 'image' else ('所有文件 (*.*)',)
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, directory=start, file_types=types)
        if res and len(res) > 0:
            p = os.path.normpath(res[0])
            return {'path': p, 'data_url': _image_to_data_url(p) if file_type == 'image' else ''}
        return {'path': '', 'data_url': ''}

    def save_text_file(self, default_name: str, content: str):
        if self._window is None:
            return {'ok': False, 'error': '窗口未就绪'}
        import webview
        res = self._window.create_file_dialog(
            webview.FileDialog.SAVE,
            save_filename=default_name or 'output.json',
            file_types=('JSON 文件 (*.json)', '文本文件 (*.txt)', '所有文件 (*.*)'),
        )
        if not res:
            return {'ok': False, 'cancelled': True}
        path = res if isinstance(res, str) else res[0]
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content or '')
            return {'ok': True, 'path': path}
        except Exception as exc:
            return {'ok': False, 'error': str(exc)}
