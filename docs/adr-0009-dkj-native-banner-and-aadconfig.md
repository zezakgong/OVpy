# ADR-0009: 打包机本地 JSON 扩展原生横幅/内部插屏字段并新增「A面广告配置」页签

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-29

## 背景 (Context)

「海外 OV 广告配置」（`ov_dkj_pipeline`）同步输出 `广告配置 JSON` 与 `打包机本地 JSON`。新版打包机参数增加了 `topon` / `pangle` 两个渠道下的 **`原生横幅`** 与 **`内部插屏`**，且需要额外输出一段可直接粘贴的 `"AADConfig": { ... }` A 面广告配置片段。

## 决策 (Decision)

1. **扩展解析与扁平字段映射（`app_tools/dkj_ads.py`）**
   - `DKJ_AD_NAMES` 新增 `'原生横幅'`、`'内部插屏'`；
   - `dkj_build_json()` 新增/调整字段：
     - `pangleInter` ← `pangle_内部插屏`
     - `pangleBanner` ← `pangle_横幅`
     - `pangleNativeBanner` ← `pangle_原生横幅`
     - `adNativeBanner` ← `topon_原生横幅`
     - `adBanner` ← `topon_横幅`
     - `adInter` ← `topon_内部插屏`（不再写死空串）
     - `adReward` ← `topon_内部激励`
2. **新增独立结果页签 `A面广告配置`（`app_tools/ov_dkj.py`）**
   - 页签顺序：`广告配置 JSON` | `打包机本地 JSON` | `A面广告配置` | `各组取值` | `已识别字段` | `警告`；
   - 输出格式为**不带最外层 `{}` 的 JSON 片段**：`"AADConfig": { ... }`，方便直接粘贴进已有 JSON 配置文件；
   - 默认结构：`adInter`（`enabled: false`, `minSec: 60`, `maxSec: 180`）与 `adBanner`（`enabled: false`, `count: 1`, `refreshSec: 30`, `mode: "banner"`, `marginDp: [-1, -1, -1, -1]`）；
   - `toponBannerIds` / `toponNativeIds` / `pangleBannerIds` / `pangleNativeIds` 缺省时输出空数组 `[]`，不输出 `[""]`。
3. **范围边界**
   - 仅更新 `app_tools/dkj_ads.py` 与 `app_tools/ov_dkj.py`，不改动根目录历史脚本 `打包机广告参数配置2.py`。

## 后果 (Consequences)

- **正面**：一键同时拿到 OV 8 组 JSON、完整打包机本地扁平 JSON 与可直接粘贴的 `AADConfig` 片段；`ov_ads` 原有 8 组解析不受影响。
- **权衡**：`A面广告配置` 页签内容为 JSON 片段而非完整根对象（按用户粘贴场景选择），直接用于 `JSON.parse` 需外包 `{}`。
