# -*- coding: utf-8 -*-
"""app_tools 全部磁盘路径的集中配置。

以前这些路径散在各个模块里（``ov_ads.py`` 里写死 ``H:\\AdsurgeAd``、
``google_sign.py`` 里写死 ``H:\\Private-Google``、``game_project.py`` 里写死
``H:\\HaiWai\\Game-Templete-11``……），换一台机器要挨个文件去改，也说不清
某个目录到底配在哪。这里把它们全部收拢到一处。

分组说明
--------
1. 仓库自身位置   —— 由本文件位置自动推导，**一般不用改**
2. 外部绝对路径   —— **换机器主要改这一组**
3. 仓库内资源     —— 随仓库走，自动推导
4. Google 签名相关
5. Android 工程内部结构 —— 目标工程里的相对路径片段
6. 打包机模板内部 —— templates/packer_template/ 里的相对路径
7. 文件名与后缀
8. 模板拷贝规则   —— 拷贝模板工程时哪些东西要跳过

怎么用
------
在业务模块里 ``from .paths_config import XXX`` 即可。凡是**跟着仓库走**的
路径都不要在别处再硬编码一遍字符串；凡是**跟着机器走**的路径只改本文件。

约定
----
* 第 1、3、5、6、7、8 组里的东西不要改（改了代码就跑不起来了）。
* 第 2 组是你换机器时唯一需要动的地方。
* 本文件只放路径，不放业务常量（广告 group id、密码之类不归这里管）。

换机器 checklist
----------------
1. 改下面第 2 组里的路径（SDK / 工程 / 广告 / 签名）
2. 打开工具里的「环境自检」页签，看还有哪些红叉
3. 红色项按提示改，或把对应工具装上
"""

import os

# ---------------------------------------------------------------------------
# 1. 仓库自身位置（自动推导，一般不用改）
# ---------------------------------------------------------------------------

# app_tools 包所在目录，即本文件所在的目录
APP_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))

# 仓库根目录（ov_haiwai），即 app_tools 的上一级。
# 仓库根下放着 jks/、cordovaJS/ 这些公共资源。
PROJECT_ROOT = os.path.dirname(APP_TOOLS_DIR)

# BASE_DIR 是历史上的叫法，等同 PROJECT_ROOT，保留是为了各模块少改一行
BASE_DIR = PROJECT_ROOT

# 快速拷贝文件：点击顶栏 PRO / MI 按钮即可将其中的内容快速复制到剪贴板
QUICK_COPY_FILE = os.path.join(APP_TOOLS_DIR, "quick_copy.txt")
QUICK_COPY_MI_FILE = os.path.join(APP_TOOLS_DIR, "quick_copy_mi.txt")


# ---------------------------------------------------------------------------
# 2. 外部绝对路径（换机器主要改这一组）
# ---------------------------------------------------------------------------

# 海外游戏工程根目录：新白包工程默认建在这里，项目搜索默认也从这里扫。
GAME_ROOT_DIR = r"G:\User\overseasOV\games"

# GAME_ROOT_DIR 所在盘的根目录（如 H:\），选目录对话框的起始位置
GAME_ROOT_DRIVE = os.path.splitdrive(GAME_ROOT_DIR)[0] + os.sep

# 白包工程模板（拷贝源）。新建工程 = 把这个模板整份复制到 GAME_ROOT_DIR 下。
GAME_TEMPLATE_DIR = r"G:\User\overseasOV\Game-Templete-11"

# 游戏中文资源压缩包目录（创建白包工程解压 game 目录用，可在界面中修改或切换日期）
GAME_ASSET_DIR = r"\\192.168.3.104\ydwxgames\7、小游戏制作\MiniWeb\英化"

# H5 工程根目录（双目录回退：GAME_ASSET_DIR 未命中时按项目名匹配子工程 app/src/main/assets/game）
H5_PROJECT_ROOT_DIR = r"\\192.168.3.104\ydwxapks\H5工程"

# 游戏图标素材根目录（按项目名称子目录查找 Icon.jpg / Icon.png，可在界面中修改）
GAME_ICON_ROOT_DIR = r"\\192.168.3.104\ydwxgames\4、海外应用业务\#OV海外\上架素材"

