"""谷歌替换签名工具（Google Play App Signing 密钥导出）。

功能：
1. 校验本地 JKS 文件（jks/<包名>.jks）和 Google 提供的加密公钥
   （路径见 paths_config.py 的 JKS_DIR / GOOGLE_KEY_DIR）。
2. 调用 pepk.jar 生成加密私钥 zip 文件（输出至 GOOGLE_KEY_DIR/zip/<包名>.zip）。
3. 使用伪终端（winpty）在后台静默交互传参，无需弹出外部 CMD 窗口手动输入密码。
4. 支持单包名、批量包名列表，支持自定义密码和别名。
"""

import os
import re
import subprocess
import time

from .paths_config import (
    GOOGLE_KEY_DIR,
    GOOGLE_KEY_ZIP_SUBDIR,
    JKS_DIR,
    PEPK_JAR,
)

# ---------------------------------------------------------------------------
# 常量配置
# ---------------------------------------------------------------------------
DEFAULT_PASSWORD = "123456qs"
DEFAULT_ALIAS = "key0"

# BASE_DIR = 仓库根目录；JKS_DIR / ENCRYPTION_KEY_DIR / PEPK_JAR 均来自
# paths_config.py，换机器时只改那个文件。
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENCRYPTION_KEY_DIR = GOOGLE_KEY_DIR

HELP_TEXT = """【使用说明】
1. 在上方输入框输入应用包名，支持：
   - 直接输入包名，如：com.example.game
   - 带有标签的输入，如：包名：com.example.game
   - 批量导出：每行一个包名
2. 可选配置（若留空则使用默认值）：
   - 密码：xxxx（默认: 123456qs）
   - 别名：xxxx（默认: key0）
3. 依赖文件路径规则：
   - JKS 路径: {jks_dir}\\<包名>.jks
   - PEM 路径: {enc_dir}\\<包名>.pem
   - pepk.jar: {pepk_jar}
4. 导出结果：
   - 输出至: {out_dir}\\<包名>.zip（若 zip 目录不存在则输出至根目录）
   - 无需弹出外部 CMD 窗口，后台自动输入密码并完成签名导出。
""".format(jks_dir=JKS_DIR, enc_dir=ENCRYPTION_KEY_DIR, pepk_jar=PEPK_JAR,
           out_dir=os.path.join(ENCRYPTION_KEY_DIR, GOOGLE_KEY_ZIP_SUBDIR))


def get_default_output_dir(enc_dir=ENCRYPTION_KEY_DIR):
    """获取默认输出目录，优先使用 zip/ 子目录。"""
    zip_subdir = os.path.join(enc_dir, GOOGLE_KEY_ZIP_SUBDIR)
    if os.path.isdir(zip_subdir):
        return zip_subdir
    return enc_dir


