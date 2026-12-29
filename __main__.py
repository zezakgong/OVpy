#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""OV Tools —— 入口。

    python -m app_tools                  打开现代桌面界面（pywebview + Edge WebView2 + React）
    python -m app_tools --debug          以调试模式打开桌面界面（可开 DevTools）
    python -m app_tools --cli            控制台跑海外 OV 那套（默认）
    python -m app_tools --cli mi         控制台跑小米那套
    python -m app_tools --cli dkj        控制台跑打包机本地参数那套
    python -m app_tools --cli packer     控制台跑打包机工程模板
    python -m app_tools --cli google     控制台跑谷歌替换签名导出
    python -m app_tools --cli version    控制台跑 Android 版本号升级并提交 Git
    python -m app_tools --cli env        控制台跑环境自检（换机器后先跑这个）
"""

import os
import sys

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_tools import run_gui  # noqa: E402


def main():
    from app_tools.cli import (
        main_dkj, main_env, main_google, main_mi, main_ov, main_packer,
        main_version,
    )

    if '--cli' in sys.argv:
        rest = [arg for arg in sys.argv[1:] if arg != '--cli']
        which = rest[0].lower() if rest else 'ov'
        if which in ('ov', 'mi', 'dkj', 'packer', 'google', 'version', 'env'):
            {'ov': main_ov, 'mi': main_mi, 'dkj': main_dkj,
             'packer': main_packer, 'google': main_google,
             'version': main_version, 'env': main_env}[which]()
        else:
            print('未知工具 %r，可选：ov（默认） / mi / dkj / packer / google / version / env' % which)
            sys.exit(2)
        return

    debug = '--debug' in sys.argv
    run_gui(debug=debug, dev='--dev' in sys.argv)


if __name__ == '__main__':
    main()
