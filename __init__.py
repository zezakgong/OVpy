"""广告参数配置工具 —— 解析逻辑与界面分离。

    app_tools/
        paths_config.py 全部路径配置（换机器只改这一个文件）
        textutil.py   几套解析器共用的小工具
        ov_ads.py     海外 OV：读 Adsurge csv → placements JSON
        mi_ads.py     小米：基础参数 JSON + 8 section 广告位 JSON
        dkj_ads.py    打包机本地参数：扁平 JSON
        ui/
            style.py  配色 / 字体 / QSS
            app.py    共用界面：一个窗口 + 多个工具页签

加一个新工具：在本文件 TOOLS 里加一条（写好 pipeline / 示例 / 提示语），
再加一个 `xxx_ads.py` 实现 pipeline 即可，界面代码不用动。
"""

import os

from .dkj_ads import dkj_pipeline
from .env_check import env_check_pipeline
from .game_project import batch_game_project_pipeline, game_project_pipeline
from .google_sign import google_sign_pipeline
from .mi_ads import load_template, mi_pipeline, save_template
from .ov_ads import ov_pipeline
from .ov_dkj import ov_dkj_pipeline
from .packer import packer_pipeline
from .paths_config import (
    AD_CSV_DIR,
    GAME_TEMPLATE_DIR,
    GOOGLE_KEY_DIR,
    GOOGLE_KEY_ZIP_SUBDIR,
    JKS_DIR,
    PEPK_JAR,
    PROJECT_ROOT,
)

try:
    from .paths_config import GAME_ASSET_DIR
except ImportError:
    GAME_ASSET_DIR = r"G:\GameAsset\2026-11-16"

try:
    from .paths_config import GAME_ICON_ROOT_DIR
except ImportError:
    GAME_ICON_ROOT_DIR = r"\\192.168.3.104\ydwxgames\4、海外应用业务\#OV海外\上架素材"
from .project_search import project_search_pipeline
from .version_bump import DEFAULT_COMMIT_MESSAGE, check_project_match, version_bump_pipeline

OV_SAMPLE_TEXT = """包名：com.xxx.yyy
链接：https://play.google.com/store/apps/details?id=com.xxx.yyy

topon
应用ID：hxxxxxxxxxxxxxx
App Key：axxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
外部插屏
ID：nxxxxxxxxxxxxxx
外部激励
ID：nxxxxxxxxxxxxxx

pangle
应用ID：xxxxxxxx
外部插屏
ID：xxxxxxxx
外部激励
ID：xxxxxxxx

Adsurge
应用ID：xxxxx
外部插屏-兜底
ID：xxxxx
外部激励-兜底
ID：xxxxx

appId:xxxxx
隐私政策：https://...
用户政策：https://...
adjust:xxxxx
域名：xxxxxx.xxx
账户：xxxx@xxx.xxx
end"""

INPUT_PLACEHOLDER = (
    '在此粘贴广告参数（包名 / 链接 / topon / pangle / Adsurge / appId / 域名 / '
    'adjust …）\n'
    '粘贴完点下方蓝色按钮「转换 → 生成 JSON」，或按 Ctrl+Enter。\n'
    '（没有现成参数可点「载入示例」看格式）'
)

MI_SAMPLE_TEXT = """包名：com.ymfgd.tea.pop
链接：https://play.google.com/store/apps/details?id=com.ymfgd.tea.pop

topon
应用ID：h1hoijkmoae676
App Key：ac82ab9e530d2fd423ba8adecf9857458
插屏
ID：n1hrak1trf51fu
激励
ID：n1hrak1trqdq9s
横幅
ID：n1hrak1ts3c89c
开屏
ID：n1hrak1ttnodes
原生
ID：n1hrak1tsf7pp8
原生banner
原生1
ID：n1hrak1tsopd08
原生2
ID：n1hrak1tt3ajlk
原生3
ID：n1hrak1tte88gi

pangle
应用ID：8921351
插屏
ID：983972278
激励
ID：983972232
横幅
ID：983972233
开屏
ID：890206509
原生
ID：983972277
原生banner
原生1
ID：983972097
原生2
ID：983972003
原生3
ID：983972099

AdMob
应用ID：ca-app-pub-3965761837435301~7372058592

appId:20948
隐私政策：https://sites.google.com/view/tea-pop-shop-private
用户政策：https://...
adjust:d9iz3bmk4xkw
域名：lsbsnxhmufpf.online
账户：qurbanali3239@gmail.com"""

MI_INPUT_PLACEHOLDER = (
    '在此粘贴打包机参数（包名 / 链接 / topon / pangle / AdMob / appId / 域名 / adjust …）\n'
    '广告位写法：广告名单独一行（如 插屏 / 激励 / 横幅 / 开屏 / 原生 / 原生banner 下的 原生1…），下一行写「ID：xxx」。\n'
    '粘贴完点下方蓝色按钮转换，或按 Ctrl+Enter。（没有现成参数可点「载入示例」）'
)

