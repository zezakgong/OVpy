#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""广告参数配置工具 —— 入口。

    python -m app_tools                  打开图形界面
    python -m app_tools --cli            控制台跑海外 OV 那套（默认）
    python -m app_tools --cli mi         控制台跑小米那套
    python -m app_tools --cli dkj        控制台跑打包机本地参数那套
    python -m app_tools --cli packer     控制台跑打包机工程模板
    python -m app_tools --cli google     控制台跑谷歌替换签名导出
    python -m app_tools --cli env        控制台跑环境自检（换机器后先跑这个）

在 PyCharm 里直接右键本文件 → Run 也可以（那时是"脚本模式"，下面的
__package__ 判断会负责把项目根目录补进 sys.path）。
"""

import os
import sys

# 被当成普通脚本直接跑（python app_tools\__main__.py）时，包内没有 __package__，
# 且 sys.path[0] 是 app_tools/ 而不是项目根目录，这里补上让 `import app_tools` 可用。
if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_tools import run_gui  # noqa: E402


def main():
    from app_tools.cli import (
        main_dkj, main_env, main_google, main_mi, main_ov, main_packer,
    )

    if '--cli' in sys.argv:
        rest = [arg for arg in sys.argv[1:] if arg != '--cli']
        which = rest[0].lower() if rest else 'ov'
        if which in ('ov', 'mi', 'dkj', 'packer', 'google', 'env'):
            {'ov': main_ov, 'mi': main_mi, 'dkj': main_dkj,
             'packer': main_packer, 'google': main_google,
             'env': main_env}[which]()
        else:
            print('未知工具 %r，可选：ov（默认） / mi / dkj / packer / google / env' % which)
            sys.exit(2)
        return

    try:
        import PySide6  # noqa: F401
    except ImportError:
        from app_tools.cli import _force_utf8_stdio

        _force_utf8_stdio()
        print('!! 没有安装 PySide6，图形界面无法启动。\n')
        print('   在项目目录下执行下面任意一条即可（只需装一次）：\n')
        print('     uv pip install PySide6-Essentials')
        print('     pip install PySide6-Essentials\n')
        print('   已经装过的话，检查一下 PyCharm 用的解释器是不是项目里的 .venv。\n')
        print('   临时用控制台版：python -m app_tools --cli\n')
        sys.exit(1)
    run_gui()


if __name__ == '__main__':
    main()
