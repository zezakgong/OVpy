# ADR-0007: 打包机模板页改为顶部单路径工具栏 + 全宽日志区

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-25

## 背景 (Context)

「打包机工程模板」（`packer`）此前复用了通用的 `PipelinePage` 左右双栏布局，左侧整块 `col-span-5` 多行文本框仅用于输入一个 Android 工程根目录路径，空间利用率低且缺少目录选择与实时工程校验。同模块的「版本号升级」（`VersionBumpPage`）已采用更合理的顶部单行输入栏 + 下方全宽输出区。

## 决策 (Decision)

1. **拆分独立页面组件 `PackerPage.tsx`**
   - 仅改造 `packer` 页签；`ov`、`mi`、`google` 仍需多行参数粘贴，继续复用 `PipelinePage`。
2. **顶部单行路径工具栏**
   - 使用 `<ClearableInput>`（带 `×` 清除按钮），支持 **回车直接执行**，移除多余的「载入示例」按钮，改由 placeholder 提示路径格式；
   - 提供 **「浏览」** 目录选择按钮、**「运行打包模板」** 主按钮与 **「打开 Android Studio」** 快捷按钮；
   - 通过 `WebBridge.check_packer_project()` 实时复用 `project_search` 与 `packer.detect_package()` / `packer.check_project_ready()`，**同时兼容游戏名称与工程绝对路径输入**；
   - 若匹配到多个同分工程，在输入栏下方弹出可点击的候选工程列表供用户选择，未消歧前禁用执行、`打开 Android Studio` 与 `提交 Git`；
   - `packer_pipeline()` 后端同样通过 `version_bump.resolve_project_dir()` 解析游戏名称，确保 CLI 与 WebUI 行为一致。
3. **下方全宽日志输出区**
   - 保留 `结果 / Gradle 日志 / 警告` 子标签与 `复制`、`保存`、`打开目录` 按钮，并在执行结果工具栏同步提供 **`AS`** 快捷按钮以直接用 Android Studio 打开目标工程。
4. **结果区手动「提交 Git」按钮与「推送远程」开关**
   - 结果区工具栏常显 **`推送远程`** 复选框（**默认开启**）与 **`提交 Git`** 按钮（紧邻 `复制 / 保存`；当前输入框无有效工程目录时禁用，填入已有工程目录后自动可用，避免误提交旧工程）；
   - 点击后直接执行 `git add -A && git commit -m "打包模板"`（无需二次确认弹窗，受 `.gitignore` 保护）；
   - 仅当开启 **`推送远程`** 时推送远端：若已配置 upstream 执行 `git push`，否则优先向 `origin`（若无则取首个已配置 remote）执行 `git push -u <remote> <当前分支>`；若无 remote 或推送失败，**保留已完成本地提交**并给出警告提示；
   - 若目标目录不是独立的 Git 仓库（含未建仓或位于上层 Git 仓库内的子目录）则报错中止（不自动 `git init`，防止误提交上层仓库）；若工作区无未提交改动则跳过 commit（开启推送时仍尝试推送）。
5. **横屏模式（`android:screenOrientation="landscape"`）**
   - 顶部工具栏提供 **`横屏`** 复选框（默认不勾选）；选择/匹配工程时若原工程 `AndroidManifest.xml` 的 `MAIN / LAUNCHER` `<activity>` 已是 `landscape`，自动回显勾选防止重跑覆盖丢失；
   - 勾选后运行打包模板时，在模板替换 `AndroidManifest.xml` 后精准向包含 `android.intent.action.MAIN` + `android.intent.category.LAUNCHER` 的 `<activity>` 写入或替换为 `android:screenOrientation="landscape"`；未找到启动 Activity 时记警告不中断流程；
   - 旁边提供 **`仅写入横屏`** 按钮，可不重跑打包模板与 Gradle 直接为当前工程补写该属性。

## 后果 (Consequences)

- **正面**：消除单路径输入的大片留白，日志阅读面积大幅提升；执行前即可发现缺失 `gradlew` 或版本目录等问题；执行前后均可一键打开 Android Studio。
- **权衡**：新增一个独立页面组件 `PackerPage.tsx`，但避免了向 `PipelinePage.tsx` 塞入过多单路径分支条件。
