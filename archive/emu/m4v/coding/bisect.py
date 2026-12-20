#!/usr/bin/env python3
"""bisect.py KEYNAME ROWPNG ROWY [--base F=alias,...] [--from F,F,..]
ddmin over the 2-valued 'active' feature set (same rule as mkcoding_v --active): finds a minimal subset that, on top of us-best.args,
makes the menu row (pixel-identical band of ROWPNG at y centre ROWY) appear.  2 emulator runs in parallel.  SYNTHETIC coding only."""
import sys, os, subprocess, itertools, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '../../../firmware/tools'))
import mkcoding_v as M
from pngamp import read
import rows
key, refpng, refy = sys.argv[1], sys.argv[2], int(sys.argv[3])
base = []
if '--base' in sys.argv: base = sys.argv[sys.argv.index('--base') + 1].split(',')
cands = []
for k, vals in M.feats.items():
    if k[0] is None or k[1] in ('BAUREIHE', 'PRODUKTLINIE') or len(vals) != 2: continue
    act = [v for v in vals if v[1] != 'nicht_aktiv']
    if len(act) == 1 and any(v[1] == 'nicht_aktiv' for v in vals): cands.append((k[1], act[0][1]))
if '--from' in sys.argv:
    s = set(sys.argv[sys.argv.index('--from') + 1].split(',')); cands = [c for c in cands if c[0] in s]
cnt = itertools.count(); cache = {}
w, h, bpp, rr = read(os.path.join(HERE, refpng)) if not os.path.isabs(refpng) else read(refpng)
REF = rows.band(rr, bpp, refy)
RADIO = None
def args_for(sub): return [x for f, a in sub for x in ('--set', '%s=%s' % (f, a))] + [x for b in base for x in ('--set', b)]
def start(sub, name):
    env = dict(os.environ, SECS='82', SHOTS='80')
    return subprocess.Popen([os.path.join(HERE, 'run.sh'), name] + args_for(sub), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=HERE)
def result(name):
    p = os.path.join(HERE, '../../run/m4-shot%s-80.png' % ('cod-' + name))
    w, h, bpp, rr = read(p); bs = rows.bands(p)
    sane = any(sum(1 for v in b if v > 200) > 1000 for b in bs)   # some menu text is drawn
    return sane, any(b == REF for b in bs)
def test_many(subs):
    out = []
    todo = [s for s in subs]
    for i in range(0, len(todo), 2):
        batch = todo[i:i + 2]; procs = []
        for s in batch:
            k = tuple(s)
            if k in cache: procs.append((s, None, None)); continue
            nm = '%s%d' % (key, next(cnt)); procs.append((s, nm, start(s, nm)))
        for s, nm, p in procs:
            k = tuple(s)
            if p is not None:
                p.wait(); sane, hit = result(nm)
                if not sane: print('  insane run', nm, flush=True)
                cache[k] = hit if sane else None
                print('run', nm, len(s), 'features ->', hit if sane else 'INVALID', flush=True)
            out.append(cache[k])
    return out
cur = cands
print('start', len(cur), 'features; full set shows row:', test_many([cur])[0], flush=True)
n = 2
while len(cur) >= 2:
    chunk = max(1, len(cur) // n); parts = [cur[i:i + chunk] for i in range(0, len(cur), chunk)]
    comps = [[x for x in cur if x not in p] for p in parts]
    res = test_many(comps)
    done = False
    for p, c, r in zip(parts, comps, res):
        if r is True: cur = c; n = max(n - 1, 2); done = True; break
    if not done:
        if chunk == 1: break
        n = min(len(cur), n * 2)
    print('now', len(cur), [f for f, a in cur] if len(cur) < 25 else '', flush=True)
print('MINIMAL', [(f, a) for f, a in cur])
