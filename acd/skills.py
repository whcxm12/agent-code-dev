import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .common import Error, atomic_write, cache_root, digest, identifier, pretty, project_path, read_json, require, run
from .workflow import enabled, require_text


def source_identity(source):
    match = re.fullmatch(r'(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([^/]+/[^/]+?)(?:\.git)?/?', source)
    if match:
        return 'github.com/' + match[1].lower()
    return source.rstrip('/')


def valid_checkout(path, source, commit):
    if not (path / '.git').exists():
        return False
    try:
        origin = run(['git', 'config', '--get', 'remote.origin.url'], path)
        return (source_identity(origin) == source_identity(source) and
                run(['git', 'rev-parse', 'HEAD'], path) == commit and
                not run(['git', 'status', '--porcelain', '--untracked-files=all'], path))
    except Error:
        return False


def checkout(root, shared, library=None):
    source, commit = shared['source'], shared['commit']
    cache = cache_root() / 'skills' / digest(source_identity(source))
    destination = cache / commit
    if valid_checkout(destination, source, commit):
        return destination, 'reused'
    candidates = [library or os.environ.get('AGENT_CODE_DEV_LIBRARY'), root.parent / 'mattpocock-code-skill']
    local_checkout = next((Path(candidate).resolve() for candidate in candidates if candidate and
                           valid_checkout(Path(candidate).resolve(), source, commit)), None)
    try:
        require(not destination.exists(), f'缓存未通过校验。先将该缓存移到备份位置：{destination}')
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='fetch-', dir=cache) as parent:
            temp = Path(parent) / 'repository'
            if local_checkout or (Path(source).is_absolute() and Path(source).is_dir()):
                run(['git', 'clone', '--quiet', '--template=', '--local', '--no-hardlinks', '--no-checkout',
                     '--', str(local_checkout or source), str(temp)])
                run(['git', 'remote', 'set-url', 'origin', source], temp)
            else:
                temp.mkdir()
                object_format = ['--object-format=sha256'] if len(commit) == 64 else []
                run(['git', 'init', '--quiet', '--template=', *object_format], temp)
                run(['git', 'remote', 'add', 'origin', source], temp)
                run(['git', '-c', 'protocol.ext.allow=never', 'fetch', '--quiet', '--depth=1', '--no-tags', 'origin', commit], temp)
            run(['git', '-c', 'core.autocrlf=false', 'checkout', '--quiet', '--detach', commit], temp)
            require(valid_checkout(temp, source, commit), '获取结果未通过来源或提交校验')
            try:
                temp.rename(destination)
            except OSError:
                if valid_checkout(destination, source, commit):
                    return destination, 'reused'
                raise
        return destination, 'existing-checkout' if local_checkout else 'fetched'
    except (Error, OSError) as exc:
        raise Error(str(exc), status='待验证', source=source, commit=commit,
                    recovery='在当前执行端恢复对来源的网络、Git 凭据和缓存目录权限后重试原命令，继续使用此提交。',
                    **getattr(exc, 'details', {})) from exc


def tracked_blob(library, commit, path):
    relative = path.relative_to(library).as_posix()
    tree = run(['git', 'ls-tree', commit, '--', relative], library)
    require(tree.startswith(('100644 blob ', '100755 blob ')) and path.is_file(), f'固定提交没有普通文件 {relative}')
    return relative


def resolve(root, config, actor, name, resource=None, library=None, parallel='unknown'):
    enabled(config, actor)
    identifier(name)
    shared = config['shared']
    if name == 'setup-matt-pocock-skills':
        return {'status': '项目设置已保存', 'commit': shared['commit'],
                'settings': {key: config[key] for key in ('tracker', 'labels', 'domain')}}
    checkout_path, cache = checkout(root, shared, library)
    paths = set()
    for directory in shared['directories']:
        base = project_path(checkout_path, directory)
        require(base.is_dir(), f'指定提交缺少共享目录 {directory}')
        for candidate in base.rglob('SKILL.md'):
            if candidate.parent.name == name:
                paths.add(candidate)
    require(len(paths) == 1, f'共享范围内 Skill {name} 匹配数量为 {len(paths)}')
    path = paths.pop()
    tracked_blob(checkout_path, shared['commit'], path)
    result = {'tool': actor, 'skill': name, 'source': shared['source'], 'commit': shared['commit'],
              'cache': cache, 'status': '待验证', 'skill_file': str(path), 'resource_base': str(path.parent),
              'project_settings': {key: config[key] for key in ('tracker', 'labels', 'domain')}}
    if name == 'code-review' and parallel == 'no':
        return {**result, 'status': '能力受限', 'reason': '工具缺少并行子代理，无法执行标准与规格双轴评审。',
                'handoff_candidates': [tool for tool in config['tools'] if tool != actor and
                                       config['tools'][tool].get('enabled', True)],
                'next': '选择具备并行子代理的工具，沿用任务交接。候选工具的能力以实际运行结果为准。'}
    if resource is not None:
        relative = Path(resource)
        path = (path.parent / relative).resolve()
        require(not relative.is_absolute() and path.is_relative_to(checkout_path), '资源须为共享仓库内的相对路径')
        result['resource_file'] = str(path)
    tracked = tracked_blob(checkout_path, shared['commit'], path)
    content = run(['git', 'show', f'{shared["commit"]}:{tracked}'], checkout_path, strip=False)
    return {**result, 'content': content.removeprefix('\ufeff')}


def evidence(root, config, actor, name, data):
    enabled(config, actor)
    identifier(name)
    shared = config['shared']
    require(data['commit'] == shared['commit'], '记录实际调用的项目固定版本')
    require(data['status'] in ('已验证可用', '待验证', '能力受限'), '状态无效')
    require_text(data, 'environment', 'evidence')
    if data['status'] == '能力受限':
        require_text(data, 'reason', 'handoff')
    if data['status'] == '已验证可用':
        for key in ('installations', 'registrations'):
            require(type(data.get(key)) is int and data[key] >= 0, f'记录实际观测的 {key} 次数')
    entry = {**data, 'tool': actor, 'skill': name, 'source': shared['source'],
             'time': datetime.now(timezone.utc).isoformat()}
    path = root / '.agent-code-dev' / 'skill-runs' / f'{uuid4().hex}.json'
    atomic_write(path, pretty(entry) + '\n')
    return {'entry': entry, 'evidence_file': path.relative_to(root).as_posix()}


def reports(root, config):
    shared = config['shared']
    entries = [read_json(path) for path in (root / '.agent-code-dev' / 'skill-runs').glob('*.json')]
    return sorted([entry for entry in entries if entry['commit'] == shared['commit'] and
                   entry['source'] == shared['source']], key=lambda entry: entry['time'])
