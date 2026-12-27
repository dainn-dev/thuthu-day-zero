"""Version and execute Thuthu-authored strategy code, never on the host interpreter."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

SEED = '''def plan(context):
    if context['entry_count'] == 0:
        return 'Chọn một vấn đề cụ thể, ưu tiên kiểm chứng nhu cầu trước khi làm sản phẩm.'
    return 'Tiếp nối phép thử gần nhất. Đề xuất một bản mẫu nhỏ và một tiêu chí để biết khi nào nên dừng.'
'''
MAX_SOURCE = 12000
RULES = ('Mô-đun chiến lược dùng Python giới hạn: đúng một hàm def plan(context), trả về chuỗi tiếng Việt '
         'dài 1–1500 ký tự. context gồm entry_count (số mục gần đây) và annual_totals (chuỗi tổng hợp). '
         'Chỉ dùng phép tính, điều kiện, vòng lặp, danh sách/từ điển và các hàm cơ bản '
         'len, str, int, min, max, sum, sorted, range, enumerate, abs, round, bool, any, all. '
         'Không import, không gọi phương thức, không truy cập tệp hoặc mạng.')

BOOTSTRAP = r'''
import ast, json, resource, sys
resource.setrlimit(resource.RLIMIT_CPU,(2,2))
resource.setrlimit(resource.RLIMIT_AS,(160*1024**2,160*1024**2))
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
data=json.load(sys.stdin)
source=data['source']
tree=ast.parse(source, filename='<strategy>')
names=('len','str','int','min','max','sum','sorted','range','enumerate','abs','round','bool','any','all')
allowed=set('Module FunctionDef arguments arg Return Name Load Store Constant If IfExp Assign AugAssign BinOp UnaryOp BoolOp Compare Subscript Slice List Tuple Dict Set For Break Continue Pass Call keyword Add Sub Mult Div FloorDiv Mod Pow UAdd USub And Or Not Eq NotEq Lt LtE Gt GtE In NotIn JoinedStr FormattedValue'.split())
assert len(tree.body)==1 and isinstance(tree.body[0],ast.FunctionDef)
fn=tree.body[0]
assert fn.name=='plan' and not fn.decorator_list and fn.returns is None
args=fn.args
assert [a.arg for a in args.args]==['context'] and args.args[0].annotation is None
assert not (args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults)
for node in ast.walk(tree):
    assert type(node).__name__ in allowed
    assert not isinstance(node,ast.FunctionDef) or node is fn
    if isinstance(node,ast.Name): assert not node.id.startswith('_')
    if isinstance(node,ast.Call): assert isinstance(node.func,ast.Name) and node.func.id in names
scope={'__builtins__':{n:getattr(__import__('builtins'),n) for n in names}}
exec(compile(tree,'<strategy>','exec'),scope)
results=[]
for case in data['cases']:
    value=scope['plan'](case)
    assert type(value) is str and 1 <= len(value.strip()) <= 1500 and '\x00' not in value
    results.append(value.strip())
print(json.dumps(results))
'''


def evaluate(source, cases):
    if not isinstance(source, str) or not 1 <= len(source) <= MAX_SOURCE or '\x00' in source:
        raise RuntimeError('Invalid strategy source size or format.')
    command = [
        '/usr/bin/bwrap', '--unshare-all', '--clearenv', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
        '--ro-bind', '/usr/lib/python3.12', '/usr/lib/python3.12',
        '--ro-bind', '/usr/lib/aarch64-linux-gnu', '/usr/lib/aarch64-linux-gnu',
        '--ro-bind', '/usr/lib/ld-linux-aarch64.so.1', '/usr/lib/ld-linux-aarch64.so.1',
        '--ro-bind', '/usr/bin/python3.12', '/usr/bin/python3.12',
        '--symlink', 'usr/lib', '/lib', '--remount-ro', '/', '--chdir', '/',
        '/usr/bin/python3.12', '-I', '-S', '-c', BOOTSTRAP,
    ]
    try:
        result = subprocess.run(command, input=json.dumps({'source': source, 'cases': cases}),
                                text=True, encoding='utf-8', stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=5, env={})
        values = json.loads(result.stdout) if result.returncode == 0 else None
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        raise RuntimeError('Strategy sandbox unavailable or update timed out.') from exc
    if not isinstance(values, list) or len(values) != len(cases) or any(not isinstance(v, str) for v in values):
        raise RuntimeError('Strategy rejected by sandbox or output checks.')
    return values


def version(source):
    return hashlib.sha256(source.encode('utf-8')).hexdigest()


def load(state):
    pointer = state / 'active.json'
    if not pointer.exists():
        return 'seed', None
    data = json.loads(pointer.read_text(encoding='utf-8'))
    for v in (data['active'], data['previous']):
        if v is not None and v != 'seed' and not re.fullmatch('[a-f0-9]{64}', v):
            raise RuntimeError('Invalid strategy version pointer.')
    if data['active'] is None:
        raise RuntimeError('No active strategy version.')
    return data['active'], data['previous']


def write_pointer(state, active, previous):
    state.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=state, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump({'active': active, 'previous': previous}, f)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(state / 'active.json')
        finally:
            tmp.unlink(missing_ok=True)


def read_source(state, release):
    if release == 'seed':
        return SEED
    source = (state / (release + '.py')).read_text(encoding='utf-8')
    if version(source) != release:
        raise RuntimeError('Strategy version does not match its saved source.')
    return source


def guidance(state, context):
    active, previous = load(state)
    for choice in dict.fromkeys((active, previous, 'seed')):
        if choice is None:
            continue
        try:
            source = read_source(state, choice)
            result, = evaluate(source, [context])
        except (RuntimeError, OSError, ValueError):
            continue
        if choice != active:
            write_pointer(state, choice, 'seed' if choice != 'seed' else None)
        return choice, source, result
    raise RuntimeError('No usable strategy; no unsafe fallback execution.')


def accept(state, source, context):
    active, _ = load(state)
    if source == read_source(state, active):
        return active
    cases = [{'entry_count': 0, 'annual_totals': ''}, {'entry_count': 5, 'annual_totals': '500,000,000 VND'}, context]
    evaluate(source, cases)
    release = version(source)
    state.mkdir(mode=0o700, exist_ok=True)
    path = state / (release + '.py')
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as f:
            f.write(source)
            f.flush()
            os.fsync(f.fileno())
    elif read_source(state, release) != source:
        raise RuntimeError('Existing version does not match the candidate.')
    write_pointer(state, release, active)
    return release


def rollback(state):
    active, previous = load(state)
    if previous is None:
        raise RuntimeError('No previous strategy to restore.')
    evaluate(read_source(state, previous), [{'entry_count': 0, 'annual_totals': ''}])
    write_pointer(state, previous, active)
    return previous
