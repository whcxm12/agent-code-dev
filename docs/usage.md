# 命令参考

以下的 `acd` 表示 `python /当前执行端的交付仓库/agent-code-dev.py --project /当前执行端的项目`。使用 UTF-8 JSON 文件传参。命令输出为 JSON，可保存方案和回执。指引中的项目位置在每个执行端解析为自己的项目目录。

## 项目配置

`acd inspect` 在首次运行识别常见约定；有配置时返回 `saved`。先读现有项目说明，尤其是采用非默认文档位置的项目。将确定的配置保存为 `choices.json`。

```json
{
  "project": "Demo",
  "location": "https://github.com/example/demo.git",
  "target": "local",
  "tools": {
    "codex": {"access": "检出项目并打开任务", "writes": true}
  },
  "commands": {"develop": "python -m app", "verify": "python -m unittest", "deliver": "提供通过验收的 Git 提交"},
  "prerequisites": [],
  "clarifications": []
}
```

- `target` 为 `web`、`local` 或 `skill`。可以明确提供 `workflow`、以环节为键的 `defaults` 及 `finish`。单工具默认承担全部建议环节，多工具时为每个环节填工具 ID 或 `null`。推荐的首批 ID 为 `codex`、`kimi`、`zoo`、`openclaw`。其他工具的 `access` 写明如何取得项目及进入接手会话。
- `tracker` 沿用已有约定，缺少约定时默认 `{"type":"markdown","path":".scratch"}`。GitHub 使用 `{"type":"github","repo":"owner/repo"}`。`labels` 可填五个上游角色到实际标签的映射，`domain` 可填项目相对 `glossary`、`adr` 路径。初始化写入缺少的 `docs/agents/` 说明和代理入口。已有文档与本次选择冲突时先澄清，协调已有文档后再生成方案。分类标签按项目配置复用。`github-check` 报告当前执行端所缺标签，取得对应项目授权后可按已批准的映射补齐。
- `shared` 可选 `source`、完整 `commit`、`directories`。默认是 [`whcxm12/mattpocockr-s-skill`](https://github.com/whcxm12/mattpocockr-s-skill) 的 `255351f0a1d3a3a1b6fcf87200c1110f5e8c5777`，启用 `skills/engineering` 和 `skills/productivity`。升级时提交仅包含 `shared.commit` 的变更方案。其他项目继续使用各自固定版本。

生成 `acd plan choices.json`，将输出完整保存为 `plan.json`，展示差异并取得用户明确批准。运行 `acd apply plan.json --approve <approval>`。批准码绑定显示内容和原配置，用户批准仍需由执行工具取得和记录。配置文件中的 `initialization_approvals` 记录首次应用，澄清单独记录。接入后用 `acd config`、`acd skill setup-matt-pocock-skills --tool <ID>` 读任务记录、标签和领域文档位置。

再次运行时，`choices.json` 只提交请求的字段。只增发布工具的示例为 `{"tools":{"openclaw":{"access":"云端检出已同步版本并从任务记录接手","writes":true}},"defaults":{"release":"openclaw"}}`，前提是已有 `release` 环节。

## 任务与交接

GitHub 用已有 Issue 的数字编号。Markdown 用任务名或任务相对路径，如 `feature/issues/01`。该 Markdown 文件保留原文和协作记录，或由 GitHub Issue 评论承担同一职责。GitHub 写回账户须在相关仓库具有 Owner、Member 或 Collaborator 关联。多个执行端应同步分支／Markdown 后再向同一任务追加记录，按环节顺序交接写入。`task` 会显示并发竞争时保留的 `conflicts`，在原任务核对最新记录和冲突回执后决定是否重试。

查看 `acd task <任务>`。以下操作统一用 `acd record <任务> <类型> --tool <实际工具ID> <输入.json>`。

| 类型 | 输入 JSON 字段 | 结果 |
| --- | --- | --- |
| `assign` | `phase`，用户改选时补 `override` 说明 | 按默认或用户这次指定的工具开始新分配 |
| `version` | 完整 `commit`、Git 树中的 `artifact`（路径或 `.`）、`notes`（成果和处理意见、未决事项），需求修改加 `supersedes` 与 `impact`，修复加 `fixes`（失败结论 ID） | 候选或交付版本，变更需求进入待复审 |
| `offer` | `commit`、目标 `phase`、`purpose`、`next`，可加 `to` | 生成交接 ID，默认按目标环节分配 |
| `read` | `handoff`、当前执行端 `environment` | 核对接手端提交及成果路径，更新为待交接 |
| `start` | `handoff`、`session`（`same`、`new` 或已经放行的 `automatic`） | 实际接手并保留旧工具和成果记录 |
| `conclude` | `handoff`、`outcome`（`pass` 或 `fail`）、`notes`，验收失败加 `failed_items` 与 `reproduction`，复验加 `retested` | 写回绑定该版本的独立结论 |
| `finish` | `notes` | 结束当前分配 |
| `verify-tool` | `commit`、实际执行端 `environment` | 核对版本、记录位置及实际写回能力 |
| `acknowledge-tool` | 只读工具 `verify-tool` 回执中的完整 `evidence` | 由项目写回工具代为记录只读验证，保留执行来源和记录者 |

运行 `acd handoff <任务> <交接ID>` 得到可以直接转发的提示词。如果结果是“待同步”，先共享原任务及提交，让接手端做读取核对。Markdown 通过 Git 同步任务文件。负责读取的工具要在自己所在的工作目录验证提交和成果，回报 `read` 写回位置；负责写回的工具要做一次实际 `verify-tool`，并核对确实能读取本次回执。只承担读取的工具向项目负责人回报其读取证据，由有写回权限的工具执行 `acknowledge-tool`。`acd tools-status` 展示已记录的验证结果，以及未有回执的待验证工具。

需要立即转交时，在同一任务 `offer` 里设置 `route: "transfer"`、`to` 和最新提交，继续当前环节，由接手工具 `read` 和 `start`。仅改变默认分工时，已有分配继续执行。

验收失败后，由原验收工具创建 `route: "return"` 的 `offer`，指定被拒版本及 `rejection`（失败结论 ID），目标环节为 `develop`。默认接手方是被拒版本作者。开发在接手后提交新 `version` 并填写 `fixes`，再创建 `route: "retest"` 的 `offer`，填写新提交及同一个 `rejection`，目标环节为 `acceptance`。默认接手方是原验收工具。两次都可以按用户指示显式指定 `to`。复验由接手端读新提交，核对原失败项并写回独立结论。

停用时先执行 `acd retire-preview <工具>`。对每个在办任务选择 `"finish"` 或已由接手工具读过的转交 ID；对每个相关环节选择新工具或 `null`。按 `{"tasks":{"任务":"finish"},"defaults":{"develop":"kimi"}}` 提供决定，用 `acd retire-plan <工具> decisions.json` 生成方案，批准后 `apply`。选择转交的任务由指定工具接手，选择做完的任务由原工具记录结束。

## 派发与发布

仅启用人工接手时，转发 `handoff` 提示词。发布者可以准备，得到用户明确批准发布动作、确切版本和目标生产环境后才运行生产命令。在程序外的生产动作，由执行端按同样的边界执行和记录。

自动执行需要项目先批准工具的 `adapters`，适配器模式为 `dispatch`、`deploy` 或 `dispatch-deploy`。例如 `{"dispatch":{"argv":["python","scripts/dispatch.py"],"executor":"project-worker"}}`。脚本接收 JSON stdin，在 stdout 返回可核对的回执。`dispatch` 只做请求目的下的接手，`deploy` 只在已有接手后部署，`dispatch-deploy` 一次适配器调用执行本次派发及部署。适配器应绑定传入的版本、环境、动作和幂等键，并在目标系统拒绝重复执行。

预览 `acd action-plan <任务> <交接ID> <模式>`，生产模式同时提供 `--environment` 和 `--action`。向用户展示 `request` 及执行端，取得一次明确批准后，在配置指定的唯一执行端设置 `AGENT_CODE_DEV_EXECUTOR`，运行 `acd execute action.json --approve <approval>`。同一个执行端使用同一缓存，保留 `effects/` 回执。程序在调用前将执行登记写入任务。若登记写入失败，恢复登记后可用同一批准继续。若已开始调用但超时或结果未知，查目标端及回执，按实际状态记录处理，避免自动重复。接手工具没有自动入口时会返回人工指引。

## 共享 Skill

可复用的已有检出由执行端通过 `--library`、`AGENT_CODE_DEV_LIBRARY` 或项目同级的 `mattpocock-code-skill` 提供。程序核对来源、完整提交和工作树，在没有可复用内容时获取固定版本。默认缓存位于 Windows `%LOCALAPPDATA%/agent-code-dev`，其他系统为 `$XDG_CACHE_HOME/agent-code-dev` 或 `~/.cache/agent-code-dev`。可通过 `AGENT_CODE_DEV_CACHE` 指定同执行环境的共享目录。缓存保留完整仓库配套文件，调用只解析项目允许的目录。

`acd skill grill-with-docs --tool codex` 解析入口。执行上游内容时继续调用 `acd skill grilling --tool codex`、`acd skill domain-modeling --tool codex`。如需 ADR 模板，用 `acd skill domain-modeling --tool codex --resource ADR-FORMAT.md`。没有并行子代理的工具运行 `acd skill code-review --tool <工具> --parallel-agents no` 可查看能力缺口和接手候选。执行工具需如实复核实际能力。

运行后 `acd skill-evidence <名称> --tool <工具> observation.json` 记录实际 `commit`、`status`、`environment`、`evidence`。已验证的结果要求填写实测 `installations` 和 `registrations`；能力受限填写 `reason` 与 `handoff`。可同时记录 `cache`、子 Skill、模板和交互证据。`acd skill-status` 返回当前项目版本的记录，未有实际记录的组合为待验证。对于只下载或读取文件、工具预装、未从新会话开始等情形，在证据中注明并保留独立验收待验证状态。
