# ADR-0005: 创建白包工程强制录入并替换 TopOn 广告参数

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-24

## 背景 (Context)

真实白包工程模板（`H:\HaiWai\Game-Templete-11`）中包含两处硬编码的 TopOn 占位参数：
- `MyApp.java`（L13）：`TUSDK.init(this, "", "");`
- `ReeardAd.java`（L21）：`public static final String PLACEMENT_ID = "00000";`

若创建白包工程时未注入真实参数，产出的工程会带有空的 AppID/AppKey 或占位广告位 `"00000"`，导致测试/出包异常。

## 决策 (Decision)

1. **逐工程独立必填 3 个 TopOn 参数**
   - `topon_app_id`（写入 `MyApp.java` 中 `TUSDK.init(this, ..., ...)` 第 2 参数）
   - `topon_app_key`（写入 `MyApp.java` 中 `TUSDK.init(this, ..., ...)` 第 3 参数）
   - `reward_placement_id`（写入 `ReeardAd.java` 中 `public static final String PLACEMENT_ID = "...";`）
   - 预校验与核心创建函数 `create_game_project()` 均强制要求三者非空，任一为空则拦截。
2. **执行时机放在 `:app:renameClass` 之前**
   - 在拷贝与包名重构后、执行 `:app:renameClass` 前完成正则替换；
   - 按 `MyApp.java` / `ReeardAd.java` 优先定位，若未命中则遍历 Java 源码按 `TUSDK.init(this, ...)` / `public static final String PLACEMENT_ID = ...` 特征匹配；
   - 任一目标语句缺失时**直接抛出 `RuntimeError` 中止该工程**，避免静默产出无效广告配置。
3. **录入体验：双列紧凑表单 + 批量粘贴 + 行内弹窗编辑 + 文案一键识别**
   - 左侧「单条添加」改为紧凑双列布局，一屏展示全部字段（含 3 个必填 TopOn 参数）；
   - 批量粘贴支持 `项目名称 | 应用包名 | 中文名 | TopOn AppID | TopOn AppKey | 激励广告位 | 图标(可选)`；
   - 队列每行提供「广告」编辑按钮（弹窗补填/修改 3 个 TopOn 参数并即时重校验）；
   - 单条表单与弹窗均支持「粘贴识别」，从常见文案中一次自动提取 **`应用包名`**（兼容 `包名：com.xxx`、Play 商店链接 `?id=com.xxx`、或独立包名行）与 TopOn 三件套（`应用ID / App Key / 外部激励 ID`）。

## 后果 (Consequences)

- **正面**：彻底杜绝空参数或 `"00000"` 占位符漏替出包；一键识别 TopOn 文案大幅减少复制粘贴操作；严格在 `:app:renameClass` 前替换，兼容类名混淆。
- **权衡**：调用 `create_game_project()` 时必须传入 3 个 TopOn 参数（旧的单测或 CLI 调用若未传入需显式指定或通过 `require_topon=False` 显式放行）。
