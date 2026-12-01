# agent-code-dev

在 Codex 桌面版、Kimi Code、VS Code + Zoo Code、OpenClaw 之间配置开发流程，共用同一份任务记录和固定版本的 Skill。

## 开始

让工具打开目标项目并读取本仓库的 [`SKILL.md`](SKILL.md)。配置和接手使用同一个入口。运行环境需要 Python 3.10+ 和 Git；使用 GitHub Issues 时还需要该执行端的 `gh` 和相应仓库权限。

给工具的首次提示词：

> 请读取 agent-code-dev 的 SKILL.md，用它初始化当前项目。先查看已有任务记录、命令和配置，给我一个包含流程、默认工具、任务记录和共享 Skill 版本的方案。缺失信息可以先澄清，方案只需我批准一次。

后续会话在同一项目内可以说：

> 用本项目的 `grill-with-docs` 检查这个方案。请从项目固定的提交读取 Skill、子 Skill 和模板，并回报实际使用的提交。

手工调用命令时，在本仓库执行 `python agent-code-dev.py --project <目标项目> --help`。Linux 或云端环境可使用 `python3`。各命令的输入与回执见[命令参考](docs/usage.md)。

## 独立验收

从发给验收工具的完整 Git SHA 检出，依照[接手指引](docs/handoff.md)运行自测并完成真实工具验证。[自测证据](docs/acceptance.md)逐项对应两份已审核规格。
