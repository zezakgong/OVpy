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
from .env_check import build_env_check_page, env_check_pipeline
from .game_project import game_project_pipeline
from .google_sign import google_sign_pipeline
from .honor_jks import honor_jks_pipeline
from .mi_ads import load_template, mi_pipeline, save_template
from .ov_ads import ov_pipeline
from .ov_dkj import ov_dkj_pipeline
from .packer import packer_pipeline
from .privacy_update import privacy_update_pipeline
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
    from .paths_config import GAME_ASSET_DIR, GAME_ICON_DIR
except ImportError:
    GAME_ASSET_DIR = r"\\192.168.3.104\ydwxgames\7、小游戏制作\MiniWeb\英化"
    GAME_ICON_DIR = r"\\192.168.3.104\ydwxgames\4、海外应用业务\#OV海外\上架素材"
from .project_search import build_project_search_page, project_search_pipeline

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

MI_SAMPLE_TEXT = """包名：com.xxx.yyy
链接：https://play.google.com/store/apps/details?id=com.xxx.yyy

topon
应用ID：hxxxxxxxxxxxxxx
App Key：axxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
插屏
ID：nxxxxxxxxxxxxxx
EPrice：300
激励
ID：nxxxxxxxxxxxxxx
横幅
ID：nxxxxxxxxxxxxxx
原生banner
原生4
ID：nxxxxxxxxxxxxxx
开屏
ID：nxxxxxxxxxxxxxx

AdMob
应用ID：ca-app-pub-xxxxxxxxxxxxxxxx~xxxxxxxxxx

appId:20742
隐私政策：https://...
用户政策：https://...
adjust:xxxxxxxxxxxx
域名：xxxxxx.xxx
账户：xxxx@xxx.xxx
end"""

