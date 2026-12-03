import difflib
import json
import re
import shutil
from pathlib import Path

from .common import Error, atomic_write, digest, identifier, lock, pretty, project_path, read_json, run, sha, require


CONFIG = '.agent-code-dev.json'
ENTRY = 'https://github.com/whcxm12/agent-code-dev/blob/v1.1.0/SKILL.md'
SOURCE = 'https://github.com/whcxm12/mattpocockr-s-skill.git'
COMMIT = '255351f0a1d3a3a1b6fcf87200c1110f5e8c5777'
DIRECTORIES = ['skills/engineering', 'skills/productivity']
LABELS = {
    'needs-triage': '待分类和评估', 'needs-info': '待补充信息',
    'ready-for-agent': '可交由 AI 助手处理', 'ready-for-human': '可交由人工处理',
    'wontfix': '不计划修复或处理',
}
WORKFLOWS = {
    'web': (['requirements', 'review', 'develop', 'acceptance', 'release'], '经放行完成目标环境发布'),
    'local': (['requirements', 'develop', 'acceptance'], '本机验收通过'),
    'skill': (['requirements', 'develop', 'acceptance'], '实际调用通过'),
}


def load(root):
    path = root / CONFIG
    require(path.is_file(), f'项目尚未初始化，请先运行 inspect 与 plan：{path}')
    return read_json(path)


def github_permission(repo, root, issue=None, labels=()):
    permission = run(['gh', 'repo', 'view', repo, '--json', 'nameWithOwner,viewerPermission'], root)
    result = json.loads(permission)
    if issue is not None:
        raw = run(['gh', 'api', f'repos/{repo}/issues/{issue}', '--jq', '{url: .html_url, locked, pull_request}'], root)
        issue_details = json.loads(raw)
        require(issue_details['pull_request'] is None, '请选择 Issue 编号')
        issue_details.pop('pull_request')
        result['issue'] = issue_details
        result['comment_write'] = '待实际写回验证'
    if labels:
        raw = run(['gh', 'api', '--paginate', '--slurp', f'repos/{repo}/labels?per_page=100'], root)
        names = {label['name'] for page in json.loads(raw) for label in page}
        result['missing_labels'] = sorted(set(labels) - names)
    return result


def discover(root):
    if (root / CONFIG).is_file():
        return {'saved': load(root), 'setup_questions': []}
    docs = root / 'docs' / 'agents'
    conventions = {}
    questions = []
    tracker_doc = docs / 'issue-tracker.md'
    if tracker_doc.is_file():
        body = tracker_doc.read_text(encoding='utf-8-sig')
        repo = re.search(r'`([\w.-]+/[\w.-]+)`', body)
        markdown = re.search(r'`(\.scratch(?:/[^`< ]+)?)', body)
        if 'GitHub' in body and repo and not markdown:
            conventions['tracker'] = {'type': 'github', 'repo': repo[1]}
        elif markdown and not repo:
            conventions['tracker'] = {'type': 'markdown', 'path': markdown[1].rstrip('/')}
        else:
            questions.append('明确已有任务记录的位置和类型')
    labels_doc = docs / 'triage-labels.md'
    if labels_doc.is_file():
        labels = dict(re.findall(r'\|\s*`([\w-]+)`\s*\|\s*`([^`]+)`', labels_doc.read_text(encoding='utf-8-sig')))
        if LABELS.keys() <= labels.keys():
            conventions['labels'] = {role: labels[role] for role in LABELS}
        else:
            questions.append('明确已有五个分类角色的标签')
    domain_doc = docs / 'domain.md'
    pointers = [name for name in ('AGENTS.md', 'CLAUDE.md') if (root / name).is_file()]
    if domain_doc.is_file():
        content = domain_doc.read_text(encoding='utf-8-sig')
        glossary = re.search(r'`([^`]*GLOSSARY\.md)`', content)
        adr = re.search(r'`([^`]*adr/?)`', content)
        if glossary and adr and 'GLOSSARY-MAP.md' not in content:
            conventions['domain'] = {'glossary': glossary[1], 'adr': adr[1].rstrip('/')}
        else:
            questions.append('明确已有领域文档的位置与布局')
    return {'conventions': conventions, 'setup_questions': questions, 'instruction_files': pointers,
            'tools_present': {name: shutil.which(name) is not None for name in ('git', 'gh', 'node', 'npm')},
            'project_files': [name for name in ('package.json', 'pyproject.toml', 'Makefile', 'README.md')
                              if (root / name).is_file()],
            'source_defaults': {'source': SOURCE, 'commit': COMMIT, 'directories': DIRECTORIES}}


