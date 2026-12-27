from hashlib import sha256
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from scripts import verify_recheck as check


class Recheck(unittest.TestCase):
    def test_report_and_logs_are_individually_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'archive'
            shutil.copytree(check.FOLDER, folder)
            self.assertEqual(check.check_logs(folder)['git_head'], check.COMMIT)
            report = folder / 'verification.json'
            raw = report.read_bytes()
            report.write_bytes(raw + b' ')
            with self.assertRaisesRegex(ValueError, 'report'):
                check.check_logs(folder)
            report.write_bytes(raw)
            (folder / 'candidate-previews.log').write_bytes(b'{"status":"PASS"}')
            with self.assertRaisesRegex(ValueError, 'digest'):
                check.check_logs(folder)

    def test_original_path_and_content_are_both_required(self):
        tree = b'100644 blob abc\tx\0' + b'100644 blob abc\ty\0'
        sums = {'x': sha256(b'same').hexdigest(), 'y': sha256(b'same').hexdigest()}
        with patch.object(check, 'git', return_value=tree), patch.object(check, 'blobs', return_value=[('abc', b'same')]):
            check.check_inputs(sums)
            with self.assertRaisesRegex(ValueError, 'Missing'):
                check.check_inputs({'z': sums['x']})
            with self.assertRaisesRegex(ValueError, 'differs'):
                check.check_inputs(dict(sums, x='0'*64))
