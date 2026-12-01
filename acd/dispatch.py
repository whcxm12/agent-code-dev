import os

from .common import Error, atomic_write, digest, lock, pretty, require, run
from .project import approve
from .skills import cache_root
from .workflow import enabled, handoff, matching, one, require_text


def plan(root, config, ledger, task, offer_id, mode, environment=None, action=None):
    delivery = handoff(config, ledger, task, offer_id)
    offer = delivery['details']
    enabled(config, offer['to'])
    adapter = config['tools'][offer['to']].get('adapters', {}).get(mode)
    if adapter is None:
        return {'status': '人工接手', 'handoff': delivery,
                'next': '发布任务在执行实际发布前仍须用户明确批准版本、环境和动作。'}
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
    prepared = {'request': payload, 'executor': adapter['executor'], 'adapter': adapter['argv']}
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
        prior = [effect for effect in matching(events, 'effect', handoff=offer_id) if effect['data']['family'] == family]
        require(not prior and not path.exists(), '本交接动作已有执行记录，核对回执及目标端结果')
        offer = one(events, offer_id, 'offer')['data']
        require(matching(events, 'read', handoff=offer_id), '接手工具须先读取确切版本')
        started = bool(matching(events, 'start', handoff=offer_id))
        require(started == (mode == 'deploy'), '接手状态在批准后发生变化')
        record = {'request': request, 'family': family, 'handoff': offer_id, 'approval': approval,
                  'executor': prepared['executor'], 'idempotency_key': key, 'status': 'claimed'}
        atomic_write(path, pretty(record) + '\n')
        ledger.append(task, events, 'effect', offer['to'], record)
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
