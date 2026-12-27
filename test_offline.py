"""Run on the phone with python3 -I test_offline.py. No live model or journal writes."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
import uuid
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('dayzero', Path(__file__).with_name('dayzero.py'))
dz = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dz)


class OfflineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        cli = root / 'fake-model'
        overrides = patch.multiple(dz, ROOT=root, DIAL=root / 'live.enabled', CLAUDE=cli)
        overrides.start()
        self.addCleanup(overrides.stop)
        workspace = patch.object(dz.workbench, 'ROOT', root / 'workspace')
        workspace.start()
        self.addCleanup(workspace.stop)
        self.assertEqual(dz.CLAUDE, cli)  # No production tools are used in tests.
        self.cli = cli
        self.write_stub('print(json.dumps({"subtype":"success", "result":"Mầm cây"}))')
        dz.DIAL.touch()
        # Test schema is random and only dropped after successful creation.
        schema = 'test_' + uuid.uuid4().hex
        sql = dz.sql
        sql(f'CREATE SCHEMA {schema};')
        self.addCleanup(sql, f'DROP SCHEMA {schema} CASCADE;')
        scoped = patch.object(dz, 'sql', lambda q: sql(f'SET search_path={schema};\n' + q))
        scoped.start()
        self.addCleanup(scoped.stop)
        dz.init()

    def write_stub(self, action):
        self.cli.write_text('''#!/usr/bin/python3 -I
import json,sys,time
args = sys.argv
assert '--safe-mode' in args and '--strict-mcp-config' in args
assert args[args.index('--tools') + 1] == ''
assert '--max-budget-usd' not in args
prompt = sys.stdin.read()
assert 'Past entries' in prompt
''' + action + '\n', encoding='utf-8')
        os.chmod(self.cli, 0o700)

    def test_round_trip_and_daily_limit(self):
        dz.insert('test', 'not a memory')
        dz.run(True)
        self.assertEqual([row['body'] for row in dz.journal()], ['Mầm cây'])
        with self.assertRaisesRegex(RuntimeError, 'already used'):
            dz.run(True)

    def test_automatic_and_ledger(self):
        dz.record('revenue', 2000000, 'private-reference')
        dz.record('refund', 100000, 'refund-001')
        dz.record('cost', 250000, 'cost-001')
        dz.record('revenue', 1234567, 'previous-year', '2000-01-01')
        with self.assertRaisesRegex(RuntimeError, 'Duplicate'):
            dz.record('revenue', 2000000, 'private-reference')
        with self.assertRaisesRegex(RuntimeError, 'future'):
            dz.record('revenue', 1, 'future', '2999-01-01')
        self.assertIn('1,900,000 VND', dz.progress())
        self.assertIn('250,000 VND', dz.progress())
        self.assertIn('498,100,000 VND', dz.progress())
        dz.save_router('fake-key', 'fake-model', ['fake-model'])
        self.write_stub('''import os
assert os.environ['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:20128'
assert '500.000.000 VND' in args[args.index('--system-prompt') + 1]
assert 'private-reference' not in prompt and '498,100,000 VND' in prompt
print(json.dumps({'subtype':'success','result':'private draft'}))''')
        with patch.object(dz, 'router_models', return_value=['fake-model']):
            dz.run(True, automatic=True)
            dz.run(True, automatic=True)
        self.assertEqual(len(dz.journal()), 1)

    def test_model_decides_when_to_stop(self):
        answers = ['FOLLOWUP: WEB python: develop\nIdea', 'FOLLOWUP: refine\nPrototype',
                   'FOLLOWUP: edit\nVersion two', 'Final sample']
        with patch.object(dz, 'verify_router'), patch.object(dz, 'invoke', side_effect=answers) as model, \
                patch.object(dz.workbench, 'web', return_value='documentation example') as web:
            dz.run(True, automatic=True)
            web.assert_called_once_with('python')
            self.assertIn('documentation example', model.call_args_list[1].args[0])  # Not sent to a real model.
        self.assertEqual(model.call_count, 4)
        self.assertEqual(len(dz.workbench.list_files()), 1)
        self.assertEqual(dz.workbench.read(dz.workbench.list_files()[0]), 'Final sample')
        self.assertIn('3 bước bổ sung', dz.journal()[0]['body'])

    def test_no_forced_followup_and_repeat_guard(self):
        import time
        with patch.object(dz, 'invoke', return_value='FOLLOWUP: repeat\nAnother draft') as model:
            dz.develop('Already done', '', '', time.monotonic() + 60)
            model.assert_not_called()
            entry, _, draft = dz.develop('FOLLOWUP: repeat\nFirst', '', '', time.monotonic() + 60)
            self.assertEqual(model.call_count, 1)
            self.assertIn('lặp yêu cầu', entry)
            self.assertEqual(draft, 'Another draft')

    def test_auto_paused_and_no_fallback(self):
        dz.DIAL.unlink()
        dz.run(True, automatic=True)
        dz.DIAL.touch()
        with self.assertRaisesRegex(RuntimeError, 'not configured'):
            dz.run(True, automatic=True)
        self.assertEqual(dz.sql('select count(*) from attempts;'), '0')

    def test_strategy_update_and_rollback(self):
        state = dz.ROOT / 'strategies'
        source = "def plan(context):\n    return 'Kiểm tra bản mẫu số ' + str(context['entry_count'])"
        reply = 'Nhật ký\n<<<STRATEGY>>>\n' + source
        self.write_stub(f'''assert '<<<STRATEGY>>>' in prompt
print(json.dumps({{'subtype':'success','result':{reply!r}}}))''')
        dz.run(True)
        active, code, guidance = dz.strategy.guidance(state, {'entry_count': 1, 'annual_totals': ''})
        self.assertEqual(active, dz.strategy.version(source))
        self.assertEqual(guidance, 'Kiểm tra bản mẫu số 1')
        self.assertIn(active, dz.journal()[0]['body'])
        self.assertEqual(dz.strategy.rollback(state), 'seed')

    def test_reject_bad_code_and_fallback(self):
        state = dz.ROOT / 'strategies'
        context = {'entry_count': 1, 'annual_totals': '0 VND'}
        for expr in ("open('.router.json').read()", "__import__('os')", "context.__class__", "''", "'x'*1501"):
            with self.assertRaises(RuntimeError):
                dz.strategy.accept(state, 'def plan(context):\n    return ' + expr, context)
            self.assertEqual(dz.strategy.load(state), ('seed', None))
        source = "def plan(context):\n    return str(1 / (context['entry_count'] - 2))"
        dz.strategy.accept(state, source, context)
        context['entry_count'] = 2
        self.assertEqual(dz.strategy.guidance(state, context)[0], 'seed')
        self.assertEqual(dz.strategy.load(state), ('seed', None))

    def test_rejected_update_keeps_entry(self):
        reply = 'Nhật ký\n<<<STRATEGY>>>\nimport os'
        self.write_stub(f"print(json.dumps({{'subtype':'success','result':{reply!r}}}))")
        dz.run(True)
        self.assertIn('không đạt', dz.journal()[0]['body'])
        self.assertEqual(dz.strategy.load(dz.ROOT / 'strategies'), ('seed', None))

    def test_no_approval(self):
        with self.assertRaisesRegex(RuntimeError, 'no model call'):
            dz.run(False)
        self.assertEqual(dz.sql('select count(*) from attempts;'), '0')

    def test_failure(self):
        self.write_stub('sys.exit(2)')
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            dz.run(True)
        self.assertEqual(dz.sql('select status from attempts;'), 'failed')
        self.assertEqual(dz.journal(), [])

    def test_stop_during_run(self):
        self.write_stub('time.sleep(8)')
        timer = threading.Timer(1.5, dz.DIAL.unlink)
        timer.start()
        self.addCleanup(timer.cancel)
        dz.run(True)
        self.assertEqual(dz.sql('select status from attempts;'), 'paused')
        self.assertEqual(dz.journal(), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
