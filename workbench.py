"""Bounded workbench for the owner and Thuthu; never runs a host shell."""
import html.parser
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent / 'workspace'
SOURCES = {
    'python': 'https://docs.python.org/3/tutorial/index.html',
    'postgres': 'https://www.postgresql.org/docs/16/index.html',
    'sqlite': 'https://www.sqlite.org/docs.html',
    'telegram': 'https://core.telegram.org/bots/api',
}
MAX_FILE = 16000
MAX_FILES = 80
UTILS = ('cat', 'ls', 'grep', 'sed', 'head', 'tail', 'wc', 'sort', 'uniq', 'cut', 'tr', 'mkdir', 'touch', 'rm', 'cp', 'mv', 'sha256sum', 'date')
HELP = ('/tools — công cụ\n/ls — liệt kê workspace\n/read ten.txt — đọc tệp\n'
        '/write ten.txt nội dung — ghi tệp\n/bash lệnh — Bash offline, workspace chỉ đọc, /tmp ghi được\n'
        '/web python|postgres|sqlite|telegram — đọc tài liệu công khai\n'
        '/toolchat câu hỏi — cho Thuthu chọn một công cụ trong workspace rồi trả lời\n'
        '/claude câu hỏi — chạy một lượt Claude riêng qua 9Router, không gọi đệ quy.')


def workspace():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    info = ROOT.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise RuntimeError('Workspace phải là thư mục riêng.')
    return ROOT


def filename(name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', name):
        raise RuntimeError('Tên tệp không hợp lệ; chỉ cho phép tên đơn trong workspace.')
    return workspace() / name


def list_files():
    return sorted(p.name for p in workspace().iterdir() if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}', p.name)
                  and stat.S_ISREG(p.lstat().st_mode))[:MAX_FILES]


def read(name):
    fd = os.open(filename(name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise RuntimeError('Chỉ đọc tệp văn bản thường.')
        value = f.read(MAX_FILE + 1)
    if len(value) > MAX_FILE:
        raise RuntimeError('Tệp vượt giới hạn.')
    return value.decode('utf-8')


def write(name, text):
    path = filename(name)
    if not isinstance(text, str) or not text or '\x00' in text or len(text.encode('utf-8')) > MAX_FILE:
        raise RuntimeError('Nội dung cần là văn bản dưới 16 KB.')
    if path.name not in list_files() and len(list_files()) >= MAX_FILES:
        raise RuntimeError('Workspace đã đủ số tệp.')
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    return f'Đã lưu {name} vào workspace.'


def bash(script):
    if not isinstance(script, str) or not 1 <= len(script) <= 3000 or '\x00' in script:
        raise RuntimeError('Lệnh Bash tối đa 3.000 ký tự.')
    # RLIMIT_NPROC counts all threads for the host UID, including the phone UI.
    command = ['/usr/bin/prlimit', '--core=0', '--cpu=3', '--fsize=65536', '--nproc=512', '--as=134217728', '--',
               '/usr/bin/bwrap', '--unshare-all', '--unshare-user', '--unshare-pid', '--unshare-net',
               '--disable-userns', '--clearenv',
               '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
               '--ro-bind', '/usr/lib/aarch64-linux-gnu', '/usr/lib/aarch64-linux-gnu',
               '--ro-bind', '/usr/lib/ld-linux-aarch64.so.1', '/usr/lib/ld-linux-aarch64.so.1',
               '--symlink', 'usr/lib', '/lib', '--ro-bind', '/usr/bin/bash', '/bin/bash']
    for tool in UTILS:
        command += ['--ro-bind', '/usr/bin/' + tool, '/bin/' + tool]
    command += ['--ro-bind', str(workspace()), '/work', '--size', '16777216', '--tmpfs', '/tmp',
                '--remount-ro', '/', '--setenv', 'PATH', '/bin', '--setenv', 'HOME', '/tmp',
                '--chdir', '/work', '/bin/bash', '--noprofile', '--norc', '-c', script]
    with tempfile.TemporaryFile() as stream:
        try:
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                    env={}, timeout=7)
        except subprocess.TimeoutExpired:
            raise RuntimeError('Bash vượt thời gian chạy.') from None
        stream.seek(0)
        value = stream.read(6000).decode('utf-8', 'replace')
    return f'Bash exit {result.returncode}\n' + value


class Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.trash = 0
        self.bits = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.trash += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.trash = max(0, self.trash - 1)

    def handle_data(self, data):
        if not self.trash:
            self.bits.append(data)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def web(source):
    if source not in SOURCES:
        raise RuntimeError('Nguồn không được cấu hình; chọn: ' + ', '.join(SOURCES))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(SOURCES[source], headers={'User-Agent': 'DocumentationClient/1.0'})
    try:
        with opener.open(request, timeout=8) as response:
            if response.headers.get_content_type() != 'text/html':
                raise RuntimeError('Nguồn không trả về HTML.')
            parsed = Text()
            parsed.feed(response.read(160000).decode('utf-8', 'replace'))
    except (TimeoutError, urllib.error.URLError) as exc:
        raise RuntimeError('Không đọc được nguồn tài liệu.') from exc
    return SOURCES[source] + '\n' + ' '.join(' '.join(parsed.bits).split())[:4500]


def output(text):
    return ''.join(c if c.isprintable() or c in '\n\t' else '?' for c in text)[:6000]


def action(value, allow_bash=False):
    if not isinstance(value, dict) or not isinstance(value.get('op'), str):
        raise RuntimeError('Không nhận diện được thao tác.')
    op = value['op']
    if op == 'list':
        return '\n'.join(list_files()) or '(workspace trống)'
    if op == 'read':
        return output(read(value.get('name')))
    if op == 'write':
        return write(value.get('name'), value.get('text'))
    if op == 'web' and isinstance(value.get('source'), str):
        return output(web(value['source']))
    if op == 'bash' and allow_bash:
        return output(bash(value.get('script')))
    raise RuntimeError('Thao tác không được cấp quyền trong chế độ này.')
