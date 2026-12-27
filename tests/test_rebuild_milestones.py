import unittest
from unittest.mock import patch

from scripts import rebuild_milestones as rb


class Restore(unittest.TestCase):
    def test_line_edits_keep_bytes_and_use_original_coordinates(self):
        self.assertEqual(rb.restore(b'x\r\ny\nz', [[0, 1, []], [2, 2, ['甲\r\n']]]), 'y\n甲\r\nz'.encode())
        self.assertEqual(rb.restore(b'no newline', []), b'no newline')

    def test_invalid_ranges_and_non_strings_fail(self):
        for edits in ([[0, 1, []], [0, 1, ['twice']]], [[-1, 1, []]], [[True, 1, []]], [[1, 2, []]],
                      [[1, 0, []]], [[0, 0, ['x', 1]]], [[0, 1, 'x']]):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                rb.restore(b'x', edits)

    def test_paths_and_bytes_must_match_original_manifest(self):
        manifest = {'files': {'backend/server.py': {'sha256': rb.digest(b'original')}}}
        for changes in ({'../other': []}, {'backend/server.py': [[0, 1, ['altered']]]}):
            with patch.object(rb, 'git'), patch.object(rb, 'blob', return_value=b'later'), \
                 patch.object(rb, 'load', side_effect=[manifest, {'files': []}, {'files': []}]), \
                 self.assertRaises(ValueError):
                rb.rebuild({'20261013': changes, '20261011': {}})
