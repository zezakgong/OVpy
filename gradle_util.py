"""Gradle 任务执行公共工具模块。

跑 Gradle 之前先确认环境（见 build_env.py）：JDK、SDK、Gradle 发行包。
这些路径由 paths_config.py 第 2 组解析，解析结果会作为环境变量传给子进程，
所以使用者不用改 Windows 系统变量。
"""

import os
import shutil
import subprocess

from . import build_env
from .paths_config import GRADLEW, GRADLEW_BAT


def _find_gradle_command(project_dir, task_name):
    """决定用哪个命令跑 Gradle。

    优先用工程自带的 gradlew.bat / gradlew（版本跟工程一致），
    都没有才退回系统里装的 gradle。

    返回: (cmd list, 说明文本)
    找不到时抛 FileNotFoundError，消息里写清楚怎么解决。
    """
    gradle_bat = os.path.join(project_dir, GRADLEW_BAT)
    gradle_sh = os.path.join(project_dir, GRADLEW)

    if os.name == 'nt' and os.path.isfile(gradle_bat):
        return [gradle_bat, task_name], '工程自带的 gradlew.bat'

    if os.path.isfile(gradle_sh):
        if os.name != 'nt':
            try:
                st = os.stat(gradle_sh)
                os.chmod(gradle_sh, st.st_mode | 0o111)
            except OSError:
                pass
            return [gradle_sh, task_name], '工程自带的 gradlew'
        return ['sh', gradle_sh, task_name], '工程自带的 gradlew（通过 sh 启动）'

    gradle_bin = shutil.which('gradle')
    if gradle_bin:
        return [gradle_bin, task_name], '系统里安装的 gradle'

    raise FileNotFoundError(
        '工程目录 %s 里没有 %s 也没有 %s，系统里也没装 gradle。\n'
        '解决办法二选一：\n'
        '  1) 用 Android Studio 打开这个工程，让它生成 Gradle 包装器\n'
        '     （或者从模板工程把 gradlew、gradlew.bat、gradle\\wrapper\\ 整个目录拷过来）\n'
        '  2) 自己装一个 Gradle 并加进 PATH'
        % (project_dir, GRADLEW_BAT, GRADLEW)
    )


def check_gradle_ready(project_dir):
    """跑 Gradle 之前的环境体检。返回 (是否可跑, 说明)。

    检查：JDK 在不在、够不够新；工程有没有 Gradle 包装器；
    包装器完整吗（gradle-wrapper.jar 缺了照样跑不起来）。

    注意：工程里完全没有包装器、只能退回系统 gradle 的情况不在这里判死 ——
    那种情况交给 _find_gradle_command 抛 FileNotFoundError，消息里写清楚怎么补。
    """
    major, raw, err = build_env.java_version()
    if major is None:
        return False, err
    if major < build_env.REQUIRED_JDK_MAJOR:
        return False, ('JDK 版本 %s 太低，AGP 8.7 要求 %d+。'
                       '请在 paths_config.py 里把 JAVA_HOME_DIR 指向 JDK %d。'
                       % (raw, build_env.REQUIRED_JDK_MAJOR, build_env.REQUIRED_JDK_MAJOR))

    version, _url, complete = build_env.gradle_wrapper_info(project_dir)
    has_bat = os.path.isfile(os.path.join(project_dir, GRADLEW_BAT))
    has_sh = os.path.isfile(os.path.join(project_dir, GRADLEW))

    if not (has_bat or has_sh):
        if shutil.which('gradle'):
            return True, '工程没有 Gradle 包装器，改用系统 gradle'
        # 让 _find_gradle_command 去抛 FileNotFoundError（消息更完整）
        return True, ('工程里没有 %s / %s，系统里也没装 gradle' % (GRADLEW_BAT, GRADLEW))

    if not complete:
        return False, ('Gradle 包装器不完整 —— 缺少 gradle\\wrapper\\gradle-wrapper.jar。'
                       '从模板工程把 gradle\\wrapper\\ 整个目录拷过来。')

    if version and not build_env.gradle_dist_cached(version):
        return True, ('Gradle %s 发行包还没缓存，第一次执行会自动下载（约 130MB，'
                      '需要能连 services.gradle.org）' % version)

    return True, '环境就绪（Gradle %s）' % (version or '未知版本')


def run_gradle_task(project_dir, task_name=':app:renameClass', log=None):
    """在工程根目录下执行指定的 Gradle 任务（如 :app:renameClass）。

    优先在工程目录下查找 gradlew.bat / gradlew，若未提供则兜底检测系统 gradle。
    返回: {'success': bool, 'returncode': int, 'output': str, 'command': str}
    """
    log = log or (lambda _t: None)
    project_dir = os.path.normpath(project_dir)

    # 环境体检 —— 先说清楚哪里不对，再决定要不要跑
    ready, detail = check_gradle_ready(project_dir)
    log('环境检查：%s' % detail)
    if not ready:
        raise RuntimeError('环境不满足，无法执行 Gradle 任务：%s' % detail)

    cmd, how = _find_gradle_command(project_dir, task_name)
    log('使用 %s 执行 Gradle 任务: %s...' % (how, task_name))

    env = build_env.gradle_env()
    creationflags = 0
    if os.name == 'nt':
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)

    try:
        proc = subprocess.run(
            cmd,
            cwd=project_dir,
            env=env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            creationflags=creationflags
        )
        combined = (proc.stdout or '')
        if proc.stderr:
            combined = (combined + '\n' + proc.stderr).strip()

        if proc.returncode == 0:
            log('Gradle 任务 %s 执行成功！' % task_name)
            return {
                'success': True,
                'returncode': proc.returncode,
                'output': combined.strip(),
                'command': ' '.join(cmd),
            }
        else:
            log('Gradle 任务 %s 执行失败 (退出码: %d)' % (task_name, proc.returncode))
            return {
                'success': False,
                'returncode': proc.returncode,
                'output': combined.strip(),
                'command': ' '.join(cmd),
            }
    except Exception as exc:
        log('执行 Gradle 任务发生异常: %s' % exc)
        return {
            'success': False,
            'returncode': -1,
            'output': str(exc),
            'command': ' '.join(cmd),
        }
