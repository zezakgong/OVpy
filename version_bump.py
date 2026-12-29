"""Android 工程版本号升级并提交 Git 工具模块。

升级 app/build.gradle.kts（或 app/build.gradle）中的 versionCode 与 versionName，
保留原有换行符与编码，仅暂存并提交该 Gradle 文件，可选推送到远程仓库。
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
import time

from .project_search import (
    calculate_project_match_score,
    load_search_paths,
    scan_projects,
    search_projects,
)

_PROJECTS_CACHE: dict[str, object] = {'ts': 0.0, 'paths': None, 'items': []}
_CACHE_TTL_SECONDS = 5.0


def _get_cached_projects(search_paths: list) -> list:
    now = time.monotonic()
    norm_paths = tuple(search_paths)
    if (
        _PROJECTS_CACHE['paths'] == norm_paths
        and (now - float(_PROJECTS_CACHE['ts'])) < _CACHE_TTL_SECONDS
    ):
        return _PROJECTS_CACHE['items']  # type: ignore[return-value]
    items = scan_projects(search_paths=search_paths)
    _PROJECTS_CACHE['ts'] = now
    _PROJECTS_CACHE['paths'] = norm_paths
    _PROJECTS_CACHE['items'] = items
    return items


def check_project_match(target: str) -> tuple[str, str]:
    """实时检测输入的游戏名称/路径是否对应到 Android 工程。

    返回: (level, message)，level ∈ {'idle', 'ok', 'warn', 'error'}
    """
    cleaned = _clean_path(target)
    if not cleaned:
        return 'idle', ''

    candidate = Path(cleaned)
    if candidate.is_dir():
        return 'ok', f'✓ 已定位工程目录：{candidate}'

    if os.path.isabs(cleaned) or ('\\' in cleaned) or ('/' in cleaned):
        return 'error', f'✗ 目录不存在：{candidate}'

    search_paths = load_search_paths()
    projects = _get_cached_projects(search_paths)
    matches = search_projects(cleaned, search_paths=search_paths, projects_cache=projects)
    if not matches:
        return 'error', f'✗ 未找到匹配「{cleaned}」的工程'

    if len(matches) > 1:
        top_score = calculate_project_match_score(cleaned, matches[0])
        second_score = calculate_project_match_score(cleaned, matches[1])
        if top_score == second_score:
            tied_count = sum(
                1 for p in matches if calculate_project_match_score(cleaned, p) == top_score
            )
            return 'warn', f'⚠ 匹配到 {tied_count} 个同分工程，请输入更精确的名称或完整路径'

    best = matches[0]
    return 'ok', f"✓ 已找到：{best['app_name']}  →  {best['path']}"

DEFAULT_COMMIT_MESSAGE = '版本号升级'

_HELP_TEXT = """\
「版本号升级」用法

1. 在「游戏名称 / 工程目录」中输入游戏名称（如 Bubble Kingdom / BubbleKingdom）或工程根目录路径。
   输入游戏名称时，会自动在「项目搜索」配置的目录中匹配并映射到对应工程。
2. 「提交信息」默认为「版本号升级」，可按需修改。
3. 「推送到远程」默认为 是（在 commit 后自动执行 git push）；选择 否 仅本地提交。
4. 点击「升级并提交 Git」（或按 Ctrl+Enter）执行。

