#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

from acd import dispatch, project, skills, tools, workflow
from acd.common import Error, pretty, read_json
from acd.ledger import Ledger


def parser():
    cli = argparse.ArgumentParser(description='agent-code-dev 项目协作入口')
    cli.add_argument('--project', required=True, type=Path, help='本执行环境中的目标项目目录')
    sub = cli.add_subparsers(dest='command', required=True)
    sub.add_parser('inspect')
    sub.add_parser('config')
    plan = sub.add_parser('plan')
    plan.add_argument('input', type=Path)
    apply = sub.add_parser('apply')
    apply.add_argument('input', type=Path)
    apply.add_argument('--approve', required=True)
    record = sub.add_parser('record')
    record.add_argument('task')
    record.add_argument('kind')
    record.add_argument('--tool', required=True)
    record.add_argument('input', type=Path)
    task = sub.add_parser('task')
    task.add_argument('task')
    handoff = sub.add_parser('handoff')
    handoff.add_argument('task')
    handoff.add_argument('handoff')
    skill = sub.add_parser('skill')
    skill.add_argument('name')
    skill.add_argument('--tool', required=True)
    skill.add_argument('--resource')
    skill.add_argument('--library', type=Path)
    skill.add_argument('--parallel-agents', choices=('yes', 'no', 'unknown'), default='unknown')
    evidence = sub.add_parser('skill-evidence')
    evidence.add_argument('name')
    evidence.add_argument('--tool', required=True)
    evidence.add_argument('input', type=Path)
    sub.add_parser('skill-status')
    github = sub.add_parser('github-check')
    github.add_argument('task')
    action = sub.add_parser('action-plan')
    action.add_argument('task')
    action.add_argument('handoff')
    action.add_argument('mode', choices=('dispatch', 'deploy', 'dispatch-deploy'))
    action.add_argument('--environment')
    action.add_argument('--action')
    execute = sub.add_parser('execute')
    execute.add_argument('input', type=Path)
    execute.add_argument('--approve', required=True)
    sub.add_parser('tools-status')
    retire = sub.add_parser('retire-preview')
    retire.add_argument('tool')
    retirement = sub.add_parser('retire-plan')
    retirement.add_argument('tool')
    retirement.add_argument('input', type=Path)
    return cli, sub


def main():
    cli, _ = parser()
    args = cli.parse_args()
    root = args.project.resolve(strict=True)
    if args.command == 'inspect':
        return project.discover(root)
    if args.command == 'config':
        return project.load(root)
    if args.command == 'plan':
        return project.preview(root, read_json(args.input))
    if args.command == 'apply':
        plan = read_json(args.input)
        if plan.get('kind') == 'retire':
            return tools.retire_apply(root, Ledger(root, project.load(root)), plan, args.approve)
        return project.apply(root, plan, args.approve)
    config = project.load(root)
    ledger = Ledger(root, config)
    if args.command == 'skill':
        return skills.resolve(root, config, args.tool, args.name, args.resource, args.library, args.parallel_agents)
    if args.command == 'skill-evidence':
        return skills.evidence(root, config, args.tool, args.name, read_json(args.input))
    if args.command == 'skill-status':
        return {'observations': skills.reports(root, config), 'default_status': '待验证'}
    if args.command == 'github-check':
        if ledger.repo:
            return project.github_permission(ledger.repo, root, ledger.number(args.task), config['labels'].values())
        return {'tracker': config['tracker'], 'github_check': '使用项目 Markdown 记录'}
    if args.command == 'action-plan':
        return dispatch.plan(root, config, ledger, args.task, args.handoff, args.mode, args.environment, args.action)
    if args.command == 'execute':
        return dispatch.execute(root, config, ledger, read_json(args.input), args.approve)
    if args.command == 'tools-status':
        return tools.status(config, ledger)
    if args.command == 'retire-preview':
        return tools.retirement(config, ledger, args.tool)
    if args.command == 'retire-plan':
        return tools.retire_plan(root, config, ledger, args.tool, read_json(args.input))
    if args.command == 'record':
        return workflow.record(root, config, ledger, args.task, args.kind, args.tool, read_json(args.input))
    if args.command == 'handoff':
        return workflow.handoff(config, ledger, args.task, args.handoff)
    history = ledger.history(args.task)
    return {'writeback': ledger.location(args.task), 'assignment': workflow.assignment(history['events']), **history}


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding='utf-8')
    try:
        print(pretty(main()))
    except (Error, OSError, ValueError, KeyError, TypeError) as exc:
        print(pretty({'error': str(exc), **getattr(exc, 'details', {})}), file=sys.stderr)
        raise SystemExit(1) from None