# Adsurge 广告配置 csv 目录：按包名找同名文件 <包名>.csv
AD_CSV_DIR = r"G:\User\overseasOV\AdsurgeAd"

# Google 加密公钥目录：放 Google 发来的 <包名>.pem 和 pepk.jar，
# 导出的加密私钥 zip 也落在这里（zip 子目录）。
GOOGLE_KEY_DIR = r"G:\User\overseasOV\Private-Google"

# ---------------------------------------------------------------------------
# 构建环境（换机器时同样要改）
# ---------------------------------------------------------------------------

# Android SDK 根目录：编译 Android 工程必需。
# 留空字符串 = 回退到系统环境变量 ANDROID_HOME / ANDROID_SDK_ROOT。
# 模板工程里的 local.properties 就是按这里生成的，别人机器上不用再手改。
ANDROID_SDK_DIR = r"C:\Users\Administrator\AppData\Local\Android\Sdk"

# Android Studio 启动程序路径（支持具体 studio64.exe 或其 bin 目录；留空时自动从注册表/默认路径探测）
ANDROID_STUDIO_EXE = r"F:\Android\Android Studio\bin\studio64.exe"

# JDK 根目录（要 JDK 17+，AGP 8.7 的硬性要求）。
# 留空字符串 = 用系统环境变量 JAVA_HOME，再没有就用 PATH 上的 java。
# 如果你装了多个 JDK 而 JAVA_HOME 指向的是旧的 11，这里填具体路径即可。
JAVA_HOME_DIR = ""

# Gradle 用户主目录（放发行包和依赖缓存）。
# 留空字符串 = 用系统环境变量 GRADLE_USER_HOME，再没有就用默认的 %USERPROFILE%\.gradle。
# 换机器后第一次跑会自动下载 Gradle 发行包（约 130MB），需要能连 services.gradle.org。
GRADLE_USER_HOME_DIR = ""

# 私有 Maven 仓库（AppicAd 等内部 SDK 的唯一来源），打包机工程编译时必须能访问。
# 对方不在同一内网 / 没挂 VPN 的话，打包机流程会编译失败。
PRIVATE_MAVEN_HOST = "36.112.101.106"
PRIVATE_MAVEN_PORT = 8081


# ---------------------------------------------------------------------------
# 3. 仓库内资源（随仓库走，自动推导）
# ---------------------------------------------------------------------------

# JKS 签名文件目录：仓库根下的 jks/，新生成的白包签名会备份到这里
JKS_DIR = os.path.join(GAME_ROOT_DIR, "..", "jks")

# Cordova 桥接文件目录：仓库根下的 cordovaJS/，含 cordova.js 和 JSJava.js
CORDOVA_DIR = os.path.join(GAME_ROOT_DIR, "..", "cordovaJS")

# 打包机工程模板目录：app_tools/templates/packer_template/
PACKER_TEMPLATE_DIR = os.path.join(APP_TOOLS_DIR, "templates", "packer_template")

# 小米「策略配置模板」json：界面里可编辑，改完「保存模板」就写回这个文件
MI_STRATEGY_TEMPLATE_FILE = os.path.join(APP_TOOLS_DIR, "strategy_template.json")

# 项目搜索的路径持久化文件：界面里配置的多个扫描目录存在这里
PROJECT_SEARCH_CONFIG_FILE = os.path.join(APP_TOOLS_DIR, "project_search_paths.json")


# ---------------------------------------------------------------------------
# 4. Google 签名相关
# ---------------------------------------------------------------------------

# Google 的 pepk 工具，签名导出时通过 `java -jar` 调用
PEPK_JAR = os.path.join(GOOGLE_KEY_DIR, "pepk.jar")

# 加密私钥 zip 的输出子目录（在 GOOGLE_KEY_DIR 下）
GOOGLE_KEY_ZIP_SUBDIR = "zip"


# ---------------------------------------------------------------------------
# 5. Android 工程内部结构（相对目标工程根目录的路径片段）
# ---------------------------------------------------------------------------