def parse_google_sign_input(text):
    """从用户输入中提取包名列表、密码、别名。

    返回:
        {
            'packages': ['com.xxx.yyy', ...],
            'password': '...',
            'alias': '...'
        }
    """
    packages = []
    password = DEFAULT_PASSWORD
    alias = DEFAULT_ALIAS

    lines = [line.strip() for line in (text or "").splitlines()]
    pkg_pattern = re.compile(r'^[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+$')

    for line in lines:
        if not line or line.startswith('#'):
            continue

        # 密码
        m_pwd = re.match(r'^(?:密码|password)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_pwd:
            val = m_pwd.group(1).strip()
            if val:
                password = val
            continue

        # 别名
        m_alias = re.match(r'^(?:别名|alias)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_alias:
            val = m_alias.group(1).strip()
            if val:
                alias = val
            continue

        # 包名标签
        m_pkg = re.match(r'^(?:包名|package(?:_name)?)\s*[:：=]\s*(.+)$', line, re.IGNORECASE)
        if m_pkg:
            raw_pkg = m_pkg.group(1).strip()
            cand = raw_pkg.split()[0]
            if cand and cand not in packages:
                packages.append(cand)
            continue

        # 链接中的包名提取
        m_link = re.search(r'id=([a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+)', line)
        if m_link:
            cand = m_link.group(1)
            if cand not in packages:
                packages.append(cand)
            continue

        # 直接输入包名
        cand = line.split()[0]
        if pkg_pattern.match(cand):
            if cand not in packages:
                packages.append(cand)

    return {
        'packages': packages,
        'password': password,
        'alias': alias,
    }


def _run_pepk(cmd, password, cwd=None, timeout=60, stage_cb=None):
    """运行 pepk.jar。

    优先使用 winpty (PtyProcess) 模拟隐藏控制台，以便自动向 Java System.console() 输入密码，
    完全不弹出 CMD 窗口。若无 winpty 则回退到无窗口 subprocess.run。
    """
    try:
        import winpty
        if stage_cb:
            stage_cb(20, "启动后台虚拟终端会话...")
        pty = winpty.PtyProcess.spawn(cmd, cwd=cwd)
        accum = []
        start = time.time()
        pass_count = 0
        if stage_cb:
            stage_cb(30, "加载 Java 运行环境及 pepk.jar...")

        while True:
            if time.time() - start > timeout:
                try:
                    pty.terminate(force=True)
                except Exception:
                    pass
                raise TimeoutError("执行超时（超过 %ds）" % timeout)

            try:
                data = pty.read()
                if data:
                    accum.append(data)
                    lower = data.lower()
                    if "enter password for store" in lower:
                        pass_count += 1
                        if stage_cb:
                            stage_cb(45, "读取密钥库成功，正在输入 store 密码...")
                        pty.write(f"{password}\r\n")
                    elif "enter password for key" in lower:
                        pass_count += 1
                        if stage_cb:
                            stage_cb(65, "验证密钥库成功，正在输入 alias 密码...")
                        pty.write(f"{password}\r\n")
                    elif "password" in lower and pass_count < 2:
                        pass_count += 1
                        if stage_cb:
                            stage_cb(50 + pass_count * 10, "正在提交密码...")
                        pty.write(f"{password}\r\n")
            except EOFError:
                break
            except Exception:
                if not pty.isalive():
                    break
            time.sleep(0.03)

        if stage_cb:
            stage_cb(85, "RSA-AES 加密与私钥签名完成，正在生成 ZIP...")

        pty.wait()
        full_output = "".join(accum)
        # 清理控制台 ANSI 转义序列
        clean_output = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', '', full_output)
        return pty.exitstatus, clean_output
    except ImportError:
        # 回退模式（无窗口执行）
        if stage_cb:
            stage_cb(30, "回退模式: 启动独立子进程...")
        creationflags = 0
        if os.name == 'nt':
            creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)
        proc = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True,
            timeout=timeout, creationflags=creationflags
        )
        if stage_cb:
            stage_cb(85, "进程执行完毕...")
        return proc.returncode, (proc.stderr or proc.stdout or "")


def export_encrypted_key(package_name, password=DEFAULT_PASSWORD, alias=DEFAULT_ALIAS,
                         jks_dir=JKS_DIR, enc_dir=ENCRYPTION_KEY_DIR,
                         pepk_jar=PEPK_JAR, output_dir=None, stage_cb=None):
    """调用 pepk.jar 静默导出 Google Play 签名私钥。

    返回:
        {
            'package': package_name,
            'success': True / False,
            'output_file': path,
            'size': int,
            'duration': float,
            'output': str,
        }
    """
    if stage_cb:
        stage_cb(5, f"检查 {package_name} 文件...")

    if not os.path.exists(pepk_jar):
        raise FileNotFoundError(f"pepk.jar 不存在: {pepk_jar}")

    jks_file = os.path.join(jks_dir, f"{package_name}.jks")
    if not os.path.exists(jks_file):
        raise FileNotFoundError(f"JKS 密钥文件不存在: {jks_file}")

    pem_file = os.path.join(enc_dir, f"{package_name}.pem")
    if not os.path.exists(pem_file):
        raise FileNotFoundError(f"PEM 加密公钥不存在: {pem_file}")

    out_dir = output_dir or get_default_output_dir(enc_dir)
    os.makedirs(out_dir, exist_ok=True)
    output_file = os.path.join(out_dir, f"{package_name}.zip")

    if stage_cb:
        stage_cb(12, "准备输出环境...")

    # pepk.jar 在输出文件已存在时会直接抛 FileAlreadyExistsException，故执行前先清理旧文件
    if os.path.exists(output_file):
        try:
            os.remove(output_file)
        except OSError as e:
            raise OSError(f"无法清理已存在的旧输出文件 {output_file}: {e}")

    cmd = [
        "java", "-jar", pepk_jar,
        "--keystore", jks_file,
        "--alias", alias,
        "--keystore-pass", password,
        "--key-pass", password,
        "--output", output_file,
        "--signing-keystore", jks_file,
        "--signing-key-alias", alias,
        "--rsa-aes-encryption",
        "--encryption-key-path", pem_file,
    ]

    start_time = time.time()
    exit_code, full_output = _run_pepk(
        cmd, password=password, cwd=enc_dir, timeout=60, stage_cb=stage_cb
    )
    duration = time.time() - start_time

    if exit_code != 0:
        err_msg = full_output.strip()
        raise RuntimeError(f"pepk 导出失败 (exit {exit_code}): {err_msg}")

    if not os.path.exists(output_file):
        raise FileNotFoundError(f"pepk 运行完毕但未生成输出文件: {output_file}")

    if stage_cb:
        stage_cb(95, "校验生成文件完整性...")

    size = os.path.getsize(output_file)
    if stage_cb:
        stage_cb(100, f"完成 ({size} 字节)")

    return {
        'package': package_name,
        'success': True,
        'output_file': output_file,
        'size': size,
        'duration': duration,
        'output': full_output,
    }


