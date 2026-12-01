import base64
import json
import re
from datetime import datetime, timezone
from uuid import uuid4

from .common import atomic_write, cache_root, digest, identifier, lock, pretty, project_path, run, require


MARKER = re.compile(r'^<!-- acd-event:([A-Za-z0-9+/=]+) -->$', re.MULTILINE)
GITHUB_WRITERS = {'OWNER', 'MEMBER', 'COLLABORATOR'}


def decode(text):
    return [json.loads(base64.b64decode(raw)) for raw in MARKER.findall(text)]


def chain(events):
    accepted = []
    conflicts = []
    accepted_ids = set()
    previous = None
    for event in events:
        if event['id'] in accepted_ids:
            continue
        if event['after'] != previous:
            conflicts.append(event)
            continue
        accepted.append(event)
        accepted_ids.add(event['id'])
        previous = event['id']
    return {'events': accepted, 'conflicts': conflicts}


class Ledger:
    def __init__(self, root, config):
        self.root = root
        self.repo = config['tracker'].get('repo') if config['tracker']['type'] == 'github' else None
        self.directory = None if self.repo else project_path(root, config['tracker']['path'])

    def number(self, task):
        require(re.fullmatch(r'[1-9][0-9]*', task), 'GitHub 任务须使用 Issue 编号')
        return task

    def file(self, task):
        for part in task.split('/'):
            identifier(part)
        return project_path(self.directory, f'{task}.md')

    def location(self, task):
        if self.repo:
            return f'https://github.com/{self.repo}/issues/{self.number(task)}'
        return self.file(task).relative_to(self.root).as_posix()

    def comments(self, task=None):
        issue = f'{self.number(task)}/' if task else ''
        raw = run(['gh', 'api', '--paginate', '--slurp', f'repos/{self.repo}/issues/{issue}comments?per_page=100'], self.root)
        trusted = [comment for page in json.loads(raw) for comment in page if comment['author_association'] in GITHUB_WRITERS]
        return sorted(trusted, key=lambda comment: comment['id'])

    def history(self, task):
        if self.repo:
            self.number(task)
            run(['gh', 'issue', 'view', task, '--repo', self.repo, '--json', 'url'], self.root)
            return chain([event for comment in self.comments(task) for event in decode(comment['body'])])
        path = self.file(task)
        return chain(decode(path.read_text(encoding='utf-8-sig')) if path.exists() else [])

    def read(self, task):
        return self.history(task)['events']

    def all(self):
        if self.repo:
            grouped = {}
            for comment in self.comments():
                events = decode(comment['body'])
                if events:
                    task = comment['issue_url'].rsplit('/', 1)[-1]
                    grouped.setdefault(task, []).extend(events)
            return {task: chain(events)['events'] for task, events in grouped.items()}
        grouped = {}
        for path in self.directory.rglob('*.md'):
            events = decode(path.read_text(encoding='utf-8-sig'))
            if events:
                grouped[path.relative_to(self.directory).with_suffix('').as_posix()] = chain(events)['events']
        return grouped

    def guard(self, task):
        if self.repo:
            return lock(cache_root() / 'issue-locks' / digest(self.location(task)))
        return lock(self.file(task).with_suffix('.lock'))

    def append(self, task, previous, kind, actor, data, event_id=None):
        event = {'id': event_id or uuid4().hex, 'after': previous[-1]['id'] if previous else None,
                 'kind': kind, 'tool': actor, 'data': data, 'time': datetime.now(timezone.utc).isoformat()}
        payload = base64.b64encode(pretty(event).encode()).decode()
        # Indent the JSON so arbitrary notes cannot close a Markdown code fence or mention another user.
        body = '\n\n'.join([f'### {kind} · {actor} · {event["time"]} · `{event["id"]}`',
                             '\n'.join('    ' + line for line in pretty(data).splitlines()),
                             f'<!-- acd-event:{payload} -->']) + '\n'
        if self.repo:
            self.number(task)
            location = run(['gh', 'issue', 'comment', task, '--repo', self.repo, '--body-file', '-'], self.root, body)
            applied = any(entry['id'] == event['id'] for entry in self.read(task))
            require(applied, f'Issue 并发变更：本次记录保留在 {location}，未应用。核对 task 后决定是否重试。')
        else:
            path = self.file(task)
            previous_text = path.read_text(encoding='utf-8-sig') if path.exists() else f'# 任务 {task}\n'
            atomic_write(path, previous_text.rstrip() + '\n\n' + body)
            location = self.location(task)
        return {'event': event, 'writeback': location}
