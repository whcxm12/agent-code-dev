import hashlib
import json
import os
import re
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


class Error(Exception):
    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


def require(condition, message):
    if not condition:
        raise Error(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def pretty(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def digest(data):
    return hashlib.sha256(pretty(data).encode()).hexdigest()


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(text)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.mkdir()
    except FileExistsError as exc:
        raise Error(f'已有操作占用 {path}。确认先前进程退出后再恢复操作。') from exc
    try:
        yield
    finally:
        path.rmdir()


def project_path(root, value):
    relative = Path(value)
    path = (root / relative).resolve()
    require(not relative.is_absolute() and '..' not in relative.parts and path.is_relative_to(root),
            f'需要项目相对路径：{value}')
    return path


def run(argv, cwd=None, stdin=None, *, strip=True):
    if argv[0] == 'git' and os.name == 'nt':
        argv = ['git', '-c', 'core.longpaths=true', *argv[1:]]
    try:
        result = subprocess.run(argv, cwd=cwd, input=stdin, capture_output=True,
                                encoding='utf-8', errors='replace', timeout=120,
                                env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'Never',
                                     'GH_PROMPT_DISABLED': '1'})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error(f'无法完成 {argv[0]} 操作：{exc.__class__.__name__}') from exc
    if result.returncode:
        raise Error(f'{argv[0]} 操作失败', exit_code=result.returncode, diagnostic=result.stderr.strip())
    return result.stdout.strip() if strip else result.stdout


def cache_root():
    default = Path(os.getenv('LOCALAPPDATA') or os.getenv('XDG_CACHE_HOME') or Path.home() / '.cache') / 'agent-code-dev'
    return Path(os.getenv('AGENT_CODE_DEV_CACHE') or default).resolve()


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', value),
            '版本必须是完整的小写 Git 提交 SHA')
    return value


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}', value),
            f'标识无效：{value}')
    return value
