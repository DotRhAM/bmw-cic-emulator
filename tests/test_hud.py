"""tests/test_hud.py -- Android Auto's navigation messages -> the head-up display's picture, with the car's own code
(car/apps/aa/nav-guidance.patch, car/apps/aa/hudnav.c) and the choice between sources (car/apps/hud/sources.c), built for the Mac.  No car, no emulator.
  python3 -m unittest tests.test_hud -v
  python3 tests/test_hud.py preview OUT.svg     every kind of arrow"""
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUD = os.path.join(ROOT, 'car', 'apps', 'hud')
AA = os.path.join(ROOT, 'car', 'apps', 'aa')
PATCH = os.path.join(ROOT, 'car', 'apps', 'aa', 'nav-guidance.patch')
_exe = None


def exe() -> str:
    global _exe
    if not _exe:
        d = tempfile.mkdtemp(prefix='hudtest')
        base = os.path.join(d, 'src')
        os.makedirs(os.path.join(base, 'src', 'libcicaa'))
        os.makedirs(os.path.join(base, 'src', 'common'))
        # only the patch's own files: aa_nav.h (created, then changed) and aa_nav_shm.h
        subprocess.run(['git', 'apply', '--include=src/libcicaa/aa_nav.h', '--include=src/common/aa_nav_shm.h', PATCH], cwd=base, check=True,
                       env=dict(os.environ, GIT_DIR='/nonexistent'))
        _exe = os.path.join(d, 'hud_test')
        subprocess.run(['cc', '-g', '-Wall', '-Wno-unused-function', '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-I', HUD, '-I', AA, '-I', os.path.join(ROOT, 'car', 'platform'),
                        '-I', os.path.join(base, 'src', 'libcicaa'), '-I', os.path.join(base, 'src', 'common'), '-o', _exe,
                        os.path.join(ROOT, 'tests', 'hud_test.c'), os.path.join(HUD, 'sources.c'), os.path.join(AA, 'hudnav.c'), '-lm'], check=True)
    return _exe


