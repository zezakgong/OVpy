# 术语表 (Glossary)

本文件记录 `app_tools`（海外应用工具台）在本次「UI 重构 + 白包工程批量创建」中统一使用的核心领域术语，避免代码、界面与文档之间出现歧义。

| 术语 | 英文 / 代码标识 | 定义 |
| --- | --- | --- |
| **白包工程** | White-label / Game Project (`game_project`) | 从 `GAME_TEMPLATE_DIR` 拷贝并初始化后的 Android 游戏工程，包含包名重构、随机 `classPrefixName`、专属 JKS 签名、6 档图标替换、Cordova 注入、`:app:renameClass` 类名混淆以及可选资源解压。 |
| **批量创建工作台** | Batch Workbench (`BatchGamePage`) | 集共用配置、多行文本快速粘贴、单条加入队列、实时预校验预览、串行执行调度与分项日志检查于一体的「创建白包工程」页面。 |
| **批任务项** | Batch Item (`item`) | 批量队列中的单个工程创建请求，包含 `game_name`、`game_package`、`game_cn_name`（可选）、`game_icon`（可选覆盖或自动匹配），以及校验/执行状态。 |
| **共用配置** | Shared Settings | 作用于整批所有任务项的默认参数：`game_asset_dir`（游戏资源目录）和 `game_icon_dir`（图标素材根目录）。 |
| **预校验** | Pre-flight Validation | 在启动批量执行前对每个任务项做的静态检查：项目名非空、包名格式合法、目标工程目录不冲突、批内包名/目录名不重复、图标自动匹配状态。 |
| **串行排队执行** | Sequential Queue Execution | 后台工作线程严格按顺序逐个调用 `create_game_project`，避免多个 Gradle `:app:renameClass` 进程争抢内存、CPU 与缓存锁；单项失败不中断后续任务。 |
| **主题模式** | Theme Mode (`light` / `dark`) | 界面的浅色（Light）与深色（Dark）两套设计变量与 Tailwind 主题类，灵感来自 Antigravity Tools，支持运行期实时切换并本地记住偏好。 |
| **导航分组** | Nav Group | 左侧侧边栏对 9 个工具页签的业务分类：`广告配置`、`工程构建`、`效率与自检`。 |
| **快捷拷贝徽章** | Quick Copy Badges (`PRO` / `MI`) | 侧边栏保留的快捷按钮：左键复制 `quick_copy.txt` / `quick_copy_mi.txt` 内容到剪贴板，右键打开编辑或所在目录。 |
| **WebView 桌面壳** | Desktop Shell (`pywebview` + WebView2) | 承载前端构建产物 `app_tools/web_dist/` 的原生桌面窗口，直接调用本机 Python 后端模块。 |
| **Python Bridge** | Bridge API (`ui/web_bridge.py`) | 前端 React 通过 `window.pywebview.api` 调用 Python 后端的统一接口层，同时通过 `window.__ovBridgeEvent` 接收后台线程实时进度推送。 |
| **前端静态产物** | Web Dist (`app_tools/web_dist/`) | 由 `app_tools/web/` 经 Vite 构建生成的静态资源目录，桌面启动时直接加载，无需运行开发服务器。 |
| **补换图标 / 替换图标** | Icon Replacement (`replace_project_icon`) | 针对已创建的白包工程，自动探测 `AndroidManifest.xml` 中的图标资源名（默认 `icon.png`），将美术后续交付的源图标缩放生成 6 档 `mipmap-*` PNG 并原地覆盖，支持单个与批量模式。 |
| **TopOn 广告必填三件套** | TopOn Ad Params (`topon_app_id`, `topon_app_key`, `reward_placement_id`) | 创建白包工程时必须录入的 3 个参数，在 `:app:renameClass` 之前分别写入 `MyApp.java` 的 `TUSDK.init` 与 `ReeardAd.java` 的 `PLACEMENT_ID`。 |
| **自动 Git 初始化** | Auto Git Init (`init_local_git`) | 白包工程生成完毕后自动执行本地 `git init -b master`、`git add .`、`git commit -m "白包工程"` 并绑定 `origin`；线上仓库由用户手动创建并推送。 |
| **H5 工程回退目录** | H5 Project Fallback (`H5_PROJECT_ROOT_DIR`) | `GAME_ASSET_DIR` 未命中时自动回退检索 `\\192.168.3.104\ydwxapks\H5工程` 下的子工程 `app/src/main/assets/game`（支持空格/`_` 归一化与 `cordova-ad-bridge.js` 的 `AdPlugin` 类名替换）。 |
| **A面广告配置** | A-side Ad Config (`AADConfig`) | 「海外 OV 广告配置」新增的独立结果页签，输出不带最外层 `{}` 的 `"AADConfig": { ... }` 片段，汇聚 TopOn/Pangle 横幅与原生横幅 ID 数组（缺省为空数组 `[]`）。 |

