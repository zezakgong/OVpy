# ADR-0006: 创建白包工程仅初始化本地 Git 并绑定 origin

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-25

## 背景 (Context)

`H:\HaiWai` 下现有 367 个工程已形成统一的 Git 初始化约定：
- 默认分支：**`master`**
- 首次提交信息：**`白包工程`**
- 远程仓库 `origin`：`https://gitlab.leaping.games/ydwxoverseas/<工程目录名>.git`
- 模板工程 `H:\HaiWai\Game-Templete-11` 已自带完整的 Android `.gitignore`（无 `.git` 目录）

公司 GitLab 群组未开启 Push-to-create，且维护个人 Access Token 反而增加配置负担。最终决定：**线上仓库由用户手动创建，工具只负责把本地 Git 仓库完整初始化好并绑定 `origin`。**

## 决策 (Decision)

1. **在白包工程全部产物就绪后执行本地 Git 初始化**
   - 步骤：`git init -b master` → `git add .` → `git commit -m "白包工程"` →（若配置了仓库前缀）`git remote add origin <base>/<project_name>.git`；
   - 默认不自动建仓、不自动 `git push`。
2. **共用配置区保持极简**
   - 仅保留 `初始化 Git` 开关（默认开启）与 `Git 仓库前缀`（默认 `https://gitlab.leaping.games/ydwxoverseas/`，清空则仅本地提交不绑 `origin`）；
   - 移除 `GitLab Token` 与 `自动推送远程` 控件及相关代码，保持界面与代码干净。
3. **容错记为警告，不阻塞工程交付**
   - 若本地 Git 步骤失败，工程本体仍视为已创建成功，状态标记为 `warn`（`完成·警告`）并在日志中记录原因。

## 后果 (Consequences)

- **正面**：零 Token 管理负担、无推送失败红灯警告；创建完成即可在 GitLab 建好同名空仓后直接一键 Push（本地 `master` 分支、`.gitignore` 与 `origin` 地址均已就绪）。