def run(*lines: str) -> list[str]:
    r = subprocess.run([exe()], input='\n'.join(lines) + '\n', capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout.splitlines()


def pic(*lines: str) -> dict:
    return json.loads(run(*lines, 'a', 'p')[-1])


def var(v: int) -> bytes:
    o = b''
    while True:
        o += bytes([v & 127 | (128 if v > 127 else 0)])
        v >>= 7
        if not v:
            return o


def msg(ident: int, *f) -> str:
    """f: (field, int | str | bytes)"""
    b = b''
    for n, v in f:
        v = v.encode() if isinstance(v, str) else v
        b += var(n << 3) + var(v) if isinstance(v, int) else var(n << 3 | 2) + var(len(v)) + v
    return 'm %x %s' % (ident, b.hex())


ACTIVE, OFF = msg(0x8003, (1, 1)), msg(0x8003, (1, 2))


def turn(road='Calle Real', side=2, event=4, *more):
    return msg(0x8004, (1, road), (2, side), (3, event), *more)


def dist(m=200, e3=200000, unit=1):
    return msg(0x8005, (1, m), (2, 10), (3, e3), (4, unit))


def convex(p) -> bool:
    n, s = len(p), set()
    for i in range(n):
        (ax, ay), (bx, by), (cx, cy) = p[i], p[(i + 1) % n], p[(i + 2) % n]
        s.add((bx - ax) * (cy - by) - (by - ay) * (cx - bx) > 0)
    return len(s) == 1


class Guidance(unittest.TestCase):
    def test_announced_as_channel_9_with_maneuver_numbers(self):
        self.assertEqual(run('P'), ['0a09' + '0809' + '4205' + '08f403' + '1002'])

    def test_turn_and_distance(self):
        p = pic(ACTIVE, turn(), dist())
        self.assertEqual((p['visible'], p['text']), (1, ['Calle Real', '200', 'm']))
        self.assertGreater(max(x for q in p['polys'] for x, _ in q), 85)            # to the right
        p = pic(ACTIVE, turn(side=1), dist(1500, 1500, 2))
        self.assertEqual(p['text'][1:], ['1.5', 'km'])
        self.assertLess(min(x for q in p['polys'] for x, _ in q), 40)               # to the left

    def test_new_turn_drops_the_old_distance(self):
        self.assertEqual(pic(ACTIVE, turn(), dist(), turn('Otra', 1))['text'], ['Otra', '', ''])
        self.assertEqual(pic(ACTIVE, turn(), dist(), turn())['text'][1], '200')     # the same one again keeps it

    def test_hidden_when_it_should_be(self):
        self.assertEqual(pic()['visible'], 0)
        self.assertEqual(pic(ACTIVE, turn(), dist(), OFF)['visible'], 0)
        self.assertEqual(pic(ACTIVE, turn(), dist(), 'e')['visible'], 0)            # the session ended
        self.assertEqual(json.loads(run(ACTIVE, turn(), 'a', 't 5001', 'p')[0])['visible'], 0)     # Android Auto died without a word
        self.assertEqual(json.loads(run(ACTIVE, turn(), 'a', 'b')[0])['visible'], 1)   # renewed between the clock and the copy
        self.assertEqual(pic(ACTIVE, turn(), 'a', 't 60000')['visible'], 1)         # a silent phone in a living session

    def test_new_messages(self):
        step = lambda t, r: msg(0x8006, (1, b'\x0a\x02' + bytes([8, t]) + b'\x12' + bytes([len(r) + 2]) + b'\x0a' + bytes([len(r)]) + r.encode()))
        pos = msg(0x8007, (1, b'\x0a\x09\x08\xac\x02\x12\x02' + b'30' + b'\x18\x01'))
        self.assertEqual(pic(ACTIVE, step(7, 'Main'), pos)['text'], ['Main', '30', 'm'])

    def test_texts(self):
        self.assertEqual(pic(ACTIVE, turn('Bulevar Morazán ñ 東'))['text'][0], 'Bulevar Morazán ñ 東')
        self.assertEqual(pic(ACTIVE, turn('A' * 60))['text'][0], 'A' * 19 + '..')
        self.assertEqual(pic(ACTIVE, turn('B', 2, 13, (5, 3), (6, 270)))['text'][0], '3: B')

    def test_road_names_are_not_logged(self):
        self.assertEqual(run(ACTIVE, turn('Secret'), dist(), 'L'), ['clean'])

    def test_broken_messages(self):
        """every cut and 4000 damaged messages, under the address sanitizer"""
        r, good, lines = random.Random(1), [ACTIVE, turn('x' * 90), dist()], []
        for m in good:
            w = m.split()
            lines += ['m %s %s' % (w[1], w[2][:2 * i]) for i in range(len(w[2]) // 2)]
        for _ in range(4000):
            b = bytearray(r.randbytes(r.randrange(40)) if r.random() < .5 else bytes.fromhex(r.choice(good).split()[2]))
            for _ in range(r.randrange(4)):
                if b:
                    b[r.randrange(len(b))] = r.randrange(256)
            lines += ['m %x %s' % (r.randrange(0x8003, 0x8009), b.hex()), 'a', 'p']
        for l in run(*lines):
            check(self, json.loads(l))


def check(t, p):
    t.assertLessEqual(len(p['polys']), 20)
    for q in p['polys']:
        t.assertTrue(3 <= len(q) <= 8 and all(0 <= c <= 125 for xy in q for c in xy), q)


class Arrows(unittest.TestCase):
    def test_every_arrow_is_convex_and_inside_bmws_square(self):
        for typ, angles in [(k, (0,)) for k in range(60)] + [(k, range(1, 361)) for k in (33, 35)]:
            for a in angles:
                p = json.loads(run_many(typ, a))
                check(self, p)
                for q in p['polys']:
                    self.assertTrue(convex(q), (typ, a, q))
                    self.assertTrue(all(28 <= c <= 98 for xy in q for c in xy), (typ, a, q))


_cache: dict = {}


def run_many(typ, a) -> str:
    if not _cache:
        keys = [(k, 0) for k in range(60)] + [(k, a) for k in (33, 35) for a in range(1, 361)]
        _cache.update(zip(keys, run(*['k %d %d' % k for k in keys])))
    return _cache[typ, a]


def feed(title, street, beat=1, npoly=0, visible=1, version=1, colour=0, first=(3, 31, 31, 95, 31, 95, 95)) -> bytes:
    """a HudFeed (car/platform/hudfeed.h)"""
    u = lambda t, n: t.encode('utf-16-le').ljust(2 * n, b'\0')
    scene = struct.pack('<I', visible) + u(street, 24) + u('1', 12) + u('u', 6) + struct.pack('<I', npoly) + bytes(first[:1] + (colour,) + tuple(first[1:])).ljust(18, b'\0') + bytes(18 * 19)
    return struct.pack('<5I24s', 0x46445548, version, 496, 2, beat, title.encode()) + scene


class SourceList(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='hudsrc')
        self.shm, self.apps, self.conf = (os.path.join(self.d, x) for x in ('shm', 'apps', 'hud.conf'))
        os.mkdir(self.shm)
        os.mkdir(self.apps)
        self.p = subprocess.Popen([exe()], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.do('D %s %s %s' % (self.shm, self.apps, self.conf), 'l')

    def tearDown(self):
        self.p.stdin.close()
        self.assertEqual(self.p.wait(10), 0)
        self.p.stdout.close()

    def do(self, *lines):
        self.p.stdin.write('\n'.join(lines) + '\n')

    def ask(self, *lines) -> str:
        self.do(*lines)
        return self.p.stdout.readline().strip()

    def put(self, name, *a, install=True, **kw):
        if install:
            os.makedirs(os.path.join(self.apps, name), exist_ok=True)
        path = os.path.join(self.shm, 'hud-' + name)
        b = feed(*a, **kw)
        with open(path, 'r+b' if os.path.exists(path) else 'wb') as f:       # in place: the reader has it mapped
            f.write(b)

    def test_layout(self):
        self.assertEqual(len(feed('A', 'a')), 496)

    def test_apps_appear_in_order_and_give_way(self):
        self.assertEqual(self.ask('s', 'r 1000', 'c'), '-: !test')
        self.put('aa', 'Android Auto', 'nav', 1)
        self.do('s', 'r 1000')
        self.put('oil', 'Oil', 'temp', 1)
        self.assertEqual(self.ask('s', 'c'), '-: aa oil !test')               # seen, but has not called yet
        self.put('aa', 'Android Auto', 'nav', 2)
        self.put('oil', 'Oil', 'temp', 2)
        self.assertEqual(self.ask('r 2000', 'c'), 'aa: aa oil !test')
        self.put('aa', 'Android Auto', '', 3, visible=0)
        self.assertEqual(self.ask('r 2200', 'c'), 'oil: aa oil !test')        # no route: the next one
        self.put('aa', 'Android Auto', 'nav', 4)
        self.assertEqual(self.ask('r 2400', 'c'), 'aa: aa oil !test')
        self.put('oil', 'Oil', 'temp', 3)
        self.assertEqual(self.ask('r 5400', 'c'), 'oil: aa oil !test')        # aa silent for 3 s

    def test_the_users_order_is_kept(self):
        for n in ('aa', 'oil'):
            self.put(n, n, n, 1)
            self.do('s')
            self.ask('c')
        self.do('v 1 0', 'o 1', 'o 2')
        self.assertEqual(self.ask('l', 'c'), '-: oil !aa test')
        self.put('music', 'Music', 'x', 1)
        self.assertEqual(self.ask('s', 'c'), '-: oil !aa music test')
        with open(self.conf) as f:
            self.assertEqual(f.read().splitlines()[1:], ['set speed 24', 'set warn 2', 'set red 3', 'set green 7', 'on oil oil', 'off aa aa', 'on music Music', 'on test Test picture'])
        self.assertEqual(json.loads(self.ask('r 9000', 'w'))['text'], ['Test picture', '60', '%'])

    def test_speed_and_colours(self):
        with open(self.conf, 'w') as f:
            f.write('set speed 40\nset red 7\nset warn 99\nset green 0\noff test Test picture\n')
        self.assertEqual(self.ask('l', 'q'), '40 2 7 0')                    # out of range: the first value stays
        with open(self.conf, 'w') as f:
            f.write('set speed 1\nset speed 9999\non test Test picture\n')
        self.assertEqual(self.ask('l', 'q'), '24 2 3 7')
        chart = run('T')
        self.assertEqual((len(chart), chart[0][0]), (1, '1'))               # every picture of the page is within the rules
        self.assertEqual(json.loads(chart[0][2:])['text'], ['Red: colour', '7', ''])

    def test_grown(self):
        """only what grows is painted over the picture on show"""
        edge, bar, wide = '0,0,90,0,90,4,0,4', '10,20,40,20,40,40,10,40', '10,20,60,20,60,40,10,40'
        slope, more = '20,60,40,40,50,50,30,70', '20,60,61,19,71,29,30,70'  # a point beside the line: rounding
        for old, new, n in ((f'{edge} {bar}', f'{edge} {wide}', 1), (f'{edge} {wide}', f'{edge} {bar}', -1), (f'{edge} {bar}', f'{edge} {bar}', 0),
                            (edge, f'{edge} {bar}', 1), (f'{edge} {bar}', edge, -1), (slope, more, 1), (more, slope, -1),
                            (f'{bar} {edge}', f'{wide} {edge}', 1), (f'{bar} 50,30,55,30,55,35', f'{wide} 50,30,55,30,55,35', -1)):   # it would hide the last one
            self.assertEqual(run(f'G {old} | {new}'), [str(n)], (old, new))

    def test_uninstalled_and_damaged(self):
        self.put('ghost', 'Ghost', 'x', 1, install=False)
        self.put('old', 'Old', 'x', 1, version=9)
        with open(os.path.join(self.shm, 'hud-short'), 'wb') as f:
            f.write(b'x')
        os.mkdir(os.path.join(self.apps, 'short'))
        self.put('bad', 'Bad', 'x', 1)
        self.assertEqual(self.ask('s', 'r 1000', 'c'), '-: bad !test')
        for n, kw in enumerate(({'npoly': 21}, {'npoly': 1, 'first': (9,)}, {'npoly': 1, 'first': (3, 126, 0, 5, 5, 9, 9)}, {'npoly': 1, 'first': (2, 1, 1, 5, 5)}, {'npoly': 1, 'colour': 4})):
            self.put('bad', 'Bad', 'x', 2 + n, **kw)
            self.assertEqual(self.ask('r 1100', 'c'), '-: bad !test', kw)
        self.put('bad', 'Bad', 'x', 9, npoly=1)
        self.assertEqual(self.ask('r 1100', 'c'), 'bad: bad !test')
        os.rmdir(os.path.join(self.apps, 'bad'))
        self.assertEqual(self.ask('s', 'c'), '-: !test')
        self.assertEqual(self.ask('s', 's', 'c'), '-: !test')                 # its memory is still there: not back


def preview(path: str):
    kinds = [36, 8, 7, 6, 5, 10, 9, 12, 11, 26, 25, (35, 90), (35, 180), (35, 270), 34, 39]
    o = ['<rect width="100%" height="100%" fill="#111"/>']
    for i, l in enumerate(run(*['k %d %d' % (k if isinstance(k, tuple) else (k, 0)) for k in kinds])):
        p = json.loads(l)
        o.append('<g transform="translate(%d %d)"><text x="63" y="8" font-size="10" text-anchor="middle" fill="orange">%s</text>' % (i % 6 * 140 + 7, i // 6 * 140 + 7, kinds[i])
                 + ''.join('<polygon fill="orange" points="%s"/>' % ' '.join('%d,%d' % tuple(xy) for xy in q) for q in p['polys']) + '</g>')
    with open(path, 'w') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 860" width="1290" height="1290" font-family="Helvetica">%s</svg>' % ''.join(o))


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'preview':
        preview(sys.argv[2])
    else:
        unittest.main()
