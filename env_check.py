# -*- coding: utf-8 -*-
"""「环境自检」逻辑与 pipeline：一次性检查 JDK / SDK / Gradle / 模板 / 资源 / 网络。

界面已迁至现代前端（app_tools/web/src/pages/EnvCheckPage.tsx），
检测逻辑在 build_env.py，这里保留 CLI 与配置文件路径常量。
"""

import os

from . import build_env
from .paths_config import APP_TOOLS_DIR

# 配置文件路径 —— 出问题时可一键打开修改
CONFIG_FILE = os.path.join(APP_TOOLS_DIR, 'paths_config.py')


def env_check_pipeline(text=None, _template_text='', progress_cb=None):
    """CLI / 通用：跑一遍自检，返回标准 pipeline 结果。"""
    if progress_cb:
        progress_cb(30, 100, '正在检查构建环境...')
    items = build_env.check_build_env(check_network=True)
    report = build_env.format_report(items)
    if progress_cb:
        progress_cb(100, 100, '检查完成')

    n_err = sum(1 for i in items if i['level'] == 'error')
    return {
        'panes': [
            ('环境自检', report),
            ('改哪里', _FIX_HELP),
        ],
        'warnings': [i['detail'] for i in items if i['level'] == 'error' and i.get('detail')],
        'package': '',
        'target_dir': '',
        'alert': '环境有 %d 项待处理，详见「环境自检」页签' % n_err if n_err else '',
        'notice': build_env.summarize(items),
    }


_FIX_HELP = """\
要改的东西都在一个文件里：app_tools/paths_config.py 的「2. 外部绝对路径」。

换一台机器，按这个顺序来：

1. 打开 paths_config.py，改第 2 组里的路径：
     GAME_ROOT_DIR        游戏工程放哪
     GAME_TEMPLATE_DIR    白包工程模板在哪
     AD_CSV_DIR           Adsurge 的 csv 在哪
     GOOGLE_KEY_DIR       Google 私钥和 pepk.jar 在哪
     ANDROID_SDK_DIR      Android SDK 在哪（空 = 用系统 ANDROID_HOME）
     JAVA_HOME_DIR        JDK 在哪（空 = 用系统 JAVA_HOME）
     GRADLE_USER_HOME_DIR  Gradle 缓存目录（空 = 用系统变量 / 默认值）

2. 回到「环境自检」页签点「重新检测」，把所有红色项处理掉。

3. 常见红色项怎么处理：
     · 没找到 JDK            → 装 JDK 17+，或把 JAVA_HOME_DIR 指过去
     · Android SDK 路径不存在 → 改成你机器上真实的 SDK 目录
     · 没装 platform 35      → 用 Android Studio 的 SDK Manager 装
     · 私有 Maven 连不上     → 连上公司内网 / VPN（内部 SDK 只在那里）
     · 模板路径不存在        → 把模板整个目录拷过去再改路径
     · pepk.jar 缺失        → 把 pepk.jar 放到 GOOGLE_KEY_DIR 下
"""