说明：
- 自动定位 app\\build.gradle.kts 或 app\\build.gradle（支持 Kotlin DSL 与 Groovy DSL，跳过注释行）。
- versionCode 加 1（如 122 → 123）；versionName 末位数字加 1（如 "1.1.22" → "1.1.23"）。
- 仅暂存并提交该 Gradle 文件，不会误提交仓库中其他未完成的改动。
"""


def bump_version_name(version_name: str) -> str:
    match = re.match(r'^(.*?)(\d+)([^\d]*)$', version_name)
    if not match:
        raise ValueError(f'无法解析 versionName 的数字版本号: {version_name}')
    prefix, num_str, suffix = match.groups()
    return f'{prefix}{int(num_str) + 1}{suffix}'


def find_app_build_gradle(app_dir: Path) -> Path:
    for name in ('build.gradle.kts', 'build.gradle'):
        candidate = app_dir / name
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f'在 {app_dir} 下未找到 build.gradle.kts 或 build.gradle')


def bump_gradle_version(gradle_path: Path) -> tuple[int, int, str, str]:
    with gradle_path.open('r', encoding='utf-8', newline='') as f:
        content = f.read()

    code_pattern = re.compile(r'^([ \t]*versionCode\s*(?:=\s*|\s+))(\d+)\b', re.MULTILINE)
    code_match = code_pattern.search(content)
    if not code_match:
        raise ValueError(f'{gradle_path} 中未找到 versionCode')
    old_code = int(code_match.group(2))
    new_code = old_code + 1
    content = code_pattern.sub(lambda m: f'{m.group(1)}{new_code}', content, count=1)

    name_pattern = re.compile(
        r'^([ \t]*versionName\s*(?:=\s*|\s+)(["\']))([^"\']+)\2',
        re.MULTILINE,
    )
    name_match = name_pattern.search(content)
    if not name_match:
        raise ValueError(f'{gradle_path} 中未找到 versionName')
    old_name = name_match.group(3)
    new_name = bump_version_name(old_name)
    content = name_pattern.sub(
        lambda m: f'{m.group(1)}{new_name}{m.group(2)}',
        content,
        count=1,
    )

    with gradle_path.open('w', encoding='utf-8', newline='') as f:
        f.write(content)

    return old_code, new_code, old_name, new_name


def run_git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    creationflags = 0
    if os.name == 'nt':
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)

    result = subprocess.run(
        ['git', *args],
        cwd=repo_dir,
        text=True,
        encoding='utf-8',
        errors='replace',
        capture_output=True,
        creationflags=creationflags,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"git {' '.join(args)} 执行失败: {detail}")
    return result


def get_git_root(path: Path) -> Path:
    result = run_git(path, 'rev-parse', '--show-toplevel')
    return Path(result.stdout.strip())


def has_remote(repo_root: Path) -> bool:
    result = run_git(repo_root, 'remote')
    return bool(result.stdout.strip())


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in ('1', 'true', 'yes', 'y', '是', '推送')


def _clean_path(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


def parse_version_bump_input(text: str) -> dict[str, object]:
    """解析 GUI 表单文本或纯目录路径输入。"""
    raw = (text or '').strip()
    if not raw:
        return {
            'project_dir': '',
            'commit_message': DEFAULT_COMMIT_MESSAGE,
            'push': False,
        }

    # 如果包含多行或键值分隔符（且不是 Windows 盘符如 H:\...），按字段解析
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    parsed = {
        'project_dir': '',
        'commit_message': DEFAULT_COMMIT_MESSAGE,
        'push': True,
    }
    matched_field = False
    for line in lines:
        for sep in ('：', ':'):
            if sep in line:
                key, val = line.split(sep, 1)
                key_norm = key.strip()
                if key_norm in ('游戏名称 / 工程目录', '游戏名称', '项目名称', '工程目录', '项目目录', '目录', '路径'):
                    parsed['project_dir'] = _clean_path(val)
                    matched_field = True
                    break
                elif key_norm in ('提交信息', 'commit信息', 'commit'):
                    msg = val.strip()
                    if msg:
                        parsed['commit_message'] = msg
                    matched_field = True
                    break
                elif key_norm in ('推送到远程', '自动推送', '推送', 'push'):
                    if val.strip():
                        parsed['push'] = _parse_bool(val)
                    matched_field = True
                    break

    if not matched_field:
        parsed['project_dir'] = _clean_path(lines[0])

    return parsed


def resolve_project_dir(target: str) -> tuple[Path, dict | None]:
    """将游戏名称/关键字或工程路径解析为具体的 Android 工程根目录。

    返回: (project_dir, matched_project_info_or_None)
    """
    cleaned = _clean_path(target)
    if not cleaned:
        raise ValueError('游戏名称或工程目录不能为空')

    candidate = Path(cleaned)
    if candidate.is_dir():
        return candidate, None

    # 形如盘符路径但目录不存在时，直接报错而不是当成游戏名模糊匹配
    if os.path.isabs(cleaned) or ('\\' in cleaned) or ('/' in cleaned):
        raise FileNotFoundError(f'工程目录不存在: {candidate}')

    search_paths = load_search_paths()
    matches = search_projects(cleaned, search_paths=search_paths)
    if not matches:
        searched = '、'.join(search_paths) or '(无)'
        raise FileNotFoundError(
            f'未找到匹配「{cleaned}」的 Android 工程（已搜索目录: {searched}）。'
            '请确认游戏名称，或在「项目搜索」页添加工程所在目录，也可以直接输入完整路径。'
        )

    if len(matches) > 1:
        top_score = calculate_project_match_score(cleaned, matches[0])
        second_score = calculate_project_match_score(cleaned, matches[1])
        if top_score == second_score:
            tied = [p for p in matches if calculate_project_match_score(cleaned, p) == top_score]
            lines = [f"匹配到多个与「{cleaned}」同等相关的工程，请输入更精确的名称或完整路径："]
            for p in tied[:8]:
                lines.append(f"  - {p['app_name']} | {p['package_name']} | {p['path']}")
            raise ValueError('\n'.join(lines))

    best = matches[0]
    return Path(best['path']), best


def bump_and_commit(
    project_dir_input: str,
    commit_message: str = DEFAULT_COMMIT_MESSAGE,
    push: bool = True,
    log=None,
) -> dict[str, object]:
    """升级工程版本号并仅提交对应的 Gradle 文件，可选推送远程。"""
    log = log or (lambda _msg: None)
    project_dir, matched_info = resolve_project_dir(project_dir_input)
    if matched_info:
        log(f"已匹配工程：{matched_info['app_name']} -> {project_dir}")

    app_dir = project_dir / 'app' if (project_dir / 'app').is_dir() else project_dir
    gradle_path = find_app_build_gradle(app_dir)
    repo_root = get_git_root(project_dir)

    log(f'检测到 Gradle 文件：{gradle_path}')
    old_code, new_code, old_name, new_name = bump_gradle_version(gradle_path)
    log(f'版本号已更新：versionCode {old_code} -> {new_code}，versionName {old_name} -> {new_name}')

    rel_path = gradle_path.resolve().relative_to(repo_root.resolve()).as_posix()
    run_git(repo_root, 'add', '--', rel_path)
    run_git(repo_root, 'commit', '-m', commit_message, '--', rel_path)
    commit_hash = run_git(repo_root, 'rev-parse', '--short', 'HEAD').stdout.strip()
    log(f'Git 提交完成：{commit_hash} ({commit_message})')

    pushed = False
    warnings: list[str] = []
    if push:
        if has_remote(repo_root):
            log('正在执行 git push 推送到远程仓库…')
            run_git(repo_root, 'push')
            pushed = True
            log('Git 推送完成')
        else:
            warnings.append('未检测到 Git 远程仓库 (remote)，已跳过推送，仅完成本地提交。')

    return {
        'input': _clean_path(project_dir_input),
        'matched_app_name': matched_info['app_name'] if matched_info else '',
        'project_dir': str(project_dir),
        'repo_root': str(repo_root),
        'gradle_path': str(gradle_path),
        'rel_path': rel_path,
        'old_code': old_code,
        'new_code': new_code,
        'old_name': old_name,
        'new_name': new_name,
        'commit_hash': commit_hash,
        'commit_message': commit_message,
        'pushed': pushed,
        'warnings': warnings,
    }


def _format_result(res: dict[str, object]) -> str:
    push_text = '已推送到远程仓库' if res['pushed'] else '未推送（仅本地提交）'
    lines = ['版本号升级并提交完成！', '']
    if res.get('matched_app_name'):
        lines.append(f"匹配游戏     : {res['matched_app_name']}")
    lines.extend([
        f"工程目录     : {res['project_dir']}",
        f"Git 仓库根   : {res['repo_root']}",
        f"Gradle 文件  : {res['gradle_path']}",
        f"versionCode  : {res['old_code']} -> {res['new_code']}",
        f"versionName  : {res['old_name']} -> {res['new_name']}",
        f"提交记录     : {res['commit_hash']} ({res['commit_message']})",
        f"推送状态     : {push_text}",
    ])
    return '\n'.join(lines)


def version_bump_pipeline(text, _template_text='', progress_cb=None):
    """GUI / CLI pipeline：解析输入，升级 Android 版本号并提交 Git。"""
    parsed = parse_version_bump_input(text)
    project_dir = str(parsed['project_dir'])
    commit_message = str(parsed['commit_message'])
    push = bool(parsed['push'])

    if not project_dir:
        msg = '请填写游戏名称或 Android 工程根目录。'
        return {
            'panes': [('说明', _HELP_TEXT), ('警告', msg)],
            'warnings': [msg],
            'package': '',
            'target_dir': '',
            'alert': '',
            'notice': '缺少游戏名称或目录',
        }

    def _log(msg: str) -> None:
        if not progress_cb:
            return
        if '已匹配工程' in msg:
            progress_cb(10, 100, msg)
        elif '检测到' in msg:
            progress_cb(25, 100, msg)
        elif '版本号已更新' in msg:
            progress_cb(50, 100, msg)
        elif '提交完成' in msg:
            progress_cb(80, 100, msg)
        elif '推送' in msg:
            progress_cb(95, 100, msg)

    try:
        res = bump_and_commit(
            project_dir,
            commit_message=commit_message,
            push=push,
            log=_log,
        )
    except Exception as exc:
        return {
            'panes': [('说明', _HELP_TEXT), ('错误', str(exc))],
            'warnings': [str(exc)],
            'package': '',
            'target_dir': project_dir if os.path.isdir(project_dir) else '',
            'alert': f'执行失败：{exc}',
            'notice': '执行失败',
        }

    if progress_cb:
        progress_cb(100, 100, '完成')

    warnings = list(res['warnings'])
    panes = [
        ('结果', _format_result(res)),
        ('警告', '\n\n'.join(f'{i}. {w}' for i, w in enumerate(warnings, 1)) if warnings else '无'),
    ]
    return {
        'panes': panes,
        'warnings': warnings,
        'package': '',
        'target_dir': str(res['project_dir']),
        'alert': '',
        'notice': f"已升级至 vc{res['new_code']} / v{res['new_name']} 并提交 ({res['commit_hash']})",
    }