def setup_snapshot(root):
    paths = ('AGENTS.md', 'CLAUDE.md', 'docs/agents/issue-tracker.md', 'docs/agents/triage-labels.md', 'docs/agents/domain.md')
    return digest({path: (root / path).read_text(encoding='utf-8-sig') if (root / path).is_file() else None
                   for path in paths})


def validated(root, config):
    for field in ('project', 'location', 'finish'):
        require(isinstance(config.get(field), str) and config[field].strip(), f'缺少 {field}')
    require(config['target'] in WORKFLOWS, 'target 须为 web、local 或 skill')
    require(all(isinstance(config['commands'].get(k), str) and config['commands'][k].strip()
                for k in ('develop', 'verify', 'deliver')), '填写开发、验证与交付命令')
    tools = config['tools']
    require(any(tool.get('enabled', True) for tool in tools.values()), '至少启用一个工具')
    for name, tool in tools.items():
        identifier(name)
        require(tool.get('access'), f'说明 {name} 如何访问项目和接手')
        require(isinstance(tool.get('writes', False), bool), 'writes 须为布尔值')
        require(set(tool.get('adapters', {})) <= {'dispatch', 'deploy', 'dispatch-deploy'}, '未知执行适配器')
        for mode, adapter in tool.get('adapters', {}).items():
            require(isinstance(adapter.get('argv'), list) and adapter['argv'] and
                    all(isinstance(arg, str) and arg for arg in adapter['argv']) and
                    bool(adapter.get('executor')), f'{mode} 适配器须有 argv 和唯一执行端 executor')
    workflow = config['workflow']
    require(workflow and len(workflow) == len(set(workflow)), '流程须包含唯一的环节')
    require(set(config['defaults']) == set(workflow), '为每个环节列出默认工具或 null')
    for phase, name in config['defaults'].items():
        identifier(phase)
        require(name is None or (name in tools and tools[name].get('enabled', True)), f'{phase} 默认工具未启用')
    tracker = config['tracker']
    require(tracker['type'] in ('markdown', 'github'), '请选择保留已有约定或使用 Markdown/GitHub Issues')
    if tracker['type'] == 'github':
        require(re.fullmatch(r'[\w.-]+/[\w.-]+', tracker['repo']), 'tracker.repo 须为 owner/repo')
    else:
        require(project_path(root, tracker['path']) != root, 'Markdown 任务须有仓库内的目录')
    require(set(config['labels']) == set(LABELS) and all(config['labels'].values()), '须记录五个分类角色的标签')
    require(len(set(config['labels'].values())) == len(LABELS), '分类标签必须互不相同')
    for name in ('glossary', 'adr'):
        project_path(root, config['domain'][name])
    shared = config['shared']
    sha(shared['commit'])
    require(shared['source'] and not shared['source'].startswith('-'), '共享来源无效')
    require(shared['directories'] and all(re.fullmatch(r'skills/[\w-]+(?:/[\w-]+)*', name)
                                          for name in shared['directories']), '共享范围须为 skills 下的目录')
    return config


def preview(root, changes):
    old = load(root) if (root / CONFIG).is_file() else None
    require(not (set(changes) - {'project', 'location', 'target', 'tools', 'commands', 'finish', 'workflow', 'defaults',
                                 'tracker', 'labels', 'domain', 'shared', 'prerequisites', 'clarifications'}), '配置含未知字段')
    if old:
        require(not (set(changes) & {'tracker', 'labels', 'domain', 'project', 'location'}),
                '已有统一记录位置。迁移任务记录须单独进行。')
        proposed = {**old, **changes}
        for field in ('tools', 'defaults', 'commands', 'shared'):
            if field in changes:
                proposed[field] = {**old[field], **changes[field]}
        if 'tools' in changes:
            require(all('enabled' not in patch for patch in changes['tools'].values()), '工具停用使用 retire-plan')
            for name, patch in changes['tools'].items():
                proposed['tools'][name] = {**old['tools'].get(name, {}), **patch}
    else:
        found = discover(root)
        require(not found['setup_questions'] or bool(changes.get('clarifications')), '先澄清已有约定：' + '；'.join(found['setup_questions']))
        target = changes.get('target')
        require(target in WORKFLOWS, '确定交付类型 target（web、local、skill）')
        workflow, finish = WORKFLOWS[target]
        tools = changes.get('tools', {})
        only_tool = next(iter(tools)) if len(tools) == 1 else None
        proposed = {'schema': 1, 'initialization_approvals': 1, 'prerequisites': [], 'clarifications': [],
                    'entry': ENTRY,
                    'workflow': workflow, 'finish': finish,
                    'tracker': {'type': 'markdown', 'path': '.scratch'}, 'labels': dict(zip(LABELS, LABELS)),
                    'domain': {'glossary': 'GLOSSARY.md', 'adr': 'docs/adr'},
                    **found['conventions'], **changes,
                    'shared': {'source': SOURCE, 'commit': COMMIT, 'directories': DIRECTORIES, **changes.get('shared', {})}}
        proposed.setdefault('defaults', dict.fromkeys(proposed['workflow'], only_tool))
        for field, value in found['conventions'].items():
            require(proposed[field] == value, f'配置与已有 {field} 文档冲突，先协调该文档中的约定')
    validated(root, proposed)
    plan = {'project_root': str(root), 'before': digest(old), 'setup_before': setup_snapshot(root) if old is None else None,
            'configuration': proposed,
            'diff': list(difflib.unified_diff(pretty(old).splitlines(), pretty(proposed).splitlines(),
                                             fromfile='saved', tofile='proposed', lineterm='')),
            'pending_tool_verification': [name for name, tool in proposed['tools'].items()
                                          if (old or {}).get('tools', {}).get(name) != tool]}
    return {**plan, 'approval': digest(plan)}


