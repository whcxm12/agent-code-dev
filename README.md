# agent-code-dev

在 Codex 桌面版、Kimi Code、VS Code + Zoo Code、OpenClaw 之间配置开发流程，共用同一份任务记录和固定版本的 Skill。

## 在项目中开始

当前正式版为 [`v1.1.0`](https://github.com/whcxm12/agent-code-dev/releases/tag/v1.1.0)。让 AI 工具打开目标项目，再读取 [正式版 Skill 入口](https://github.com/whcxm12/agent-code-dev/blob/v1.1.0/SKILL.md)。运行环境需要 Python 3.10+ 和 Git。使用 GitHub Issues 时，执行端还需要 `gh` 和相应仓库权限。

给工具的首次提示词：

> 请用 `agent-code-dev` v1.1.0 初始化当前项目。打开正式版 `SKILL.md`，把运行代码检出到项目之外，目标仍是当前项目。先查看已有任务记录、命令和配置。先只启用你这个工具，向我展示流程、默认工具、任务记录和共享 Skill 版本的合并方案，等我批准一次后再应用。

后续会话在同一项目内可以说：

> 用本项目的 `grill-with-docs` 检查这个方案。请从项目固定的提交读取 Skill、子 Skill 和模板，并回报实际使用的提交。

手工调用命令时，在本仓库执行 `python agent-code-dev.py --project <目标项目> --help`。Linux 或云端环境可使用 `python3`。各命令的输入与回执见[命令参考](docs/usage.md)。

## 在已有项目中接入工具

已有项目升级到 `v1.1.0` 时，先核对正式标签，再更新 `.agent-code-dev.json` 的 `entry`。将[提交、验收及 GitHub 连接规则](docs/sensitive-information.md)合入项目的 `AGENTS.md` 和已有的 `CLAUDE.md`，以便新会话自动读取。

1. 对当前负责项目配置的工具说：“请读取现有 `agent-code-dev` 配置，把 **[新工具名称]** 加入项目，负责 **[角色]**，需要 **[只读／读写]** 权限。先展示本次变更，等我确认后应用。只有我明确指定时才改变默认分工。”
2. 将项目配置同步到新工具可访问的项目位置。准备一条测试任务，并在任务记录中登记可读取的成果提交。云端工具请提供仓库地址、分支和必要权限。本机工具可直接打开同一项目。共享 Skill 在执行端按项目固定提交获取，走项目入口即可使用，无需逐工具安装或注册。
3. 在新工具的会话说：“请打开 **[项目位置及分支]**，读取 `AGENTS.md` 和 `.agent-code-dev.json`。你在此项目的工具 ID 是 **[ID]**。请沿用已保存的设置，对 **[测试任务或 Issue]** 和 **[成果提交 SHA]** 执行 `verify-tool`，回报读取到的版本和写回位置。若配置要求写回，请完成并核对一次测试回执。然后用本项目的 **[Skill 名称]** 完成 **[测试任务]**，记录实际用到的 Skill 提交和结果。”

工具写入项目配置后，可在 `tools-status` 查看验证状态。承担写回的工具需在自己的执行端跑通回执。只读工具把核对结果交给项目写回工具记录。用 `skill-status` 查看特定共享 Skill 的调用证据。尚未验证的工具在项目首次需要它时验证。

以后让工具在同一项目继续工作，可以说：“用本项目的 `[Skill 名称]` 处理 `[任务编号]`。”接在别人后面工作时，直接把该任务的交接指引交给它。

## 独立验收

按[接手指引](docs/handoff.md)核对验收运行端、检出完整 Git SHA 并记录真实工具结果。[首版自测证据](docs/acceptance.md)逐项对应两份已审核规格。

独立验收在候选提交 `9778c6dc7cd5276c92c00e85802ba580e1141291` 运行。真实 Kimi 命令端通过 #1 的重复配置场景，其他未覆盖的真实工具与云端场景在项目接入时补验。[#1 验收记录](https://github.com/whcxm12/agent-code-dev/issues/1#issuecomment-7304154690) · [#3 验收记录](https://github.com/whcxm12/agent-code-dev/issues/3#issuecomment-7304155567)

[v1.0.0 项目复盘](docs/retro-v1.0.0.md)记录首版的过程、证据缺口和改进。
