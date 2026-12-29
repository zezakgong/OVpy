# ADR-0001: 采用纯 PySide6 仿 Antigravity Tools 风格重构全套 UI

- **状态**: 已取代 (Superseded by [ADR-0003](adr-0003-pywebview-react-modern-ui.md))
- **日期**: 2026-12-24
- **说明**: 旧版 PySide6 UI 文件与内嵌 Qt 页面类已于 2026-12-24 全部移除，图标缩放也已迁至 Pillow，`app_tools/` 现已零 PySide6 依赖。

## 背景 (Context)

`app_tools` 目前共有 9 个工具页签（海外 OV 广告配置、小米/打包机配置、策略配置模板、打包机模板、谷歌替换签名、创建白包工程、版本号升级、项目搜索、环境自检）。原 UI 集中在单体 [app.py](../ui/app.py)（约 1942 行）和 [style.py](../ui/style.py)，采用顶部水平胶囊页签栏。随着工具增多，存在以下问题：

1. 顶栏水平页签拥挤，扩展性差；
2. 缺乏统一的视觉层次、状态徽章、统计指标卡与深色模式；
3. 业务增强（如白包工程批量创建）难以在旧的上下双栏表单模型中优雅呈现。

用户希望界面焕新为类似 **Antigravity Tools (`Antigravity-Manager`)** 的现代桌面仪表盘风格（左侧分组侧边栏、大圆角卡片、简洁顶栏、状态徽章、深浅色切换），同时希望零风险复用现有环境与业务模块。

## 决策 (Decision)

1. **技术栈保持纯 PySide6，零新增第三方依赖**
   - 直接复用仓库 `.venv` 中已安装的 `PySide6` 与 `python -m app_tools` 启动入口；
   - 不引入 `pywebview` + 前端构建链或 `PySide6-Fluent-Widgets`，避免增加同事环境的安装/分发成本。
2. **引入 Antigravity Tools 风格的统一设计系统与外壳**
   - 新增主题模块（`ui/theme.py`）：集中定义 `light` / `dark` 两套色板（Surface / Card / Border / Text / Primary / Status 色阶），支持运行时一键切换并持久化偏好到 `ui_prefs.json`（本地缓存，无副作用）。
   - 新增纯代码矢量图标模块（`ui/svg_icons.py`）：使用 `QSvgRenderer` / `QPixmap` 按当前主题色动态渲染简洁线性图标（导航、主题开关、动作、状态），无外部图片资源依赖。
   - **主框架布局**：左侧可折叠/紧凑分组导航栏（品牌标识 + `广告配置` / `工程构建` / `效率与自检` 分组 + `PRO`/`MI` 快捷拷贝徽章 + 主题切换 + 快捷键提示） + 右侧平滑工作区（统一页面标题栏 + 内容区 + 现代底部状态栏）。
3. **模块化拆分 UI 代码**
   - 将原单体 `ui/app.py` 拆分为：
     - `ui/theme.py`：设计令牌、Light/Dark QSS、主题管理器与偏好持久化
     - `ui/svg_icons.py`：线性 SVG 图标库
     - `ui/widgets.py`：通用现代组件（`CodeEditor`、`MetricCard`、`StatusBadge`、`DropFileEdit`、`InlineDropBox`、`TaskProgressWidget`、`EmptyStateWidget`、`ModernSplitter`）
     - `ui/batch_game_page.py`：「创建白包工程」批量工作台
     - `ui/app.py`：主窗口外壳、通用工具页构建器与模板页构建器
4. **全 9 页签平滑迁移并适配深浅主题**
   - 保留现有全部 `pipeline`、快捷拷贝 (`PRO` / `MI`)、表单 `live_check`、图标自动查找、子模板页签与快捷键 `Ctrl+Enter`；
   - 同步为 `project_search.py` 和 `env_check.py` 的自定义页面增加 `apply_theme(theme)` 支持，消除硬编码浅色背景在深色模式下的撕裂感。

## 后果 (Consequences)

- **正面**：零新依赖、启动快、兼容现有 CLI 与 PyCharm 启动方式；视觉质感大幅提升且 9 个页面风格一致；模块边界清晰，便于后续维护。
- **权衡**：相比真正的 Web/Tauri 前端，Qt QSS 的微动效与复杂毛玻璃效果有限，但通过精细的色阶、圆角、留白、矢量图标和状态反馈已能稳定呈现现代仪表盘观感。
