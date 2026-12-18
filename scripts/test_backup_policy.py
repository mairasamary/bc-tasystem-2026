import tempfile
import unittest
from unittest.mock import patch
from backup_policy import *


class PolicyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def fixture(self, day):
        stamp = day + 'T040000Z'
        p = self.base / (PROJECT + '-' + stamp + '-12345678')
        p.mkdir()
        for name in FILES:
            (p/name).write_text('Backup started UTC ' + stamp + '\nProject ' + PROJECT + '\n')
        (p/'SHA256SUMS').write_text(''.join(hashlib.sha256((p/f).read_bytes()).hexdigest() + '  ' + f + '\n' for f in FILES))
        return p

    def test_boundary(self):
        self.assertEqual(expires(datetime(2023,8,31)), datetime(2024,2,29))
        self.assertEqual(expires(datetime(2024,8,31)), datetime(2025,2,28))
        old = self.fixture('20261218')
        current = self.fixture('20270617')
        partial = self.base/'.partial-12345678'
        partial.mkdir()
        retain(self.base, datetime(2027,6,18,3,59), True)
        retain(self.base, datetime(2027,6,18,4))
        self.assertTrue(old.exists())
        retain(self.base, datetime(2027,6,18,4), True)
        self.assertFalse(old.exists())
        self.assertTrue(current.exists() and partial.exists())

    def test_corruption_blocks_cleanup(self):
        old = self.fixture('20260101')
        new = self.fixture('20261218')
        (new/'database.dump').write_text('broken')
        with self.assertRaises(RuntimeError):
            retain(self.base, datetime(2026,12,19), True)
        self.assertTrue(old.exists())

    @patch('smtplib.SMTP')
    def test_alerts(self, smtp):
        for mode in ['test','failure']:
            with patch.object(Path,'read_text',side_effect=["EMAIL_HOST_USER='app@example.invalid'\nEMAIL_HOST_PASSWORD='pass$word'",'user@example.invalid']):
                notify(mode)
            conn = smtp.return_value.__enter__.return_value
            conn.login.assert_called_with('app@example.invalid','pass$word')
            msg = conn.send_message.call_args[0][0]
            self.assertEqual(msg['To'],'user@example.invalid')
            self.assertNotIn('pass$word',str(msg))
            self.assertEqual('test' in msg['Subject'],mode=='test')