def approve(plan, token):
    require(token == plan.get('approval') == digest({k: v for k, v in plan.items() if k != 'approval'}),
            '批准码不匹配，请展示对应方案并取得用户批准')


def write_setup(root, config):
    policy_path = Path(__file__).resolve().parents[1] / 'docs' / 'sensitive-information.md'
    sensitive_information = policy_path.read_text(encoding='utf-8').strip()
    docs = root / 'docs' / 'agents'
    tracker = config['tracker']
    if tracker['type'] == 'github':
        tracker_steps = f"Issues 在 `{tracker['repo']}`。用 `gh issue view --repo {tracker['repo']} <issue>` 读取任务。对应 Issue 是唯一进度和结论位置。"
    else:
        tracker_steps = f"项目任务与结论在 `{tracker['path']}`，使用 Markdown 并通过 Git 同步。"
    labels = ['| Skill role | Label | 说明 |', '| --- | --- | --- |']
    labels += [f'| `{role}` | `{config["labels"][role]}` | {description} |' for role, description in LABELS.items()]
    domain = config['domain']
    files = {
        docs / 'issue-tracker.md': '# 任务记录\n\n' + tracker_steps + '\n',
        docs / 'triage-labels.md': '# 分类标签\n\n' + '\n'.join(labels) + '\n',
        docs / 'domain.md': f"# 领域文档\n\n阅读 `{domain['glossary']}` 与 `{domain['adr']}/` 中相关决策。",
    }
    for path, body in files.items():
        if not path.exists():
            atomic_write(path, body)
    write_instructions(root / 'AGENTS.md', sensitive_information)
    if (root / 'CLAUDE.md').is_file():
        write_instructions(root / 'CLAUDE.md', sensitive_information)


def write_instructions(instructions, sensitive_information):
    before = instructions.read_text(encoding='utf-8-sig') if instructions.exists() else ''
    sections = []
    if CONFIG not in before:
        pointer = ('## 项目共享 Skill\n\n'
                   f'用户说“用本项目的某个 Skill”或请你接手时，读取 `{CONFIG}` 和其中 `entry` 指向的 Skill。'
                   '用项目选定的同一提交解析子 Skill 与资源。`docs/agents/` 记录任务位置、分类标签和领域文档。\n')
        if '## Agent skills' not in before:
            pointer += ('\n## Agent skills\n\n- 任务记录见 `docs/agents/issue-tracker.md`。\n'
                        '- 分类标签见 `docs/agents/triage-labels.md`。\n- 领域文档见 `docs/agents/domain.md`。\n')
        sections.append(pointer.rstrip())
    if sensitive_information not in before:
        sections.append(sensitive_information)
    if sections:
        if before.strip():
            sections.insert(0, before.rstrip())
        atomic_write(instructions, '\n\n'.join(sections) + '\n')


def apply(root, plan, token):
    approve(plan, token)
    require(plan['project_root'] == str(root), '批准方案对应另一个项目目录')
    with lock(root / '.agent-code-dev.config-lock'):
        old = load(root) if (root / CONFIG).is_file() else None
        require(plan['before'] == digest(old), '配置已变化，请重新生成方案')
        config = validated(root, plan['configuration'])
        if old is None:
            require(plan['setup_before'] == setup_snapshot(root), '初始化依据已变化，请核对后重新生成方案')
            write_setup(root, config)
        atomic_write(root / CONFIG, pretty(config) + '\n')
    return {'configuration': config, 'approval_applied': 1}
