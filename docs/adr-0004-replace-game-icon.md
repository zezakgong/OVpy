# ADR-0004: 在「创建白包工程」内增加单工程与批量替换 Icon 功能

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-24

## 背景 (Context)

日常制作白包工程时，美术常晚于工程搭建完成提供最终游戏图标。为了让工程侧不阻塞等待美术，先使用模板默认图标创建白包工程，待美术交付图标后再补替换进已有工程，需要一个低摩擦、防误操作且支持单个与批量的「替换图标」能力。

仓库已具备：
- `game_project.generate_and_replace_icons()`（基于 Pillow 生成 6 档 `mipmap-*` PNG）
- `game_project.find_project_icon_file()`（按 `<图标素材目录>/<项目名>/` 自动匹配 `Icon.png` / `Icon.jpg`）
- `project_search.scan_projects()` / `search_projects()`（跨目录检索已有 Android 工程）

## 决策 (Decision)

1. **UI 入口置于「创建白包工程」页顶部 Segmented 切换**
   - 顶栏提供 **`创建白包`** | **`替换图标`** 两个模式，不增加左侧导航栏条目。
2. **同时支持「单个替换」与「批量补图」**
   - **单个替换**：支持按游戏名/包名/目录名搜索已有工程（或浏览/粘贴工程路径），自动尝试匹配 `<图标素材目录>/<项目名>/` 下的美术图标，也支持手动浏览/粘贴新图标路径；
   - **批量补图**：复用「图标素材目录」，一键扫描已有工程并与图标目录做自动匹配，展示勾选列表（含项目名、包名、旧图标缩略图 → 新图标缩略图、匹配状态），支持勾选后一键批量替换并容错继续。
3. **自动探测目标图标文件名（默认 `icon.png`）**
   - 解析目标工程 `app/src/main/AndroidManifest.xml` 中 `<application ... android:icon="@mipmap/xxx">`，自动确定输出文件名 `<xxx>.png`；未命中或解析失败时回退为 `icon.png`。
4. **防呆对比预览与无副作用原地覆盖**
   - 替换前并排展示 **当前旧图标 → 新美术图标** 缩略图预览（使用 96×96 WebP 缩略图接口，避免大图 IPC 拖慢）；
   - 替换仅覆盖 `app/src/main/res/mipmap-*/<icon_name>`，不自动备份、不自动执行 `git commit`；
   - 完成后给出 Toast 提示、执行摘要及「打开工程目录」「打开 res 目录」快捷按钮。

## 后果 (Consequences)

- **正面**：完全复用已有 `generate_and_replace_icons`、`find_project_icon_file` 与 `scan_projects`；工程创建与美术出图解耦；并排旧/新图预览大幅降低换错工程的风险。
- **权衡**：默认不自动备份旧图标，若需回滚需通过 Git 或重新生成；仅覆盖 `mipmap-*/<icon_name>` PNG（不处理 adaptive icon XML 矢量层）。