MI_INPUT_PLACEHOLDER = (
    '在此粘贴打包机参数（包名 / 链接 / topon / AdMob / appId / 域名 / adjust …）\n'
    '广告位写法：广告名单独一行，下一行写「ID：xxx」，可选再写「EPrice：xxx」。\n'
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
            tab='项目搜索',
            title='项目工程搜索',
            subtitle='快速搜索配置目录下的 Android 游戏工程。支持游戏名称、包名与目录名实时匹配，提供一键打开工程目录、一键复制路径，支持配置多个扫描目录。',
            pipeline=project_search_pipeline,
            custom_page_builder=build_project_search_page,
        ),
        dict(
                tab='隐私模板更新',
                title='更新已套用模板的工程',
                subtitle='拉取当前分支远程更新后，同步隐私弹窗 Java 文件和模板字符串。',
                placeholder='请输入 Android 工程根目录',
                sample='',
                show_sample=False,
                fields=[
                    dict(id='project_dir', label='工程目录', type='dir', open_directory=True,
                         placeholder='选择 Android 工程根目录'),
                    dict(id='privacy_url', label='隐私协议', required=False,
                         placeholder='输入新链接，留空沿用工程中的隐私协议'),
                ],
                pipeline=privacy_update_pipeline,
                convert_label='拉取并更新',
                result_label='更新结果',
            ),
            dict(
                    tab='荣耀签名查询',
                    title='荣耀 JKS 签名信息查询',
                    subtitle=f'按应用包名读取 {JKS_DIR} 下的同名 JKS 文件，展示证书指纹等签名信息。',
                    placeholder='请输入应用包名，例如 com.example.game，也支持「包名：com.example.game」',
                    sample='com.example.game',
                    pipeline=honor_jks_pipeline,
                    convert_label='查询签名信息',
                    result_label='签名查询结果',
                ),
         dict(
                tab='创建白包工程',
                title='创建游戏白包工程',
                subtitle=(
                    '根据模板工程 ({tpl_dir}) 自动复制并初始化白包工程。'
                    '自动重构包名路径、全工程替换包名、随机生成 3-5 位首字母大写类名前缀 '
                    '(写入 build.gradle.kts 的 classPrefixName)、生成 2048 位 JKS 签名并备份至 jks/、'
                    '缩放生成并替换一套 Android 游戏图标（6档规格）、注入 Cordova 桥接文件，'
                    '并自动执行 Gradle 任务 :app:renameClass 完成类名混淆重命名。'
                ).format(tpl_dir=GAME_TEMPLATE_DIR),
                show_sample=False,
                fields=[
                    dict(
                        id='game_name',
                        label='项目名称',
                        placeholder='例如：Sudoku Master 或 贪吃蛇大作战',
                        sample='Sudoku Master',
                        hint='用于应用名称、工程根目录名及 strings.xml 中的 app_name',
                        required=True,
                    ),
                    dict(
                        id='game_package',
                        label='应用包名',
                        placeholder='例如：com.example.sudoku',
                        sample='com.example.sudoku',
                        hint='格式如 com.xxx.yyy，用于重构 Java 包结构、applicationId 及专属 JKS 命名',
                        required=True,
                    ),
                    dict(
                        id='app_id',
                        label='应用ID',
                        placeholder='请输入应用ID',
                        hint='【可选】与 App Key 同时填写，更新 PLACEMENT_ID 和广告 SDK 初始化参数',
                        required=False,
                    ),
                    dict(
                        id='app_key',
                        label='App Key',
                        placeholder='请输入 App Key',
                        hint='【可选】与应用ID同时填写',
                        required=False,
                    ),
                    dict(
                        id='game_cn_name',
                        label='游戏中文名称',
                        placeholder='例如：城市特工作战 或 动物茶餐厅',
                        sample='城市特工作战',
                        hint='【可选】填写中文名时解压对应资源包；留空时按项目名称从 H5 工程导入游戏资源',
                        required=False,
                    ),
                    dict(
                        id='game_asset_dir',
                        label='游戏资源目录',
                        type='dir',
                        default=GAME_ASSET_DIR,
                        placeholder=r'例如：G:\GameAsset\2026-11-16',
                        hint='【可选】存放游戏中文压缩包（.zip/.rar/.7z）的文件夹，可点击「浏览…」切换',
                        required=False,
                    ),
                    dict(
                        id='game_icon',
                        label='游戏图标',
                        type='dir',
                        default=GAME_ICON_DIR,
                        placeholder='请选择存放各项目图标文件夹的根目录',
                        hint='【可选】按目录和项目名称查找 Icon.png / Icon.jpg，也可直接向右侧拖入图片',
                        required=False,
                    ),
                ],
                pipeline=game_project_pipeline,
                convert_label='创建工程',
                result_label='工程结果',
            ),
            dict(
                    tab='打包机模板',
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
                    fields=[
                        dict(id='project_dir', label='工程目录', type='dir',
                             placeholder='选择 Android 工程根目录', sample=r'E:\path\to\AndroidProject'),
                        dict(id='privacy_url', label='隐私协议', required=False,
                             placeholder='输入隐私协议链接（可选）'),
                    ],
                    pipeline=packer_pipeline,
                    convert_label='运行',
                    result_label='日志输出',
                ),
    dict(
        tab='海外 OV 广告配置',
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
        title='小米 / 打包机参数配置',
        subtitle='粘贴打包机参数 → 输出基础参数 / 广告位 / 策略配置三份 JSON'
                 '（策略配置用「策略配置模板」那一页里的模板）',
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
                     '左边的「小米 / 打包机参数配置」转换时，会把这个模板的 '
                     'adIds.data 换成算出来的广告位数据，strategyConfig 原样保留。'
                     '在这里改完点「保存模板」，以后都按新模板出；'
                     '不保存也会直接用于本次转换。',
            load=load_template,
            save=save_template,
        ),
    ),
    
    
    dict(
        tab='谷歌替换签名',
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
        tab='环境自检',
        title='环境自检',
        subtitle='检查 JDK、Android SDK、Gradle 包装器、模板与资源是否就绪。'
                 '换机器时先改 paths_config.py 第 2 组，再点「重新检测」。',
        pipeline=env_check_pipeline,
        custom_page_builder=build_env_check_page,
    ),
]

CLI = {'ov': ov_pipeline, 'mi': mi_pipeline, 'dkj': dkj_pipeline,
       'packer': packer_pipeline, 'google': google_sign_pipeline,
       'game': game_project_pipeline, 'search': project_search_pipeline,
       'env': env_check_pipeline, 'honor': honor_jks_pipeline}


def run_gui():
    """开图形界面。"""
    from .ui.app import run

    run(TOOLS)


__all__ = ['TOOLS', 'CLI', 'run_gui',
           'ov_pipeline', 'mi_pipeline', 'dkj_pipeline', 'ov_dkj_pipeline',
           'packer_pipeline', 'google_sign_pipeline', 'game_project_pipeline',
           'project_search_pipeline', 'build_project_search_page',
           'env_check_pipeline', 'build_env_check_page',
           'OV_SAMPLE_TEXT', 'MI_SAMPLE_TEXT', 'DKJ_SAMPLE_TEXT',
           'GOOGLE_SAMPLE_TEXT',
           'INPUT_PLACEHOLDER', 'MI_INPUT_PLACEHOLDER', 'DKJ_INPUT_PLACEHOLDER',
           'GOOGLE_INPUT_PLACEHOLDER']
