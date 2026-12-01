import base64
import json
import re
from contextlib import nullcontext
from datetime import datetime, timezone
from uuid import uuid4

from .common import atomic_write, identifier, lock, pretty, project_path, run, require


MARKER = re.compile(r'^<!-- acd-event:([A-Za-z0-9+/=]+) -->$', re.MULTILINE)


def decode(text):
    return [json.loads(base64.b64decode(raw)) for raw in MARKER.findall(text)]


def chain(events):
    previous = None
    for event in events:
        require(event['after'] == previous, '任务记录存在并发分支，请在原任务位置核对并协调后续操作')
        previous = event['id']
    return events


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
        return (comment for page in json.loads(raw) for comment in page)

    def read(self, task):
        if self.repo:
            self.number(task)
            run(['gh', 'issue', 'view', task, '--repo', self.repo, '--json', 'url'], self.root)
            return chain([event for comment in self.comments(task) for event in decode(comment['body'])])
        path = self.file(task)
        return chain(decode(path.read_text(encoding='utf-8-sig')) if path.exists() else [])

    def all(self):
        if self.repo:
            grouped = {}
            for comment in self.comments():
                events = decode(comment['body'])
                if events:
                    task = comment['issue_url'].rsplit('/', 1)[-1]
                    grouped.setdefault(task, []).extend(events)
            return {task: chain(events) for task, events in grouped.items()}
        grouped = {}
        for path in self.directory.rglob('*.md'):
            events = decode(path.read_text(encoding='utf-8-sig'))
            if events:
                grouped[path.relative_to(self.directory).with_suffix('').as_posix()] = chain(events)
        return grouped

    def guard(self, task):
        return nullcontext() if self.repo else lock(self.file(task).with_suffix('.lock'))

    def append(self, task, previous, kind, actor, data):
        event = {'id': uuid4().hex, 'after': previous[-1]['id'] if previous else None,
                 'kind': kind, 'tool': actor, 'data': data, 'time': datetime.now(timezone.utc).isoformat()}
        payload = base64.b64encode(pretty(event).encode()).decode()
        # Indent the JSON so arbitrary notes cannot close a Markdown code fence or mention another user.
        body = '\n\n'.join([f'### {kind} · {actor} · {event["time"]} · `{event["id"]}`',
                             '\n'.join('    ' + line for line in pretty(data).splitlines()),
                             f'<!-- acd-event:{payload} -->']) + '\n'
        if self.repo:
            self.number(task)
            location = run(['gh', 'issue', 'comment', task, '--repo', self.repo, '--body-file', '-'], self.root, body)
        else:
            path = self.file(task)
            previous_text = path.read_text(encoding='utf-8-sig') if path.exists() else f'# 任务 {task}\n'
            atomic_write(path, previous_text.rstrip() + '\n\n' + body)
            location = self.location(task)
        return {'event': event, 'writeback': location}