DKJ_SAMPLE_TEXT = """包名：com.example.app
adjust：hhkxlheicv7k
eventToken：xxxxxxxx

topon
应用ID：h6a19580cab70c
App Key：aeecb71b8e67b3d4453d3cefec40ced68
外部插屏：n1hcvu8neotiu7
外部激励：n1hcvu8neou65u
内部激励：n1hcvu8neottcr
横幅：n1hcvu8neou1gi

pangle
应用ID：8833641
外部插屏：983195969
外部激励：983216299

appicad
应用ID：xxxxxxxx
外部插屏
ID：xxxxxxxx
外部激励：xxxxxxxx
end"""

DKJ_INPUT_PLACEHOLDER = (
    '在此粘贴打包机参数（包名 / adjust / eventToken / topon / pangle / appicad …）\n'
    '广告位两种写法都行：「外部插屏：xxxxx」同一行，'
    '或者「外部插屏」换行再写「ID：xxxxx」。\n'
    '粘贴完点下方蓝色按钮转换，或按 Ctrl+Enter。（没有现成参数可点「载入示例」）'
)

GOOGLE_SAMPLE_TEXT = """包名：com.xxx.yyy
密码：123456qs
别名：key0"""

GOOGLE_INPUT_PLACEHOLDER = (
    '在此输入或粘贴应用包名（支持直接输入包名、多行批量包名、或 包名：com.xxx）。\n'
    '可选配置（按需填写，不填默认）：\n'
    '  密码：123456qs\n'
    '  别名：key0\n'
    '输入完点击下方蓝色按钮「导出签名 ZIP」，或按 Ctrl+Enter。\n'
    '依赖 {pepk_jar} 及 PEM，输出至 {out_dir}\\<包名>.zip。'
).format(pepk_jar=PEPK_JAR, out_dir=os.path.join(GOOGLE_KEY_DIR, GOOGLE_KEY_ZIP_SUBDIR))

