# ADR-0003: 升级至主流现代桌面 UI 栈（pywebview + React + TypeScript + Tailwind CSS）

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-24
- **演进关系**: 完全取代 [ADR-0001](adr-0001-antigravity-style-pyside6-ui.md)；旧版 PySide6 UI 与相关引用已彻底移除，图标缩放迁移至 `Pillow`，`app_tools/` 达成零 `PySide6` 依赖。

## 背景 (Context)

虽然 ADR-0001 用纯 PySide6 复刻了 Antigravity Tools 的布局与双主题配色，但受限于 Qt QSS 体系，在微动效、圆角抗锯齿、现代组件生态（类 shadcn/ui 卡片、分段切换、弹窗、Toast、自适应栅格与滚动体验）以及长期维护效率上，仍与当下主流桌面工具体验存在差距。

本机环境已具备：
- **Node.js `v22.0.0`**（`npm` 可用）
- **Microsoft Edge WebView2 Runtime `146.0.3856.72`**（Windows 原生内置）
- 暂未安装 Rust / Cargo（因此 Tauri 需额外安装 Rustup + MSVC 构建链）

## 决策 (Decision)

1. **桌面壳采用 `pywebview`（Edge WebView2）**
   - 直接复用系统已安装的 WebView2，无 Electron 的大体积 Chromium 负担，也无需安装 Rust；
   - 原生桌面窗口直接挂载全部现有 Python 业务模块（零重写后端逻辑），并支持原生文件/目录选择对话框；
   - 在仓库 `.venv` 中安装 `pywebview`。
2. **前端采用 React + TypeScript + Vite + Tailwind CSS + Lucide Icons**
   - 遵循 **Antigravity Tools / shadcn/ui / Linear** 现代设计语言：可折叠/紧凑分组侧边栏、大圆角微阴影卡片、语义化状态徽章、流畅过渡动效、Toast 通知与完整的 **Light / Dark** 双主题；
   - 源码位于 `app_tools/web/`，生产构建静态产物输出到 `app_tools/web_dist/`。
3. **Python Bridge 架构（`app_tools/ui/web_bridge.py` + `web_host.py`）**
   - 通过 `pywebview` 的 `js_api` 暴露强结构化方法（执行 pipeline、批量白包队列启动/停止、异步图标匹配、项目搜索与路径管理、环境自检、策略模板读写、快捷拷贝 `PRO`/`MI`、原生文件/目录选择、打开文件夹/Android Studio）；
   - 耗时任务在后台线程运行，并通过 `window.evaluate_js("window.__ovBridgeEvent && window.__ovBridgeEvent(...)")` 实时向前端推送进度与单工程日志事件；
   - 默认 `python -m app_tools`（或双击 `app_tools/启动OVTools.bat` / PyCharm 右键 `app_tools/启动OVTools.py`）启动新 WebView2 桌面 UI；旧版 PySide6 UI 已彻底移除。
4. **全量迁移全部 9 个功能页**
   - 一次性迁入：海外 OV 广告配置、小米 / 打包机配置（含策略配置模板编辑子页）、打包机模板、谷歌替换签名、**创建白包工程（批量工作台）**、版本号升级（含实时目录匹配检测）、项目搜索（含多路径管理弹窗）、环境自检（含网络仓库检测）。

## 后果 (Consequences)

- **正面**：获得真正当下主流的桌面工具颜值、动效与开发体验；完整复用 Python 后端并达成零 `PySide6` 依赖；日常启动直接加载静态 `web_dist/`，无需常驻 dev server。
- **权衡**：修改前端代码后需执行一次 `npm run build` 更新 `app_tools/web_dist/`；分发给新机器时需确保 `.venv` 安装了 `pywebview`（Windows 10/11 通常已自带 WebView2）。
