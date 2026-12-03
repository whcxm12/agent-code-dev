from .common import Error, identifier, require, run, sha
from .project import github_permission


def one(events, event_id, kind):
    for event in events:
        if event['id'] == event_id and event['kind'] == kind:
            return event
    raise Error(f'找不到 {kind} 记录 {event_id}')


def matching(events, kind, **fields):
    return [event for event in events if event['kind'] == kind and
            all(event['data'].get(key) == value for key, value in fields.items())]


def assignment(events):
    active = None
    for event in events:
        if event['kind'] in ('assign', 'start'):
            active = {'tool': event['tool'], 'phase': event['data']['phase'], 'event': event['id']}
        if event['kind'] == 'finish':
            active = None
    return active


def version_for(events, commit):
    versions = matching(events, 'version', commit=sha(commit))
    require(versions, f'任务记录中没有成果版本 {commit}')
    return versions[-1]


def require_text(data, *fields):
    for field in fields:
        require(isinstance(data.get(field), str) and data[field].strip(), f'缺少 {field}')


def enabled(config, name):
    require(name in config['tools'] and config['tools'][name].get('enabled', True), f'工具未启用：{name}')


def read_version(root, commit, artifact):
    require(artifact and not artifact.startswith('/') and '..' not in artifact.split('/'), '成果须为 Git 提交中的相对路径或 .')
    sha(commit)
    run(['git', 'cat-file', '-t', f'{commit}^{{commit}}'], root)
    if artifact != '.':
        run(['git', 'cat-file', '-t', f'{commit}:{artifact}'], root)


def result_for(events, handoff_id):
    results = matching(events, 'conclude', handoff=handoff_id)
    require(not results, '此交接已写回结论')


def validate_offer(config, events, actor, data):
    version = version_for(events, data['commit'])
    require_text(data, 'phase', 'purpose', 'next')
    require(data['phase'] in config['workflow'], '交接环节不在项目流程内')
    if version['data'].get('supersedes') and data['phase'] != 'review':
        require(matching(events, 'conclude', commit=data['commit'], phase='review', outcome='pass'), '变更后的需求版本须先复审通过')
    route = data.get('route', 'normal')
    require(route in ('normal', 'transfer', 'return', 'retest'), '未知交接类型')
    active = assignment(events)
    require(active and active['tool'] == actor, '请由当前任务工具提交交接')
    receiver = config['defaults'][data['phase']]
    if route == 'transfer':
        require(data.get('to') and data['phase'] == active['phase'], '任务转交须指定接手工具并继续当前环节')
        require(matching(events, 'version')[-1]['id'] == version['id'], '转交须使用同一任务的最新成果版本')
    if route in ('return', 'retest'):
        rejection = one(events, data['rejection'], 'conclude')
        failed = rejection['data']
        require(failed['outcome'] == 'fail' and failed['phase'] == 'acceptance', '请选择未通过的验收结论')
        if route == 'return':
            require(actor == rejection['tool'] and data['commit'] == failed['commit'] and data['phase'] == 'develop',
                    '原验收工具使用被拒版本退回开发')
            receiver = version['tool']
        else:
            require(active['phase'] == 'develop' and data['phase'] == 'acceptance' and version['tool'] == actor and
                    version['data'].get('fixes') == rejection['id'], '以修复后的新版本交回复验')
            receiver = rejection['tool']
        data['failed_items'] = failed['failed_items']
        data['reproduction'] = failed['reproduction']
    receiver = data.get('to', receiver)
    enabled(config, receiver)
    return {**data, 'to': receiver, 'route': route, 'artifact': version['data']['artifact'],
            'open_items': version['data']['notes'], 'version_author': version['tool'],
            'from_assignment': active}


