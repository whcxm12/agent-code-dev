# 首版开发自测

规格基线为 [Issue #1 v1.1](https://github.com/whcxm12/agent-code-dev/issues/1) 和 [Issue #3 v1.1](https://github.com/whcxm12/agent-code-dev/issues/3)。自动化证据位于 [`tests/test_acceptance.py`](../tests/test_acceptance.py)，从交付 SHA 检出后运行 `python -m unittest discover -s tests -v`。Windows 上 Python 3.14.0rc3、Git 2.23.0.windows.1、gh 2.106.0 的开发自测共 12 项通过。Git 传输场景在 Windows 沙箱外执行。

## Issue #1 的八个场景

| # | 场景 | 开发自测结果和证据 | 独立验收待验证项 |
| --- | --- | --- | --- |
| 1 | 四个入口与单工具起步 | `test_four_entry_profiles_three_delivery_goals` 用四个工具 ID 分别初始化隔离目录。每个配置只启用一个工具，轮流完成所选流程的分配与结束记录。 | 四个真实工具各自从空项目发起并完成单工具流程。 |
| 2 | 网页、本地小工具、Skill | 同一测试检查三类目标的默认环节、开发／验证／交付配置、默认工具和不同结束条件。 | 在四个真实工具中核查所选命令和实际结束条件。 |
| 3 | 本机到云端人工交接 | `test_separate_receiver_cannot_confirm_until_sync` 在第二个 Git 工作目录先提供任务记录，读取 SHA 失败且为待同步。获取 Git 提交后，以原编号写回读取、接手和审核结论。`test_exact_version_handoff_requires_receiver` 检查接手前置条件。 | 云端 OpenClaw 仅凭指引实际接手与写回，Markdown 跨执行端同步。 |
| 4 | 自动派发与生产发布 | `test_approval_scope_and_replay` 用测试适配器验证普通派发、人工接手后的发布、直接派发发布三个模式。三次各自执行前适配器调用增量为 0，一次批准后各增 1，重放不再调用。直接部署断言任务、版本、工具、目的、环境和动作。 | 真实工具派发、可审计的测试部署和仅人工入口。 |
| 5 | 同一工具跨环节 | `test_requirement_change_and_both_review_sessions` 同工具按原会话和新会话接手两个版本，各自有独立审核结论。 | 真实工具的同会话与新会话切换。 |
| 6 | 需求变更与验收返工 | 上述测试保留 V1 审核结论并标记 V2 待复审及影响。`test_original_developer_and_reviewer_receive_rework` 记录 Codex V1、Zoo 的失败项和复现条件。改默认后仍退 Codex，Zoo 对 V2 复验，两个版本的结论并存。 | 真实开发和验收工具实际收到退回及复验任务。 |
| 7 | 开发中增减工具 | `test_add_transfer_retire_and_keep_other_work` 检查读写、新默认、两个在办任务只转一个、停用和历史作者。`test_read_only_probe_and_retirement_transfer_bind_latest_version` 验证只读回报、过期版本拒绝、持久化停用决定和最新版本转交。 | 真实工具增减、按目标的写回验证和会话交接。 |
| 8 | 重复运行 | `test_repeat_apply_updates_only_requested_release_configuration` 只新增发布工具并更新发布默认。记录配置差异，开发、验收分工和已有任务逐项相等。 | 已有项目在真实工具中的配置交互。 |

## Issue #3 的四个场景

| # | 场景 | 开发自测结果和证据 | 独立验收待验证项 |
| --- | --- | --- | --- |
| 1 | 新工具首次接手 | 自动化测试验证入口、子 Skill 与相对模板解析以及 `code-review` 的无并行子代理分支。真实上游只做了读取，证据见下。 | 四个干净工具新会话各自实际执行三段 Skill 和读取模板，观察安装、注册、能力与接手选项。 |
| 2 | 云端获取与复用 | `test_pinned_skill_cache_recovery_and_dependency` 在空缓存及来源不可达时返回待验证和恢复说明，恢复后固定原 SHA。同一缓存给第二个工具 ID 复用。真实上游先获取、后复用，也读通了本机已有克隆。 | OpenClaw 实际取得，另一工具实际复用，云端失败和恢复。 |
| 3 | 中央库更新 | 同一测试建立两个项目，固定同一旧提交。更新夹具源后只批准一个项目升级，两个项目分别实际解析到新旧提交。 | 真实中央库选择及本机、云端执行结果。 |
| 4 | 项目初始化 | `test_one_approval_and_markdown_reuse`、`test_four_entry_profiles_three_delivery_goals` 检查配置批准前无写入，只成功应用一次初始化，后续 `inspect` 与项目版 setup 直接返回持久化设置。`test_repeat_apply_updates_only_requested_release_configuration` 检查后续批准未改变初始化计数。 | 真实工具首次交互、后续接入工具读取已存设置、云端 `gh` 及实际 Issue 写回。 |

### 工具专属安装与注册计数

下表的夹具计数覆盖本项目命令执行期间。真实四工具端到端计数需要以干净工具环境和首次实际调用为起止点。

| 工具 | 夹具安装／注册 | 从未预装到首次实际调用的安装／注册次数 | 实际 Skill 调用 |
| --- | --- | --- | --- |
| Codex 桌面版 | 0／0 | 待验证／待验证 | 当前开发端有上游 Skill，不能用作干净环境。固定提交的命令读取已验证。 |
| Kimi Code | 0／0 | 待验证／待验证 | 待验证，实测中的 `kimi` 是命令工具 ID。 |
| VS Code + Zoo Code | 0／0 | 待验证／待验证 | 待验证，实测中的 `zoo` 是命令工具 ID。 |
| 云端 OpenClaw | 0／0 | 待验证／待验证 | 待验证，实测中的 `openclaw` 是命令工具 ID。 |

### 初始化交互计数

| 运行范围 | 信息澄清 | 首次批准应用配置 | 后续对已有设置重复询问 | 后续对已有设置重复确认 |
| --- | --- | --- | --- | --- |
| 输入完整的命令夹具 | 0 | 1 | 0 | 0 |
| 四个真实工具会话 | 待验证 | 待验证 | 待验证 | 待验证 |

### 真实 GitHub 与上游读取

用临时项目通过 HTTPS 获取 `whcxm12/mattpocockr-s-skill` 的 `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777`。空缓存 `fetched` 1 次，其后 `reused` 3 次，显式复用本机克隆 `existing-checkout` 1 次。命令返回内容的 SHA-256 证据如下。

| 读取项 | SHA-256 |
| --- | --- |
| `grill-with-docs/SKILL.md` | `7de372c13488f1ee96cc11cd8907b56b6809cc93eef776eeddd37de6b6cbe3fe` |
| `grilling/SKILL.md` | `a146842ed93ca43d833550fa9adf02e58cb63c83fea9d4b4522995b82242d4e2` |
| `domain-modeling/ADR-FORMAT.md` | `944c92aa790e8fbdc9199640b170979abb8a34ba8d0fe18c2a01a63bce140ca0` |

`task 3` 通过真实 GitHub 查询读到 Issue #3 的结论位置。`github-check 1` 读到 Issue #1 未锁定、本机 CLI 仓库权限为 `ADMIN`、缺失标签为 `[]`。`code-review --parallel-agents no` 返回“能力受限”，指出并行子代理缺失。实际工具 Skill 调用、云端和 GitHub 写回保持待验证。
