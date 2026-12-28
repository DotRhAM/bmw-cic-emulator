"""The EFS_RO flash window of a unit made, or a profile imported, when the window was 32 MiB: python3 -m unittest tests.test_unit_window"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'emulator'))
from cic import unit  # noqa: E402

OLD = 32 << 20


class Window(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = os.path.join(t.name, 'u')
        os.mkdir(self.d)
        prof = {'flash': {'windows': {'efs': {'size': OLD, 'parts': []}}}, 'hdd': {}}
        with open(os.path.join(t.name, 'profile.json'), 'w') as f:
            json.dump(prof, f)
        self.nv = os.path.join(self.d, 'nv-efs.bin')
        for n in ('nv-efs.bin', 'hdd.img'):
            with open(os.path.join(self.d, n), 'wb') as f:
                f.write(b'car')
                f.truncate(OLD)
        for p in (mock.patch.object(unit.paths, 'profile_dir', lambda n: t.name), mock.patch.object(unit, 'UNITS', t.name), mock.patch.object(unit, 'PROFILE_CACHE', t.name)):
            p.start()
            self.addCleanup(p.stop)

    def test_grown_with_erased_flash(self):
        self.assertEqual(unit.Unit('u', 'p').p['flash']['windows']['efs']['size'], unit.EFS_WINDOW)
        for _ in range(2):                                                    # the second time there is nothing to do
            unit.Unit('u', 'p')
            with open(self.nv, 'rb') as f:
                b = f.read()
            self.assertEqual((len(b), b[:4], b[OLD - 1], set(b[OLD:])), (unit.EFS_WINDOW, b'car\0', 0, {0xFF}))

    def test_not_while_the_unit_runs(self):
        with open(os.path.join(self.d, 'unit.json'), 'w') as f:
            json.dump({'pid': os.getpid(), 'profile': 'p'}, f)
        with self.assertRaises(SystemExit):
            unit.Unit('u', 'p')
        self.assertEqual(os.path.getsize(self.nv), OLD)


if __name__ == '__main__':
    unittest.main()