def validate(root, config, ledger, task, events, kind, actor, data):
    require(actor in config['tools'], '工具未配置')
    active = assignment(events)
    retirement = config.get('retired_work', {}).get(active['tool'], {}).get(task) if active else None
    if retirement and retirement != 'finish':
        if kind in ('version', 'offer', 'finish', 'conclude') and active['tool'] == actor:
            raise Error(f'停用方案已选定立即转交，请由接手工具继续交接 {retirement}')
        if kind == 'start':
            require(data['handoff'] == retirement, '按已批准的停用转交方案接手')
    if kind == 'assign':
        require(active is None, '在办任务使用转交，保留原分配')
        phase = data['phase']
        require(phase in config['workflow'], '环节不在项目流程内')
        require(data.get('override') or config['defaults'][phase] == actor, '使用已保存的默认工具，改选须注明依据')
        enabled(config, actor)
    elif kind == 'version':
        require(active and active['tool'] == actor, '只有当前工具可提交成果版本')
        require_text(data, 'artifact', 'notes')
        read_version(root, data['commit'], data['artifact'])
        require(not matching(events, 'version', commit=data['commit']), '使用可区分的新提交')
        if 'fixes' in data:
            failed = one(events, data['fixes'], 'conclude')
            returns = [offer for offer in matching(events, 'offer', route='return', rejection=failed['id'], to=actor)
                       if matching(events, 'start', handoff=offer['id'])]
            require(active['phase'] == 'develop' and returns, '先由实际接手工具开始退回任务，再提交修复')
        if 'supersedes' in data:
            superseded = version_for(events, data['supersedes'])
            require(active['phase'] == 'requirements' and superseded['data']['phase'] == 'requirements', '需求变更须提交需求版本')
            require_text(data, 'impact')
            data['review_status'] = '待复审'
        data['phase'] = active['phase']
    elif kind == 'offer':
        return validate_offer(config, events, actor, data)
    elif kind in ('read', 'start', 'conclude'):
        offer = one(events, data['handoff'], 'offer')['data']
        require(actor == offer['to'], '由指定接手工具执行')
        if kind in ('read', 'start') and offer['route'] == 'transfer':
            require(matching(events, 'version')[-1]['data']['commit'] == offer['commit'], '在办版本已更新，请按最新成果转交')
        if kind == 'read':
            enabled(config, actor)
            require_text(data, 'environment')
            read_version(root, offer['commit'], offer['artifact'])
        if kind == 'start':
            enabled(config, actor)
            require(active == offer['from_assignment'], '在办分配已变化，请核对最新任务记录')
            require(data.get('session') in ('same', 'new', 'automatic'), '选择原会话、新会话或已放行的自动接手')
            require(data['session'] != 'same' or active and active['tool'] == actor, '跨工具使用新会话接手')
            require(matching(events, 'read', handoff=data['handoff']), '待同步，先由接手工具读取确切版本')
            require(not matching(events, 'start', handoff=data['handoff']), '交接已启动')
            if data['session'] == 'automatic':
                require(matching(events, 'effect', handoff=data['handoff']), '等待本次自动派发放行')
        if kind == 'conclude':
            starts = matching(events, 'start', handoff=data['handoff'])
            require(active and starts and active['event'] == starts[-1]['id'],
                    '先从指定版本开始审核或验收')
            require(offer['phase'] in ('review', 'acceptance') and data['outcome'] in ('pass', 'fail'), '记录需求审核或验收结论')
            result_for(events, data['handoff'])
            require_text(data, 'notes')
            if data['outcome'] == 'fail' and offer['phase'] == 'acceptance':
                require_text(data, 'failed_items', 'reproduction')
            if offer['route'] == 'retest':
                require_text(data, 'retested')
                data['rejection'] = offer['rejection']
        data.update(commit=offer['commit'], phase=offer['phase'])
    elif kind == 'verify-tool':
        enabled(config, actor)
        require_text(data, 'environment')
        version = version_for(events, data['commit'])['data']
        read_version(root, version['commit'], version['artifact'])
        if ledger.repo:
            permission = github_permission(ledger.repo, root, task)
            require(permission['issue'], '执行端无法读取目标 Issue')
            data['github'] = permission
        data.update(writeback=ledger.location(task), wrote=config['tools'][actor].get('writes', False), observed_tool=actor,
                    tool_configuration=config['tools'][actor])
    elif kind == 'acknowledge-tool':
        enabled(config, actor)
        require(config['tools'][actor].get('writes'), '由项目写回工具记录只读工具的回报')
        reader = data['observed_tool']
        enabled(config, reader)
        require(not config['tools'][reader].get('writes') and data.get('wrote') is False and
                data.get('tool_configuration') == config['tools'][reader] and data.get('writeback') == ledger.location(task),
                '提交只读工具针对当前任务和配置生成的完整回报')
        require_text(data, 'environment')
        version_for(events, data['commit'])
    elif kind == 'finish':
        require(active and active['tool'] == actor, '由在办工具记录环节结束')
        require_text(data, 'notes')
        data['phase'] = active['phase']
    else:
        raise Error(f'未知事件：{kind}')
    return data


def record(root, config, ledger, task, kind, actor, data):
    identifier(actor)
    with ledger.guard(task):
        events = ledger.read(task)
        data = validate(root, config, ledger, task, events, kind, actor, data)
        if kind == 'verify-tool' and not data['wrote']:
            return {'status': '读能力已验证', 'evidence': data, 'next': '将输出回报项目负责人记录。'}
        result = ledger.append(task, events, kind, actor, data)
        if kind == 'verify-tool':
            one(ledger.read(task), result['event']['id'], 'verify-tool')
        return result


def handoff(config, ledger, task, offer_id):
    events = ledger.read(task)
    entry = one(events, offer_id, 'offer')
    offer = entry['data']
    started = bool(matching(events, 'start', handoff=offer_id))
    readable = bool(matching(events, 'read', handoff=offer_id))
    status = '已接手' if started else '待交接' if readable else '待同步'
    location = ledger.location(task)
    prompt = (f"项目 {config['project']}（{config['location']}），任务 {task}（{location}）。"
              f"请工具 {offer['to']} 读取 agent-code-dev 入口 {config['entry']}，使用交接编号 {offer_id}。"
              f"核对提交 {offer['commit']} 的 {offer['artifact']}，未决事项：{offer['open_items']}。"
              f"目的：{offer['purpose']}。下一步：{offer['next']}。结论写回 {location}。")
    if not readable:
        prompt += ' 本次先验证读取与回报，成果可读后再启动下一环节。'
    if offer['phase'] == 'acceptance':
        prompt += (' 验收清单须包含项目 `AGENTS.md` 规定的「敏感信息脱敏检查」。'
                   '对指定提交独立复查并写回结论。该项未通过或未验证时，验收不得记为通过。')
    if offer['phase'] == 'release':
        prompt += ' 本次人工转交仅授权接手与准备，待用户明确放行该版本、生产环境和发布动作后执行。'
    return {'status': status, 'writeback': location, 'handoff': offer_id, 'details': offer, 'prompt': prompt}
