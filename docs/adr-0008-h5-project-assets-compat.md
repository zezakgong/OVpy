# ADR-0008: 创建白包工程兼容 H5 工程资源目录（双目录回退与 AdPlugin 适配）

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-28

## 背景 (Context)

除了传统的 `G:\GameAsset\<日期>\<中文名>.zip` 资源包外，部分游戏的资源位于共享目录 `\\192.168.3.104\ydwxapks\H5工程` 下的 Android H5 子工程中（如 `Heroes Tower` 对应目录 `Heroes_Tower`，游戏资源在 `app\src\main\assets\game`）。

实测抽查该目录下近期 8 个工程（含 `Heroes_Tower`），发现：
- 子目录命名存在多种分隔符差异（如 `Heroes_Tower`、`Arrow_Escape__Puzzle`、`Flames_&_Fortune`、`cubes-2048-io`）；
- `app\src\main\assets\game` 内已自带 `cordova.js`、`cordova-ad-bridge.js` 与 `index.html`，且没有 `window.platform`；
- `cordova-ad-bridge.js` 中硬编码了 `'AdPlugin'`，而白包工程的激励插件类名带随机前缀（如 `AajzcAdPlugin`），直接拷贝会导致激励视频无法调起原生插件。

## 决策 (Decision)

1. **双目录回退配置（`paths_config.py`）**
   - 保持 `GAME_ASSET_DIR`（`G:\GameAsset\2026-12-21`）为默认主目录；
   - 新增 `H5_PROJECT_ROOT_DIR = r"\\192.168.3.104\ydwxapks\H5工程"` 作为回退目录。
2. **解析顺序与命名归一化**
   - 主目录优先：先按 `game_cn_name`，未填或未命中再按 `game_name` 查找 `.zip/.rar/.7z` 压缩包或同名目录；
   - 主目录未命中时自动回退 `H5_PROJECT_ROOT_DIR`，按 `game_name`（及可选 `game_cn_name`）匹配子目录；
   - 目录匹配采用 `_find_matching_subdir()`：精确 → 忽略大小写 → 空格/下划线/横线/冒号归一化（`Heroes Tower` ↔ `Heroes_Tower`、`Arrow_Escape__Puzzle`）→ 纯字母数字回退；
   - 命中目录若含 `app\src\main\assets\game`，直接定位到该目录拷贝；
   - `find_project_icon_file()` 复用同一套目录匹配辅助函数，兼容 `Heroes_Tower` ↔ `Heroes Tower`。
3. **`cordova.js` 与 `cordova-ad-bridge.js` 处理**
   - 源 `assets/game` 已自带非空 `cordova.js` 时**直接保留**，不再用仓库 `cordovaJS/cordova.js` 覆盖；仅在缺失时补充；
   - 检测到源 `assets/game` 包含 `cordova-ad-bridge.js` 时：**保留源 `index.html`（不额外注入 `window.platform`）**，仅将 `cordova-ad-bridge.js`（及 `index.html` 中若存在的）`AdPlugin` 字面量替换为当前白包随机生成的 `<Prefix>AdPlugin`；
   - 不包含 `cordova-ad-bridge.js` 时沿用原有的 `window.platform` 注入逻辑。
4. **告警规则**
   - 若用户明确填写了 `game_cn_name` 且主目录与回退目录均未命中，仍记警告提示；
   - 若 `game_cn_name` 留空且回退目录也未命中，保持静默跳过（不误报警告）。
5. **横屏模式与 `#rotdevice` 白屏自动防呆**
   - 排查 `HeroesTower` 启动白屏原因：源工程清单缺少 `android:screenOrientation="landscape"`，其 `index.html` 在竖屏下会隐藏 `#content` 并显示背景图已移除的纯白 `#rotdevice` 遮罩（`background: #ffffff`）；
   - 「创建白包工程」共用工具栏新增 **`横屏`** 复选框（默认不勾选）；
   - 资源拷贝完毕后，若手动勾选了 **`横屏`**，或 `detect_game_html_landscape()` 检测到 `assets/game/index.html` 含 `id="rotdevice"` / `<meta name="screen-orientation" content="landscape">`，自动调用 `packer.set_manifest_landscape()` 为启动 Activity 写入 `android:screenOrientation="landscape"`。

## 后果 (Consequences)

- **正面**：兼容旧压缩包目录与 `H5工程` 目录，无需手动改目录或手动解压；自动适配 `<Prefix>AdPlugin`，避免激励视频失效；`find_project_icon_file()` 一并支持命名差异。
- **权衡**：未填 `game_cn_name` 时也会快速扫描一次 `H5工程` 目录（若内网共享可达，459 个目录通常仅数十毫秒）；单元测试可通过传入 `fallback_asset_dir=""` 关闭回退扫描。
