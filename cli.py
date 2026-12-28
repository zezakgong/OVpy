"""控制台模式（`--cli`）：沿用最早那套"粘贴到 end 结束"的交互。

图形界面走的是 app_tools/ui/ 里的 pipeline，这里只是把同样的结果打到控制台。
"""

import json

from . import (
    DKJ_SAMPLE_TEXT, GOOGLE_SAMPLE_TEXT, MI_SAMPLE_TEXT, OV_SAMPLE_TEXT,
)
from .ov_ads import parse_config
from .paths_config import AD_CSV_DIR as CSV_DIR


def _force_utf8_stdio():
    """Windows 上 input() 从重定向 stdin 读时默认按 GBK/cp936 解码，中文 key 会
    被读成乱码字节，与代码里写死的字符串（如 "域名" / "外部插屏"）匹配失败。这里在
    控制台模式下把 stdin/stdout 强制 reconfigure 成 UTF-8，保证中文 key 准确识别。"""
    import sys

    for name in ('stdin', 'stdout', 'stderr'):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, 'reconfigure', None)
        if reconfigure is not None:
            try:
                reconfigure(encoding='utf-8')
            except Exception:
                pass


def read_input(banner, sample):
    print('=' * 60)
    print(banner)
    print('=' * 60)
    print('连续输入（可直接整段粘贴），单独一行 end 结束全部输入。示例：')
    print()
    for line in sample.splitlines():
        print('  ' + line)
    print()

    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line.strip().lower() == 'end':
            break
        lines.append(line)
    return '\n'.join(lines)


def show(result, check_json=True):
    """把 pipeline 的 panes 按页签顺序打到控制台。"""
    for label, content in result['panes']:
        print()
        print('=' * 60)
        print(label)
        print('=' * 60)
        print(content)

    warnings = result['warnings']
    if warnings:
        print()
        print('注意（%d 条）：见上面「警告」段' % len(warnings))

    # 顺手确认第一页是真 JSON，别给出一段不能用的东西
    if check_json:
        try:
            json.loads(result['panes'][0][1])
        except ValueError as exc:
            print()
            print('!! 主 JSON 解析失败：%s' % exc)


def main_ov():
    from . import CLI

    _force_utf8_stdio()
    text = read_input('海外 OV 广告参数配置工具', OV_SAMPLE_TEXT)
    if not parse_config(text)['package']:
        print()
        print('!! 输入里没读到"包名"，无法定位 csv（%s\\<包名>.csv），'
              '105 / 106 / 107 / 108 组将被跳过' % CSV_DIR)
    show(CLI['ov'](text))


def main_mi():
    from . import CLI

    _force_utf8_stdio()
    text = read_input('小米 / 打包机 参数配置工具', MI_SAMPLE_TEXT)
    show(CLI['mi'](text))


def main_dkj():
    from . import CLI

    _force_utf8_stdio()
    text = read_input('打包机本地参数配置工具', DKJ_SAMPLE_TEXT)
    show(CLI['dkj'](text))


def main_packer():
    """控制台跑打包机模板：直接读工程根目录路径（不是 multiline 文本）。"""
    from . import CLI
    from .packer import packer_run

    _force_utf8_stdio()
    print('打包机工程模板：输入 Android 工程根目录的绝对路径，'
          '按下回车就执行。')
    print()
    project_dir = input('工程目录: ').strip()
    if not project_dir:
        print('未输入路径，退出。')
        return
    try:
        result = packer_run(project_dir)
    except Exception as exc:
        print('!! 失败：%s' % exc)
        return
    show(CLI['packer'](project_dir), check_json=False)


def main_google():
    """控制台跑谷歌替换签名导出。"""
    from . import CLI, GOOGLE_SAMPLE_TEXT

    _force_utf8_stdio()
    text = read_input('谷歌替换签名导出工具', GOOGLE_SAMPLE_TEXT)
    show(CLI['google'](text), check_json=False)


def main_env():
    """控制台跑环境自检。"""
    from . import CLI

    _force_utf8_stdio()
    show(CLI['env'](), check_json=False)