def google_sign_pipeline(text, _template_text='', progress_cb=None):
    """GUI / CLI pipeline: 接收文本输入，执行导出并返回结构化结果。"""
    parsed = parse_google_sign_input(text)
    packages = parsed['packages']
    password = parsed['password']
    alias = parsed['alias']

    if not packages:
        return {
            'panes': [
                ('说明', HELP_TEXT),
                ('警告', '未从输入中识别出有效的应用包名。\n\n请输入包名（如 com.example.game），然后点击执行。'),
            ],
            'warnings': ['未从输入中识别出有效的应用包名'],
            'package': '',
            'alert': '请输入有效包名',
            'notice': '未识别到包名',
        }

    logs = []
    warnings = []
    success_count = 0
    total_count = len(packages)

    if progress_cb:
        progress_cb(0, 100, f"准备导出共 {total_count} 个应用...")

    logs.append("====== 谷歌替换签名导出任务 ======")
    logs.append(f"目标数量: {total_count} 个应用")
    logs.append(f"使用别名: {alias}")
    logs.append(f"输出目录: {get_default_output_dir()}")
    logs.append("-" * 50)

    for idx, pkg in enumerate(packages):
        display_num = idx + 1

        def make_stage_cb(curr_idx=idx, current_pkg=pkg):
            def _cb(pkg_pct, stage_msg):
                if progress_cb:
                    base_pct = (curr_idx / total_count) * 100.0
                    overall = int(base_pct + (pkg_pct / 100.0) * (100.0 / total_count))
                    overall = min(max(overall, 0), 100)
                    progress_cb(overall, 100, f"[{curr_idx + 1}/{total_count}] {current_pkg}: {stage_msg}")
            return _cb

        stage_reporter = make_stage_cb()
        stage_reporter(0, "开始处理...")

        logs.append(f"\n[{display_num}/{total_count}] 处理应用: {pkg}")
        try:
            res = export_encrypted_key(
                pkg, password=password, alias=alias, stage_cb=stage_reporter
            )
            success_count += 1
            logs.append(f"  [√] 成功生成: {res['output_file']}")
            logs.append(f"  [√] 文件大小: {res['size']} 字节 | 耗时: {res['duration']:.2f}s")
        except Exception as exc:
            err_str = str(exc)
            warnings.append(f"[{pkg}] {err_str}")
            logs.append(f"  [×] 失败: {err_str}")

    if progress_cb:
        progress_cb(100, 100, f"全部 {total_count} 个应用处理完成")

    logs.append("\n" + "=" * 50)
    logs.append(f"执行完毕: 成功 {success_count}/{total_count}，失败 {len(warnings)}")

    alert = ""
    if warnings:
        alert = f"有 {len(warnings)} 个应用导出失败，请查看日志排查"
    notice = f"成功 {success_count}/{total_count}"

    panes = [
        ('执行日志', '\n'.join(logs)),
        ('说明', HELP_TEXT),
    ]
    if warnings:
        panes.insert(1, ('警告', '\n\n'.join(warnings)))

    return {
        'panes': panes,
        'warnings': warnings,
        'package': packages[0] if packages else '',
        'alert': alert,
        'notice': notice,
    }