TOOLS = [
    dict(
        tab='海外 OV 广告配置',
        group='广告配置',
        icon='sliders',
        title='海外 OV 广告配置',
        subtitle=(
            '粘贴广告参数 → 同时出「广告配置 JSON」(按包名读 '
            '{csv_dir}\\<包名>.csv 拼 placements) 和「打包机本地 JSON」'
            '(topon / pangle / appicad 三个渠道的扁平结果)。'
            '输入格式相同，结果页签里分开。'
        ).format(csv_dir=AD_CSV_DIR),
        placeholder=INPUT_PLACEHOLDER,
        sample=OV_SAMPLE_TEXT,
        pipeline=ov_dkj_pipeline,
    ),
    dict(
        tab='小米 / 打包机配置',
        group='广告配置',
        icon='smartphone',
        title='小米 / 打包机参数配置',
        subtitle='粘贴打包机参数 → 输出「基础参数 JSON」与「策略配置 JSON」'
                 '（策略配置会自动把 TopOn / Pangle 广告位填入「策略配置模板」）',
        placeholder=MI_INPUT_PLACEHOLDER,
        sample=MI_SAMPLE_TEXT,
        pipeline=mi_pipeline,
        # 模板编辑器是这一页的**子页签**，跟「小米 / 打包机参数配置」同级，
        # 不是最外层的第 4 个工具页。整页高度可用，改起来不挤。
        template=dict(
            store='strategy',
            tab='策略配置模板',
            title='策略配置模板',
            subtitle='存放在 app_tools\\strategy_template.json。'
                     '左边的「小米 / 打包机参数配置」转换时，会把模板里的 '
                     'adIds 与 pangleAdIds 换成算出来的广告位数据，其余策略字段原样保留。'
                     '在这里改完点「保存模板」，以后都按新模板出；'
                     '不保存也会直接用于本次转换。',
            load=load_template,
            save=save_template,
        ),
    ),
    dict(
        tab='打包机模板',
        group='工程构建',
        icon='package',
        title='打包机工程模板',
        subtitle='把 Android 工程根目录粘到输入框，点「运行」就会读它的 '
                 'app\\build.gradle.kts 取包名，然后按模板（app_tools\\templates\\'
                 'packer_template\\）改写 build.gradle.kts、复制 libs/Java/manifest/'
                 'assets/settings、删旧模块，并自动执行 Gradle 任务 :app:renameClass。'
                 '模板和原 制作打包机工程模板.py 一致。',
        placeholder=('在此粘贴 Android 工程根目录的绝对路径（要有 '
                     'app\\build.gradle.kts 且其中写了 namespace = "…"）\n'
                     '粘贴完点下方蓝色按钮「运行」执行，或按 Ctrl+Enter。'),
        sample='E:\\path\\to\\AndroidProject',
        pipeline=packer_pipeline,
        convert_label='运行',
        result_label='日志输出',
    ),
    dict(
        tab='谷歌替换签名',
        group='工程构建',
        icon='key',
        title='谷歌替换签名（导出 Play Encrypt Private Key）',
        subtitle=(
            '读取 {jks_dir}\\<包名>.jks 与 {key_dir}\\<包名>.pem，调用 pepk.jar 导出 '
            '{out_dir}\\<包名>.zip。'
            '无需弹出 CMD 窗口，自动静默传入密码。'
        ).format(
            jks_dir=JKS_DIR, key_dir=GOOGLE_KEY_DIR,
            out_dir=os.path.join(GOOGLE_KEY_DIR, GOOGLE_KEY_ZIP_SUBDIR)),
        placeholder=GOOGLE_INPUT_PLACEHOLDER,
        sample=GOOGLE_SAMPLE_TEXT,
        pipeline=google_sign_pipeline,
        convert_label='导出签名 ZIP',
        result_label='导出日志',
    ),
    dict(
        tab='创建白包工程',
        group='工程构建',
        icon='rocket',
        title='创建白包工程',
        subtitle=(
            '支持批量粘贴（Excel Tab / | / 逗号）与单条加入队列，串行创建多个白包工程。'
            '自动重构包名路径、生成随机 classPrefixName、创建 JKS 签名、缩放替换图标、'
            '注入 Cordova 并执行 :app:renameClass。'
        ),
        pipeline=batch_game_project_pipeline,
    ),
    dict(
        tab='版本号升级',
        group='工程构建',
        icon='git_branch',
        title='Android 版本号升级并提交 Git',
        subtitle='输入游戏名称（自动按「项目搜索」配置的目录映射）或工程根目录路径，'
                 '自动将 app\\build.gradle.kts（或 build.gradle）里的 versionCode 与 '
                 'versionName 末位数字各加 1，并仅提交该文件到 Git。',
        show_sample=False,
        fields=[
            dict(
                id='project_dir',
                label='游戏名称 / 工程目录',
                placeholder=r'例如：Bubble Kingdom 或 BubbleKingdom 或 H:\HaiWai\BubbleKingdom',
                hint='输入游戏名称自动映射工程目录（沿用「项目搜索」配置）；也支持直接粘贴完整工程路径',
                live_check=check_project_match,
                required=True,
            ),
            dict(
                id='commit_message',
                label='提交信息',
                default=DEFAULT_COMMIT_MESSAGE,
                placeholder=DEFAULT_COMMIT_MESSAGE,
                hint='默认为「版本号升级」，留空也使用该默认值',
                required=False,
            ),
            dict(
                id='push_remote',
                label='推送到远程',
                type='select',
                options=['是', '否'],
                default='是',
                hint='默认为 是（commit 后自动 git push），选择 否 仅本地提交',
                required=False,
            ),
        ],
        pipeline=version_bump_pipeline,
        convert_label='升级并提交 Git',
        result_label='执行结果',
    ),
    dict(
        tab='项目搜索',
        group='效率与自检',
        icon='search',
        title='项目工程搜索',
        subtitle='快速搜索配置目录下的 Android 游戏工程。支持游戏名称、包名与目录名实时匹配，提供一键打开工程目录、一键复制路径，支持配置多个扫描目录。',
        pipeline=project_search_pipeline,
    ),
    dict(
        tab='环境自检',
        group='效率与自检',
        icon='shield_check',
        title='环境自检',
        subtitle='检查 JDK、Android SDK、Gradle 包装器、模板与资源是否就绪。'
                 '换机器时先改 paths_config.py 第 2 组，再点「重新检测」。',
        pipeline=env_check_pipeline,
    ),
]

CLI = {'ov': ov_pipeline, 'mi': mi_pipeline, 'dkj': dkj_pipeline,
       'packer': packer_pipeline, 'google': google_sign_pipeline,
       'game': game_project_pipeline, 'game_batch': batch_game_project_pipeline,
       'version': version_bump_pipeline,
       'search': project_search_pipeline, 'env': env_check_pipeline}


def run_gui(debug: bool = False, dev: bool = False):
    """开图形界面（pywebview + Edge WebView2 + React）。"""
    from .ui.web_host import run_web_gui

    run_web_gui(debug=debug, dev=dev)


__all__ = ['TOOLS', 'CLI', 'run_gui',
           'ov_pipeline', 'mi_pipeline', 'dkj_pipeline', 'ov_dkj_pipeline',
           'packer_pipeline', 'google_sign_pipeline', 'game_project_pipeline',
           'batch_game_project_pipeline',
           'project_search_pipeline',
           'version_bump_pipeline',
           'env_check_pipeline',
           'OV_SAMPLE_TEXT', 'MI_SAMPLE_TEXT', 'DKJ_SAMPLE_TEXT',
           'GOOGLE_SAMPLE_TEXT',
           'INPUT_PLACEHOLDER', 'MI_INPUT_PLACEHOLDER', 'DKJ_INPUT_PLACEHOLDER',
           'GOOGLE_INPUT_PLACEHOLDER']