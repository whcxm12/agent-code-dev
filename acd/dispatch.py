import os

from .common import Error, atomic_write, cache_root, digest, lock, pretty, read_json, require, run
from .project import approve
from .workflow import assignment, enabled, handoff, matching, one, require_text


def action_assignment(events, offer_id, mode):
    offer = one(events, offer_id, 'offer')['data']
    active = assignment(events)
    starts = matching(events, 'start', handoff=offer_id)
    if mode == 'deploy':
        require(active and starts and active['event'] == starts[-1]['id'], '发布交接已结束或被转交')
    else:
        require(active and active == offer['from_assignment'] and not starts, '派发交接对应的分配已变化')
        if offer['route'] == 'transfer':
            require(matching(events, 'version')[-1]['data']['commit'] == offer['commit'], '在办版本已更新，请使用最新版本')
    return active['event']


def plan(root, config, ledger, task, offer_id, mode, environment=None, action=None):
    delivery = handoff(config, ledger, task, offer_id)
    offer = delivery['details']
    enabled(config, offer['to'])
    adapter = config['tools'][offer['to']].get('adapters', {}).get(mode)
    if adapter is None:
        return {'status': '人工接手', 'handoff': delivery,
                'next': delivery['prompt']}
    require(delivery['status'] != '待同步', '接手工具须先验证指定版本')
    payload = {'task': task, 'version': offer['commit'], 'recipient': offer['to'], 'purpose': offer['purpose'],
               'project': config['location'], 'handoff': offer_id, 'writeback': delivery['writeback'], 'mode': mode}
    if mode in ('deploy', 'dispatch-deploy'):
        require(offer['phase'] == 'release', '生产发布必须对应发布环节')
        require((mode == 'deploy') == (delivery['status'] == '已接手'), '人工接手后用 deploy，直接派发部署用 dispatch-deploy')
        payload.update(environment=environment, action=action)
        require_text(payload, 'environment', 'action')
    else:
        require(environment is None and action is None, '普通派发只授权接手目的，直接生产部署用 dispatch-deploy')
        require(delivery['status'] == '待交接', '本交接已启动')
    prepared = {'request': payload, 'executor': adapter['executor'], 'adapter': adapter['argv'],
                'assignment': action_assignment(ledger.read(task), offer_id, mode)}
    return {**prepared, 'approval': digest(prepared)}


def execute(root, config, ledger, prepared, approval):
    approve(prepared, approval)
    request = prepared['request']
    task, offer_id, mode = (request[key] for key in ('task', 'handoff', 'mode'))
    require(os.environ.get('AGENT_CODE_DEV_EXECUTOR') == prepared['executor'], '在已批准方案指定的唯一执行端运行')
    current = plan(root, config, ledger, task, offer_id, mode, request.get('environment'), request.get('action'))
    require(current == prepared, '交接或执行适配器已变化，检查本次批准的方案')
    family = 'production' if mode in ('deploy', 'dispatch-deploy') else 'dispatch'
    key = digest([config['location'], ledger.location(task), offer_id, family])
    directory = cache_root() / 'effects'
    path = directory / f'{key}.json'
    with lock(directory / f'{key}.lock'), ledger.guard(task):
        events = ledger.read(task)
        require(action_assignment(events, offer_id, mode) == prepared['assignment'], '分配已变化，请重新核对放行范围')
        prior = matching(events, 'effect', handoff=offer_id)
        offer = one(events, offer_id, 'offer')['data']
        require(matching(events, 'read', handoff=offer_id), '接手工具须先读取确切版本')
        if mode != 'deploy':
            require(all(effect['id'] == key for effect in prior), '交接已有派发或生产动作记录')
        prior = [effect for effect in prior if effect['data']['family'] == family]
        registration = {'request': request, 'family': family, 'handoff': offer_id, 'approval': approval,
                        'executor': prepared['executor'], 'idempotency_key': key, 'status': 'registering'}
        if path.exists():
            require(read_json(path) == registration, f'已有执行记录，核对回执及目标端结果：{path}')
        else:
            require(not prior, '任务已有回执而当前执行端缺少本地记录，先核对目标端')
            atomic_write(path, pretty(registration) + '\n')
        if prior:
            require(len(prior) == 1 and prior[0]['data'] == registration, '已登记动作与本次批准范围不同')
        else:
            ledger.append(task, events, 'effect', offer['to'], registration, event_id=key)
        record = {**registration, 'status': 'running'}
        atomic_write(path, pretty(record) + '\n')
    try:
        output = run(prepared['adapter'], root, pretty({**request, 'approval': approval, 'idempotency_key': key}))
        receipt = {**record, 'status': 'completed', 'receipt': output}
    except Error as exc:
        receipt = {**record, 'status': 'unknown', 'error': str(exc), **exc.details}
    atomic_write(path, pretty(receipt) + '\n')
    with ledger.guard(task):
        ledger.append(task, ledger.read(task), 'effect-result', offer['to'], receipt)
    require(receipt['status'] == 'completed', f'执行结果待核对。回执 {path}，先核对目标端状态再处理。')
    return receipt
