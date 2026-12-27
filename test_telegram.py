import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('bot', Path(__file__).with_name('telegram_bot.py'))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def update(i=1, sender=42, text='xin chào', chat='private'):
    return {'update_id': i, 'message': {'chat': {'type': chat, 'id': sender},
            'from': {'id': sender, 'is_bot': False}, 'date': 300, 'text': text}}


class TestBot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.api = Mock()
        self.state = {'owner': 42, 'offset': 0, 'last_entry': 0, 'history': []}
        self.fake = Mock()
        self.fake.DIAL = root / 'running'
        self.fake.DIAL.touch()
        self.fake.progress.return_value = '0 VND'
        self.fake.journal.return_value = []
        self.fake.invoke.return_value = 'Chào bạn.'
        scope = patch.multiple(b, CONFIG=root/'private/config.json', dz=self.fake)
        scope.start()
        self.addCleanup(scope.stop)

    def test_pair_with_nonce(self):
        self.api.updates.return_value = [update(1, 3, '/start bad'),update(2, 42, '/start correct')]
        self.assertEqual(b.pair(self.api,'correct',300),(42,3))

    def test_private_owner_only(self):
        forward = update(3)
        forward['message']['forward_origin'] = {'type':'user'}
        for item in [update(1,99),update(2,chat='group'),forward]:
            b.process(self.api,self.state,item)
        self.api.send.assert_not_called()
        self.fake.invoke.assert_not_called()

    def test_duplicate_and_history(self):
        b.process(self.api,self.state,update())
        b.process(self.api,self.state,update())
        self.api.send.assert_called_once_with(42, 'Chào bạn.')
        self.fake.invoke.assert_called_once()
        self.assertTrue(self.fake.invoke.call_args.kwargs['automatic'])
        self.assertEqual(b.CONFIG.stat().st_mode & 0o777,0o600)
        self.assertEqual(len(b.load()['history']),1)
        b.process(self.api,self.state,update(2,text='/forget'))
        self.assertEqual(b.load()['history'],[])

    def test_no_chat_when_paused(self):
        self.fake.DIAL.unlink()
        b.process(self.api,self.state,update())
        self.fake.invoke.assert_not_called()

    def test_support_once_no_payment(self):
        self.fake.journal.return_value = [{'id':5,'body':'SUPPORT_VND: 20000 | in mẫu thử | xem bản điện tử'}]
        b.notify(self.api,self.state)
        b.notify(self.api,self.state)
        self.api.send.assert_called_once()
        self.assertIn('20,000 VND', self.api.send.call_args.args[1])
        self.assertIsNone(b.support('SUPPORT_VND: 20000 | https://test.invalid | test'))
        self.assertIsNone(b.support('SUPPORT_VND: 20000 | stk 123456789 | test'))
        self.fake.record.assert_not_called()
        self.fake.sql.assert_not_called()

    def test_no_financial_commands(self):
        b.process(self.api,self.state,update(text='/pay 1000000'))
        self.fake.sql.assert_not_called()
        self.fake.invoke.assert_not_called()
        self.fake.record.assert_not_called()

    def test_note(self):
        self.fake.text_literal.return_value = "'note'"
        b.process(self.api,self.state,update(text='/note kiểm tra thị trường'))
        self.fake.sql.assert_called_once()
        self.fake.invoke.assert_not_called()


if __name__=='__main__':
    unittest.main(verbosity=2)