ANDROID_APP_DIR = "app"
ANDROID_APP_BUILD_GRADLE_KTS = os.path.join("app", "build.gradle.kts")
ANDROID_APP_BUILD_GRADLE = os.path.join("app", "build.gradle")
ANDROID_ROOT_BUILD_GRADLE_KTS = "build.gradle.kts"
ANDROID_SETTINGS_GRADLE_KTS = "settings.gradle.kts"
ANDROID_APP_MANIFEST = os.path.join("app", "src", "main", "AndroidManifest.xml")
ANDROID_APP_STRINGS_XML = os.path.join("app", "src", "main", "res", "values", "strings.xml")
ANDROID_APP_RES_DIR = os.path.join("app", "src", "main", "res")
ANDROID_APP_RES_VALUES_DIR = os.path.join("app", "src", "main", "res", "values")
ANDROID_APP_JAVA_DIR = os.path.join("app", "src", "main", "java")
ANDROID_APP_KOTLIN_DIR = os.path.join("app", "src", "main", "kotlin")
ANDROID_APP_ASSETS_GAME_DIR = os.path.join("app", "src", "main", "assets", "game")
ANDROID_APP_LIBS_DIR = os.path.join("app", "libs")

# 单模块工程（没有 app/ 这一层）的 strings.xml 位置
ANDROID_MODULE_STRINGS_XML = os.path.join("src", "main", "res", "values", "strings.xml")

# Gradle 包装器脚本
GRADLEW_BAT = "gradlew.bat"
GRADLEW = "gradlew"

# local.properties：Gradle 靠它知道 Android SDK 在哪。由 build_env 按
# ANDROID_SDK_DIR 生成，不要从模板里原样拷贝（那是别人机器的路径）。
ANDROID_LOCAL_PROPERTIES = "local.properties"

# Gradle 版本目录（libs.versions.toml）。打包机流程靠它解析 alias(libs.plugins.*)，
# 目标工程里必须自带，模板不提供。
ANDROID_GRADLE_CATALOG = os.path.join("gradle", "libs.versions.toml")

# Gradle 包装器目录（gradle-wrapper.jar / gradle-wrapper.properties 在里面）
ANDROID_GRADLE_WRAPPER_DIR = "gradle"


# ---------------------------------------------------------------------------
# 6. 打包机模板内部（templates/packer_template/ 里的相对路径）
# ---------------------------------------------------------------------------

TPL_BUILD_GRADLE_KTS = "build.gradle.kts"
TPL_LIBS = "libs"
TPL_JAVA = "Java"
TPL_MANIFEST = "AndroidManifest.xml"
TPL_ASSETS = "assets"
TPL_PROJECT_GRADLE_DIR = "ProjectGradle"
TPL_PROJECT_GRADLE_KTS = os.path.join("ProjectGradle", "build.gradle.kts")
TPL_SETTINGS_GRADLE_KTS = "settings.gradle.kts"
TPL_RES_STRINGS_XML = os.path.join("res", "values", "strings.xml")


# ---------------------------------------------------------------------------
# 7. 文件名与后缀
# ---------------------------------------------------------------------------

# Cordova 桥接文件
CORDOVA_JS_FILE = "cordova.js"
JSJAVA_JS_FILE = "JSJava.js"
INDEX_HTML_FILE = "index.html"

# Adsurge 广告位 csv：<包名>.csv
AD_CSV_SUFFIX = ".csv"

# Google 加密公钥：<包名>.pem
GOOGLE_PEM_SUFFIX = ".pem"

# Google 导出的加密私钥：<包名>.zip
GOOGLE_ZIP_SUFFIX = ".zip"


# ---------------------------------------------------------------------------
# 8. 模板拷贝规则
# ---------------------------------------------------------------------------

# 拷贝白包工程模板时跳过的内容。
# 这些东西要么是别的机器留下的（local.properties 里的 sdk.dir、.gradle 缓存里的
# 绝对路径），要么是上次构建的残留（build/）。带上会让新工程直接构建失败，
# 所以一律跳过，由 build_env 按当前机器重新生成。
TEMPLATE_COPY_IGNORE = (
    'local.properties',   # 含别人机器的 sdk.dir
    '.gradle',            # 缓存里全是绝对路径
    'build',              # 上次的构建产物
    '.idea',              # 别人的 IDE 配置
    '.cxx',
    'captures',
    'output',
    '*.iml',
)
