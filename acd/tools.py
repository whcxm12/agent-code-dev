from .common import atomic_write, digest, lock, pretty, require
from .project import CONFIG, approve, load, validated
from .workflow import assignment, enabled, matching, one


def status(config, ledger):
    records = ledger.all()
    result = {}
    for name, profile in config['tools'].items():
        proofs = [event for events in records.values() for event in events
                  if event['kind'] in ('verify-tool', 'acknowledge-tool') and
                  event['data']['tool_configuration'] == profile and event['data']['observed_tool'] == name]
        previous = sorted(proofs, key=lambda event: event['time'])
        state = '停用' if not profile.get('enabled', True) else '已验证' if previous else '已配置，待验证'
        result[name] = {'status': state, 'last_verification': previous[-1] if previous else None}
    return result


def retirement(config, ledger, actor):
    enabled(config, actor)
    active = {task: assignment(events) for task, events in ledger.all().items()}
    return {'tool': actor, 'active_tasks': {task: record for task, record in active.items()
                                          if record and record['tool'] == actor},
            'affected_defaults': [phase for phase, value in config['defaults'].items() if value == actor]}


def retire_plan(root, config, ledger, actor, decisions):
    affected = retirement(config, ledger, actor)
    require(set(decisions['tasks']) == set(affected['active_tasks']), '为每个在办任务选择 finish 或已有的转交编号')
    require(set(decisions['defaults']) == set(affected['affected_defaults']), '为每个相关环节选择替代工具或 null')
    for task, choice in decisions['tasks'].items():
        if choice == 'finish':
            continue
        events = ledger.read(task)
        offer = one(events, choice, 'offer')
        require(offer['tool'] == actor and offer['data']['route'] == 'transfer' and offer['data']['to'] != actor and
                offer['data']['from_assignment'] == assignment(events) and
                offer['data']['commit'] == matching(events, 'version')[-1]['data']['commit'] and
                matching(events, 'read', handoff=choice), '转交须先由接手工具读取最新成果')
    proposed = {**config, 'tools': {**config['tools'], actor: {**config['tools'][actor], 'enabled': False}},
                'defaults': {**config['defaults'], **decisions['defaults']},
                'retired_work': {**config.get('retired_work', {}), actor: decisions['tasks']}}
    validated(root, proposed)
    plan = {'kind': 'retire', 'affected': affected, 'decisions': decisions,
            'before': digest(config), 'configuration': proposed}
    return {**plan, 'approval': digest(plan)}


def retire_apply(root, ledger, plan, token):
    approve(plan, token)
    with lock(root / '.agent-code-dev.config-lock'):
        current = retire_plan(root, load(root), ledger, plan['affected']['tool'], plan['decisions'])
        require(current == plan, '配置或在办任务已变化，请重新核对停用方案')
        atomic_write(root / CONFIG, pretty(plan['configuration']) + '\n')
    return {'status': '已停用新分配', 'decisions': plan['decisions'],
            'next': 'finish 由原工具做完，已选转交由指定工具使用同一任务的交接编号启动。'}
