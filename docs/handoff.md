# 首版独立验收接手指引

项目 `whcxm12/agent-code-dev`。验收分支 `codex/v0.1-acceptance`。收到指引时使用附带的完整提交 SHA，验收报告中回填实际检出的 SHA。需求基线是 [Issue #1 v1.1](https://github.com/whcxm12/agent-code-dev/issues/1) 和 [Issue #3 v1.1](https://github.com/whcxm12/agent-code-dev/issues/3)。

## 启动

```sh
git clone --branch codex/v0.1-acceptance https://github.com/whcxm12/agent-code-dev.git
cd agent-code-dev
git checkout --detach <交付的完整提交SHA>
git rev-parse HEAD
python -m unittest discover -s tests -v
```

当前执行端若使用 `python3`，把命令中的 `python` 替换为 `python3`。在另一可写目录建立验收项目。把该项目的目录传给 `--project`，将首版仓库留作为工具入口。打开 [`SKILL.md`](../SKILL.md) 和[命令参考](usage.md)。用 [12 项自测记录](acceptance.md) 对照可观察通过条件。

## 可直接发给验收工具

> 请在自己的运行环境检出 `whcxm12/agent-code-dev` 的验收分支，以这条消息附带的完整 Git SHA 为准。读 `SKILL.md`、`docs/handoff.md` 和 `docs/acceptance.md`，独立验收 #1 v1.1 的八个场景及 #3 v1.1 的四个场景。先检查确切提交和证据，再在隔离测试项目中运行实际工具。对各工具说明起始环境是否预装或注册，记录到首次真实调用为止的安装、注册次数及共享缓存事件。初始化分别记录澄清数、首次批准数和后续工具重复询问、确认次数。发布走测试适配器和测试目标。每项填写结论、运行端、提交和证据。把 #1 的结论写回 Issue #1，把 #3 的结论写回 Issue #3。未在真实工具或云端运行的项目标为“待验证”。本轮工作到独立验收结论。

## 真实工具复验顺序

1. 在 Codex、Kimi、Zoo、OpenClaw 各选一个未预装、未注册上游 Skill 的环境。可沿用已保存项目配置，用新会话说“用本项目的 `grill-with-docs`”。核对它实际执行的 `grill-with-docs`、`grilling`、`domain-modeling` 和所读模板。随后检查 `code-review` 能力与可接手工具。
2. 在空缓存的 OpenClaw 上获取配置固定提交。用能访问同一缓存的第二工具观察复用。用独立空缓存模拟获取失败，恢复后核对原提交。为两个项目确认不同的版本选择，在本机和云端回报每个项目实际用到的 SHA。
3. 四入口各初始化一个空项目，至少完成一次单工具流程。保留完整交互，核对初始应用次数。后续工具只读保存的任务记录、标签和领域文档设置，记录是否重复询问或确认。GitHub 用可写的测试 Issue 做实际回执。另建 Markdown 项目确认本机装有 `gh` 时仍沿用 Markdown。
4. 从本机提交需求但先不共享成果，让云端仅凭指引回报待同步。共享后用原指引核对成果、未决事项和写回。对发布、复验及在办任务转交使用一个隔离的测试目标，逐项记录实际派发、发布和回执次数。

本次仍需独立验证的边界集中在四个干净工具会话、真实云端及实际 GitHub 写回。开发自测未使用生产部署环境。
