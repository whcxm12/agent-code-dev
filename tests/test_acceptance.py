import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / 'agent-code-dev.py'


class Acceptance(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / 'project'
        self.project.mkdir()

    def call(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, str(CLI), '--project', str(self.project), *map(str, args)],
            capture_output=True, encoding='utf-8', env={**os.environ,
                'AGENT_CODE_DEV_CACHE': str(self.root / 'cache'), 'PYTHONUTF8': '1', 'AGENT_CODE_DEV_EXECUTOR': 'fixture'},
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return json.loads(result.stdout if ok else result.stderr)

    def data(self, value, name='input.json'):
        path = self.root / name
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def init(self, tool='codex', target='skill', **overrides):
        choices = {'project': 'Demo', 'location': 'https://example.test/project.git',
                   'target': target, 'tools': {tool: {'access': 'checkout', 'writes': True}},
                   'commands': {'develop': 'edit', 'verify': 'test', 'deliver': 'share'},
                   **overrides}
        plan = self.call('plan', self.data(choices))
        self.assertFalse((self.project / '.agent-code-dev.json').exists())
        self.call('apply', self.data(plan, 'plan.json'), '--approve', plan['approval'])
        self.assertEqual(self.call('config')['initialization_approvals'], 1)
        return self.call('config')

    def change(self, **changes):
        plan = self.call('plan', self.data(changes))
        self.call('apply', self.data(plan, 'change.json'), '--approve', plan['approval'])
        return plan

    def test_one_approval_and_markdown_reuse(self):
        config = self.init()
        self.assertEqual(config['entry'], 'https://github.com/whcxm12/agent-code-dev/blob/v1.1.0/SKILL.md')
        self.assertEqual(config['tracker'], {'type': 'markdown', 'path': '.scratch'})
        self.assertEqual(config['defaults']['acceptance'], 'codex')
        self.assertEqual(config['shared']['directories'], ['skills/engineering', 'skills/productivity'])
        self.call('apply', self.root / 'plan.json', '--approve', 'invalid', ok=False)
        self.assertEqual(self.call('config'), config)

    def test_init_approval_is_bound_to_workspace_and_setup_docs(self):
        choices = {'project': 'Demo', 'location': 'https://example.test/project.git', 'target': 'skill',
                   'tools': {'codex': {'access': 'checkout'}},
                   'commands': {'develop': 'edit', 'verify': 'test', 'deliver': 'share'}}
        claude = self.project / 'CLAUDE.md'
        claude.write_text('# Existing instructions\n', encoding='utf-8')
        plan = self.call('plan', self.data(choices))
        approved = self.data(plan, 'plan.json')
        other = self.root / 'other'
        other.mkdir()
        original, self.project = self.project, other
        self.call('apply', approved, '--approve', plan['approval'], ok=False)
        self.project = original
        existing = '# Changed instructions\n\nSee `.agent-code-dev.json`.\n'
        claude.write_text(existing, encoding='utf-8')
        self.call('apply', approved, '--approve', plan['approval'], ok=False)
        self.init()
        policy = (CLI.parent / 'docs' / 'sensitive-information.md').read_text(encoding='utf-8').strip()
        claude_instructions = claude.read_text(encoding='utf-8')
        self.assertTrue(claude_instructions.startswith(existing))
        self.assertEqual(claude_instructions.count('.agent-code-dev.json'), 1)
        self.assertIn(policy, claude_instructions)
        agents_instructions = (self.project / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('.agent-code-dev.json', agents_instructions)
        self.assertIn(policy, agents_instructions)

    def git(self, *args, root=None):
        return subprocess.check_output(['git', '-c', 'core.longpaths=true', *args], cwd=root or self.project, text=True).strip()

    def commit(self, root=None, content='v1'):
        root = root or self.project
        if not (root / '.git').exists():
            self.git('init', '-q', root=root)
        (root / 'result.md').write_text(content, encoding='utf-8')
        self.git('add', 'result.md', root=root)
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.test', 'commit', '-qm', content, root=root)
        return self.git('rev-parse', 'HEAD', root=root)

    def event(self, task, kind, by, ok=True, **data):
        return self.call('record', task, kind, '--tool', by, self.data(data), ok=ok)

    def test_exact_version_handoff_requires_receiver(self):
        self.init()
        version = self.commit()
        self.event('one', 'assign', 'codex', phase='develop')
        self.event('one', 'version', 'codex', commit=version, artifact='result.md', notes='剩余验收')
        offer = self.event('one', 'offer', 'codex', commit=version, phase='acceptance', purpose='审核', next='核对结果')['event']['id']
        self.assertEqual(self.call('handoff', 'one', offer)['status'], '待同步')
        self.event('one', 'start', 'codex', handoff=offer, session='same', ok=False)
        self.event('one', 'read', 'codex', handoff=offer, environment='验收工作目录')
        handoff = self.call('handoff', 'one', offer)
        self.assertEqual(handoff['status'], '待交接')
        self.assertIn('敏感信息脱敏检查', handoff['prompt'])
        self.event('one', 'start', 'codex', handoff=offer, session='same')
        self.event('one', 'conclude', 'codex', handoff=offer, outcome='pass', notes='验收通过')
        self.assertEqual(self.call('task', 'one')['events'][-1]['data']['commit'], version)

    def test_pinned_skill_cache_recovery_and_dependency(self):
        upstream = self.root / 'upstream'
        upstream.mkdir()
        self.git('init', '-q', root=upstream)
        for directory, name in [('engineering', 'grill-with-docs'), ('engineering', 'domain-modeling'),
                                ('productivity', 'grilling'), ('engineering', 'code-review')]:
            folder = upstream / 'skills' / directory / name
            folder.mkdir(parents=True)
            (folder / 'SKILL.md').write_text(f'---\nname: {name}\n---\n{ name }', encoding='utf-8')
            if name == 'domain-modeling':
                (folder / 'ADR-FORMAT.md').write_text('ADR template', encoding='utf-8')
        self.git('add', 'skills', root=upstream)
        old = self.commit(upstream)
        source = self.root / 'available-later'
        self.init(shared={'source': str(source), 'commit': old})
        failure = self.call('skill', 'grill-with-docs', '--tool', 'codex', ok=False)
        self.assertEqual((failure['status'], failure['commit']), ('待验证', old))
        upstream.rename(source)
        first = self.call('skill', 'grill-with-docs', '--tool', 'codex')
        self.assertEqual((first['cache'], first['commit']), ('fetched', old))
        resource = self.call('skill', 'domain-modeling', '--tool', 'codex', '--resource', 'ADR-FORMAT.md')
        self.assertEqual((resource['cache'], resource['content']), ('reused', 'ADR template'))
        second_project = self.root / 'second-project'
        second_project.mkdir()
        original_project, self.project = self.project, second_project
        self.init(tool='openclaw', shared={'source': str(source), 'commit': old})
        self.assertEqual(self.call('skill', 'grilling', '--tool', 'openclaw')['cache'], 'reused')
        new = self.commit(source, 'new central version')
        self.change(shared={'commit': new})
        self.assertEqual(self.call('skill', 'grilling', '--tool', 'openclaw')['commit'], new)
        self.project = original_project
        self.assertEqual(self.call('skill', 'grilling', '--tool', 'codex')['commit'], old)
        self.assertEqual(self.call('skill', 'code-review', '--tool', 'codex', '--parallel-agents', 'no')['status'], '能力受限')

    def test_four_entry_profiles_three_delivery_goals(self):
        profiles = [('codex', 'skill'), ('kimi', 'local'), ('zoo', 'web'), ('openclaw', 'local')]
        for tool, target in profiles:
            with self.subTest(tool=tool):
                self.project = self.root / tool
                self.project.mkdir()
                config = self.init(tool, target)
                self.assertEqual(set(config['defaults'].values()), {tool})
                self.assertEqual('release' in config['workflow'], target == 'web')
                self.assertEqual(config['commands']['deliver'], 'share')
                self.assertEqual(config['finish'], {'skill': '实际调用通过', 'local': '本机验收通过', 'web': '经放行完成目标环境发布'}[target])
                self.assertEqual(self.call('inspect')['setup_questions'], [])
                self.assertEqual(self.call('skill', 'setup-matt-pocock-skills', '--tool', tool)['settings']['tracker']['type'], 'markdown')
                for phase in config['workflow']:
                    self.event('pipeline', 'assign', tool, phase=phase)
                    self.event('pipeline', 'finish', tool, notes='fixture phase completed')

    def test_separate_receiver_cannot_confirm_until_sync(self):
        self.init(tools={tool: {'access': 'checkout', 'writes': True} for tool in ('codex', 'openclaw')},
                  workflow=['requirements', 'review'], defaults={'requirements': 'codex', 'review': 'openclaw'})
        self.commit(content='starting state')
        self.git('add', '.agent-code-dev.json', 'AGENTS.md', 'docs')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.test', 'commit', '-qm', 'project configuration')
        receiver = self.root / 'receiver'
        self.git('clone', '-q', '--local', '--no-hardlinks', str(self.project), str(receiver))
        self.event('remote', 'assign', 'codex', phase='requirements')
        version = self.commit(content='requirements ready')
        self.event('remote', 'version', 'codex', commit=version, artifact='result.md', notes='cloud review pending')
        offer = self.offer('remote', version, phase='review')
        (receiver / '.scratch').mkdir()
        shutil.copyfile(self.project / '.scratch/remote.md', receiver / '.scratch/remote.md')
        self.project = receiver
        self.event('remote', 'read', 'openclaw', handoff=offer['id'], environment='other checkout', ok=False)
        self.assertEqual(self.call('handoff', 'remote', offer['id'])['status'], '待同步')
        self.git('fetch', '-q', 'origin')
        self.start('remote', offer, 'openclaw')
        writeback = self.event('remote', 'conclude', 'openclaw', handoff=offer['id'], outcome='pass', notes='checked exact source')
        self.assertEqual(writeback['writeback'], '.scratch/remote.md')
        self.assertEqual(self.call('task', 'remote')['events'][-1]['data']['commit'], version)

    def offer(self, task, commit, by='codex', phase='acceptance', **data):
        return self.event(task, 'offer', by, commit=commit, phase=phase, purpose='继续处理', next='按任务记录', **data)['event']

    def start(self, task, offer, tool, session='new'):
        self.event(task, 'read', tool, handoff=offer['id'], environment='独立验收端夹具')
        self.event(task, 'start', tool, handoff=offer['id'], session=session)

    def test_approval_scope_and_replay(self):
        effect_file = self.root / 'effects.jsonl'
        script = self.root / 'fixture.py'
        script.write_text('import json,sys\nfrom pathlib import Path\n'
                          'request=json.load(sys.stdin)\n'
                          'with Path(sys.argv[1]).open("a", encoding="utf-8") as f:\n'
                          '    f.write(json.dumps(request)+"\\n")\n'
                          'print("fixture receipt")\n', encoding='utf-8')
        adapter = {'argv': [sys.executable, str(script), str(effect_file)], 'executor': 'fixture'}
        self.init(target='web', tools={'codex': {'access': 'checkout', 'writes': True,
                  'adapters': dict.fromkeys(('dispatch', 'deploy', 'dispatch-deploy'), adapter)}})
        commit = self.commit()
        for task, mode in [('ordinary', 'dispatch'), ('manual', 'deploy'), ('combined', 'dispatch-deploy')]:
            self.event(task, 'assign', 'codex', phase='develop')
            self.event(task, 'version', 'codex', commit=commit, artifact='result.md', notes='release fixture')
            offer = self.offer(task, commit, phase='acceptance' if mode == 'dispatch' else 'release')
            if mode == 'deploy':
                self.start(task, offer, 'codex')
            else:
                self.event(task, 'read', 'codex', handoff=offer['id'], environment='fixture')
            old = effect_file.read_text(encoding='utf-8') if effect_file.exists() else ''
            options = [] if mode == 'dispatch' else ['--environment', 'production-fixture', '--action', 'deploy exact Git SHA']
            plan = self.call('action-plan', task, offer['id'], mode, *options)
            path = self.data(plan, 'approved.json')
            self.call('execute', path, '--approve', 'bad', ok=False)
            self.assertEqual(effect_file.read_text(encoding='utf-8') if effect_file.exists() else '', old)
            self.call('execute', path, '--approve', plan['approval'])
            self.call('execute', path, '--approve', plan['approval'], ok=False)
            actual = effect_file.read_text(encoding='utf-8')
            self.assertEqual(len(actual.splitlines()), len(old.splitlines()) + 1)
            request = json.loads(actual.splitlines()[-1])
            self.assertEqual(tuple(request[k] for k in ('task', 'version', 'recipient', 'purpose')), (task, commit, 'codex', '继续处理'))
            self.assertEqual(request.get('environment'), 'production-fixture' if options else None)
            self.assertEqual(request.get('action'), 'deploy exact Git SHA' if options else None)
        self.event('stale', 'assign', 'codex', phase='develop')
        self.event('stale', 'version', 'codex', commit=commit, artifact='result.md', notes='stale release fixture')
        offer = self.offer('stale', commit, phase='release')
        self.start('stale', offer, 'codex')
        plan = self.call('action-plan', 'stale', offer['id'], 'deploy', '--environment', 'fixture', '--action', 'deploy')
        self.event('stale', 'finish', 'codex', notes='withdrawn before execution')
        self.event('stale', 'assign', 'codex', phase='release')
        self.call('execute', self.data(plan), '--approve', plan['approval'], ok=False)
        self.assertEqual(len(effect_file.read_text(encoding='utf-8').splitlines()), 3)

    def test_original_developer_and_reviewer_receive_rework(self):
        tools = {tool: {'access': 'checkout', 'writes': True} for tool in ('codex', 'kimi', 'zoo', 'openclaw')}
        self.init(tools=tools, defaults={'requirements': 'codex', 'develop': 'codex', 'acceptance': 'zoo'})
        v1 = self.commit()
        self.event('fix', 'assign', 'codex', phase='develop')
        self.event('fix', 'version', 'codex', commit=v1, artifact='result.md', notes='ready to review')
        before = self.offer('fix', v1)
        self.start('fix', before, 'zoo')
        failed = self.event('fix', 'conclude', 'zoo', handoff=before['id'], outcome='fail', notes='wrong result',
                            failed_items='result', reproduction='read result.md')['event']['id']
        self.change(defaults={'develop': 'kimi', 'acceptance': 'openclaw'})
        returned = self.offer('fix', v1, 'zoo', 'develop', route='return', rejection=failed)
        self.assertEqual(returned['data']['to'], 'codex')
        self.start('fix', returned, 'codex')
        v2 = self.commit(content='v2')
        self.event('fix', 'version', 'codex', commit=v2, artifact='result.md', notes='fixed result', fixes=failed)
        retest = self.offer('fix', v2, route='retest', rejection=failed)
        self.assertEqual(retest['data']['to'], 'zoo')
        self.start('fix', retest, 'zoo')
        self.event('fix', 'conclude', 'zoo', handoff=retest['id'], outcome='pass', notes='fixed', retested='result')
        results = [event['data'] for event in self.call('task', 'fix')['events'] if event['kind'] == 'conclude']
        self.assertEqual([(d['commit'], d['outcome']) for d in results], [(v1, 'fail'), (v2, 'pass')])

    def test_requirement_change_and_both_review_sessions(self):
        self.init(target='web')
        v1 = self.commit()
        self.event('req', 'assign', 'codex', phase='requirements')
        self.event('req', 'version', 'codex', commit=v1, artifact='result.md', notes='baseline')
        old = self.offer('req', v1, phase='review')
        self.start('req', old, 'codex', session='same')
        self.event('req', 'conclude', 'codex', handoff=old['id'], outcome='pass', notes='approved')
        self.event('req', 'finish', 'codex', notes='review closed')
        self.event('req', 'assign', 'codex', phase='requirements')
        v2 = self.commit(content='v2')
        change = self.event('req', 'version', 'codex', commit=v2, artifact='result.md', notes='changed',
                            supersedes=v1, impact='update develop and acceptance for this task')['event']
        self.assertEqual(change['data']['review_status'], '待复审')
        self.event('req', 'offer', 'codex', commit=v2, phase='develop', purpose='skip review', next='develop', ok=False)
        followup = self.offer('req', v2, phase='review')
        self.start('req', followup, 'codex')
        self.event('req', 'conclude', 'codex', handoff=followup['id'], outcome='pass', notes='new approval')
        results = [event['data']['commit'] for event in self.call('task', 'req')['events'] if event['kind'] == 'conclude']
        self.assertEqual(results, [v1, v2])

    def test_add_transfer_retire_and_keep_other_work(self):
        self.init()
        version = self.commit()
        for task in ('transfer', 'finish-here'):
            self.event(task, 'assign', 'codex', phase='develop')
            self.event(task, 'version', 'codex', commit=version, artifact='result.md', notes='existing work')
        before = self.call('task', 'transfer')
        self.change(tools={'kimi': {'access': 'checkout', 'writes': True}, 'zoo': {'access': 'checkout', 'writes': True}},
                    defaults={'develop': 'kimi'})
        self.assertEqual(self.call('task', 'transfer'), before)
        self.assertEqual(self.call('tools-status')['zoo']['status'], '已配置，待验证')
        self.event('transfer', 'verify-tool', 'kimi', commit=version, environment='fixture')
        self.assertEqual(self.call('tools-status')['kimi']['status'], '已验证')
        transfer = self.offer('transfer', version, phase='develop', route='transfer', to='kimi')
        self.start('transfer', transfer, 'kimi')
        v2 = self.commit(content='contribution from kimi')
        self.event('transfer', 'version', 'kimi', commit=v2, artifact='result.md', notes='continued')
        self.event('new', 'assign', 'kimi', phase='develop')
        affected = self.call('retire-preview', 'codex')
        self.assertEqual(list(affected['active_tasks']), ['finish-here'])
        decisions = {'tasks': {'finish-here': 'finish'}, 'defaults': {'requirements': 'kimi', 'acceptance': None}}
        plan = self.call('retire-plan', 'codex', self.data(decisions))
        self.call('apply', self.data(plan), '--approve', plan['approval'])
        self.event('finish-here', 'finish', 'codex', notes='existing assignment completed')
        self.assertEqual([event['tool'] for event in self.call('task', 'transfer')['events'] if event['kind'] == 'version'],
                         ['codex', 'kimi'])

    def test_read_only_probe_and_retirement_transfer_bind_latest_version(self):
        self.init()
        self.change(tools={'kimi': {'access': 'checkout', 'writes': False}}, defaults={'acceptance': 'kimi'})
        v1 = self.commit()
        self.event('work', 'assign', 'codex', phase='develop')
        self.event('work', 'version', 'codex', commit=v1, artifact='result.md', notes='first draft')
        probe = self.event('work', 'verify-tool', 'kimi', commit=v1, environment='read-only fixture')
        self.event('work', 'acknowledge-tool', 'codex', **probe['evidence'])
        self.assertEqual(self.call('tools-status')['kimi']['status'], '已验证')
        old = self.offer('work', v1, phase='develop', route='transfer', to='kimi')
        self.event('work', 'read', 'kimi', handoff=old['id'], environment='fixture')
        v2 = self.commit(content='second draft')
        self.event('work', 'version', 'codex', commit=v2, artifact='result.md', notes='latest draft')
        self.event('work', 'start', 'kimi', handoff=old['id'], session='new', ok=False)
        offer = self.offer('work', v2, phase='develop', route='transfer', to='kimi')
        self.event('work', 'read', 'kimi', handoff=offer['id'], environment='fixture')
        decisions = {'tasks': {'work': offer['id']}, 'defaults': {'requirements': None, 'develop': 'kimi'}}
        plan = self.call('retire-plan', 'codex', self.data(decisions))
        self.call('apply', self.data(plan), '--approve', plan['approval'])
        self.assertEqual(self.call('config')['retired_work']['codex']['work'], offer['id'])
        self.event('work', 'finish', 'codex', notes='attempt to finish transferred work', ok=False)
        self.event('work', 'start', 'kimi', handoff=offer['id'], session='new')
        self.assertEqual(self.call('task', 'work')['assignment']['tool'], 'kimi')

    def test_repeat_apply_updates_only_requested_release_configuration(self):
        first = self.init(target='web')
        self.event('existing', 'assign', 'codex', phase='develop')
        before = self.call('task', 'existing')
        self.change(tools={'openclaw': {'access': 'checkout'}}, defaults={'release': 'openclaw'})
        after = self.call('config')
        self.assertEqual(after['initialization_approvals'], 1)
        self.assertEqual({k for k in first if first[k] != after[k]}, {'defaults', 'tools'})
        self.assertEqual({k for k in first['defaults'] if first['defaults'][k] != after['defaults'][k]}, {'release'})
        self.assertEqual(self.call('task', 'existing'), before)
