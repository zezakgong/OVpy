# -*- coding: utf-8 -*-
"""
根据包名查询对应 jks 文件的签名信息。
密码配置（与 生成签名文件.py 一致）：
    keystore_password = "123456qs"
    key_alias         = "key0"
    key_password      = "123456qs"

用法：
    python 查询签名信息.py <包名>
    python 查询签名信息.py          # 不带参数则进入交互模式
"""

import os
import subprocess
import sys
import re

if __package__:
    from .paths_config import JKS_DIR
    from .build_env import gradle_env
else:
    JKS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jks')

KEYSTORE_PASSWORD = '123456qs'
KEY_ALIAS = 'key0'
KEY_PASSWORD = '123456qs'


def find_jks(package_name: str) -> str:
    """根据包名在 jks 目录下查找对应的 .jks 文件"""
    if not os.path.isdir(JKS_DIR):
        raise FileNotFoundError(f'jks 目录不存在: {JKS_DIR}')

    if not re.fullmatch(r'[a-zA-Z0-9_]+(?:\.[a-zA-Z0-9_]+)+', package_name):
        raise ValueError('请输入有效的应用包名，例如 com.example.game')
    target = f'{package_name}.jks'
    jks_path = os.path.join(JKS_DIR, target)
    if not os.path.isfile(jks_path):
        # 列出前 20 个候选，方便排查拼写错误
        candidates = sorted(f for f in os.listdir(JKS_DIR) if f.endswith('.jks'))
        raise FileNotFoundError(
            f'未找到 {target}\n目录下共有 {len(candidates)} 个 jks 文件,前 20 个:\n'
            + '\n'.join(candidates[:20])
        )
    return jks_path


def query_signature(jks_path: str) -> str:
    """调用 keytool 读取签名信息,使用 UTF-8 编码避免 Windows 中文乱码"""
    env = gradle_env() if __package__ else os.environ.copy()
    env['JAVA_TOOL_OPTIONS'] = '-Dfile.encoding=UTF-8'

    args = [
        os.path.join(env['JAVA_HOME'], 'bin', 'keytool.exe' if os.name == 'nt' else 'keytool') if env.get('JAVA_HOME') else 'keytool',
        '-list', '-v',
        '-keystore', jks_path,
        '-storepass', KEYSTORE_PASSWORD,
        '-alias', KEY_ALIAS,
        '-keypass', KEY_PASSWORD,
    ]

    result = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding='utf-8',
        env=env,
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or 'keytool 执行失败')
    return result.stdout


def honor_jks_pipeline(text, _template_text='', progress_cb=None):
    """在工具中按包名查询 JKS 签名信息。"""
    package = re.sub(r'^(?:包名|应用包名|package)\s*[:：=]\s*', '', (text or '').strip(), flags=re.IGNORECASE)
    try:
        if progress_cb:
            progress_cb(10, 100, '正在查询 JKS 签名信息...')
        path = find_jks(package)
        signature = query_signature(path)
        return {
            'panes': [('签名信息', signature), ('执行日志', f'JKS 文件：{path}\n签名信息查询成功')],
            'warnings': [],
            'package': package,
            'notice': '签名信息查询成功',
        }
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired, UnicodeError) as exc:
        message = str(exc)
        return {
            'panes': [('警告', message)],
            'warnings': [message],
            'package': package,
            'alert': message,
            'notice': '签名信息查询失败',
        }


def main() -> int:
    if len(sys.argv) >= 2:
        package_name = sys.argv[1].strip()
    else:
        try:
            package_name = input('请输入包名: ').strip()
        except EOFError:
            print('未提供包名,已退出。')
            return 1

    if not package_name:
        print('包名不能为空。')
        return 1

    try:
        jks_path = find_jks(package_name)
    except (FileNotFoundError, ValueError) as e:
        print(str(e))
        return 1

    print(f'jks 文件: {jks_path}')
    print('-' * 60)
    try:
        print(query_signature(jks_path))
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        print(f'读取签名失败: {e}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())