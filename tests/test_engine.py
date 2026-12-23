"""The engine in shadow mode (emulator/cic/features/engine.py) on the Mac: the app's own reader (car/apps/car/live.c) through the bridge to a stand-in
for the car (tests/car_sim.py).  The car itself is not covered."""
import json
import os
import re
import socket
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'emulator'), os.path.join(ROOT, 'tests')]
import car_sim  # noqa: E402
from cic.features import engine  # noqa: E402

HEAD = bytes([2, 0xDB, 0, 0, 6, 0, 0, 0x50, 0, 0, 0xF7])


def msg(unit, *q):
    b = HEAD + bytes([unit]) + bytes(q)
    return bytes([0, len(b) + 2]) + b


def ask(s, unit, *q):
    s.sendall(msg(unit, *q))
    return next(engine.frames(s))[14:]


class Bridge(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='engine')

    def open(self, e):
        s = socket.create_connection(('127.0.0.1', e.port))
        self.addCleanup(s.close)
        s.settimeout(5)
        return s

    def test_same_rules_as_the_app(self):
        """allowed() lets through exactly what tests/test_car.py checks of the app's own filter"""
        yes = [(0x12, 0x22, 0xF1, 0x50), (0x12, 0x22, 0x48, 7), (0xDF, 0x22, 0xF1, 0x50), (0x40, 0x19, 2, 0x0C), (0x12, 0x2C, 3, 0xF3, 3), (0x12, 0x2C, 1, 0xF3, 3, 0x48, 7, 1, 2)]
        no = [(0x12, 0x14, 0xFF, 0xFF, 0xFF), (0x12, 0x2E, 0x48, 7, 1), (0x12, 0x31, 1, 0, 0), (0x12, 0x11, 1), (0x12, 0x10, 3), (0x12, 0x27, 1), (0x12, 0x2F, 0xD1, 0x17), (0x12, 0x3E, 0),
              (0x12, 0x34, 0), (0x40, 0x2C, 3, 0xF3, 3), (0x12, 0x2C, 3, 0xF3, 4), (0x12, 0x2C, 1, 0xF3, 3, 0xF1, 0x90, 1, 2), (0x12, 0x2C, 1, 0xF3, 3, 0x48, 7, 1, 9), (0x12, 0x2C, 2, 0xF3, 3)]
        self.assertEqual([q for q in yes if not engine.allowed(msg(*q))], [])
        self.assertEqual([q for q in no if engine.allowed(msg(*q))], [])
        for junk in (b'\0\x04\x01\x08', b'\0\x08\x02\xdb\0\1\0\2', b'\0\x05\6\0\0', bytes(20)):
            self.assertFalse(engine.allowed(junk), junk.hex())

    def test_live_recorded_and_played(self):
        sim = car_sim.Car()
        self.addCleanup(sim.close)
        e = engine.for_session('car', os.path.join(self.d, 'shadow.mirror'), '127.0.0.1:%d' % sim.port)
        s = self.open(e)
        s.sendall(engine.HELLO)
        f = engine.frames(s)
        self.assertEqual([next(f)[:3] for _ in range(3)][0], engine.HELLO[:3])
        self.assertEqual(ask(s, 0x12, 0x22, 0xF1, 0x50), b'\x62\xf1\x50\x0f\x10\x90')
        ask(s, 0x12, 0x2C, 3, 0xF3, 3)
        ask(s, 0x12, 0x2C, 1, 0xF3, 3, 0x48, 7, 1, 2, 0x43, 0, 1, 1)
        for v in (2140, 3000):
            car_sim.ENGINE[0x4807], old = v.to_bytes(2, 'big'), car_sim.ENGINE[0x4807]
            self.assertEqual(ask(s, 0x12, 0x22, 0xF3, 3), b'\x62\xf3\x03' + v.to_bytes(2, 'big') + b'\xc0')
            car_sim.ENGINE[0x4807] = old
            time.sleep(0.5)
        ask(s, 0x12, 0x22, 0xF1, 0x90)                                      # the VIN: answered, never written down
        n = len(sim.sent)
        s.sendall(msg(0x12, 0x14, 0xFF, 0xFF, 0xFF))
        self.assertEqual(s.recv(10), b'')                                   # refused: the connection is closed, the car hears nothing
        self.assertEqual((len(sim.sent), e.refused), (n, 1))
        time.sleep(0.2)
        e.stop()
        rec = os.path.join(self.d, 'shadow.engine.jsonl')
        with open(rec) as fh:
            rows = [json.loads(l) for l in fh]
        self.assertEqual({r['req'] for r in rows}, {'22f150', '224807', '224300'})
        # ---- played: the same values, at the same distance in time ----
        p = engine.for_session('most:x.log,session:' + os.path.join(self.d, 'shadow.mirror'), 'unused', 'unused:0')
        s = self.open(p)
        self.assertEqual(ask(s, 0x12, 0x22, 0xF1, 0x50), b'\x62\xf1\x50\x0f\x10\x90')
        ask(s, 0x12, 0x2C, 3, 0xF3, 3)
        self.assertEqual(ask(s, 0x12, 0x2C, 1, 0xF3, 3, 0x48, 7, 1, 2), b'\x6c\x01\xf3\x03')
        self.assertEqual(ask(s, 0x12, 0x2C, 1, 0xF3, 3, 0x44, 2, 1, 2)[0], 0x7F)       # never recorded: refused, as by an engine without it
        seen, t0 = [], time.time()
        while time.time() - t0 < 1.6:
            v = int.from_bytes(ask(s, 0x12, 0x22, 0xF3, 3)[3:5], 'big')
            if not seen or seen[-1][0] != v:
                seen.append((v, time.time()))
        self.assertEqual({v for v, _ in seen}, {2140, 3000})
        i = next(i for i, x in enumerate(seen) if x[0] == 2140 and i + 1 < len(seen))
        self.assertAlmostEqual(seen[i + 1][1] - seen[i][1], 0.5, delta=0.2)
        p.stop()

    def test_no_car(self):
        e = engine.for_session('car', os.path.join(self.d, 'shadow.mirror'), '127.0.0.1:9')
        self.assertEqual(self.open(e).recv(10), b'')
        e.stop()

    def test_a_session_without_an_engine(self):
        self.assertIsNone(engine.for_session('session:' + os.path.join(self.d, 'old.mirror'), 'unused', 'unused:0'))


if __name__ == '__main__':
    unittest.main()
