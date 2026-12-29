#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""OV Tools 快捷启动入口 —— 在 PyCharm 里直接右键本文件 → Run 即可启动。

可选参数：
    --debug   开启 WebView 调试模式（DevTools）
    --cli     进入命令行模式
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app_tools.__main__ import main  # noqa: E402


if __name__ == '__main__':
    main()
