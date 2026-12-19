#!/usr/bin/env python3
"""Stress the car-cfg layermanager scenario: N runs of m3c-run.py --mode lm, J in parallel, each with its own --out dir.
usage: lm-stress.py N [-j J] [-o OUTDIR] [--dflags F] [--keep-all]  Failing runs keep console + qemu log in OUTDIR/runN."""
import argparse, os, subprocess, sys, json
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('n', type=int); ap.add_argument('-j', type=int, default=4)
ap.add_argument('-o', default=os.path.join(os.environ.get('TMPDIR', '/tmp'), 'opencode/lmstress'))
ap.add_argument('--dflags', default='guest_errors,unimp'); ap.add_argument('--first', type=int, default=1)
ap.add_argument('--qemu', default=os.path.join(here, '../qemu-build/qemu-system-sh4')); ap.add_argument('--extra', default='')
a = ap.parse_args()
def one(i):
    d = os.path.join(a.o, 'run%d' % i); os.makedirs(d, exist_ok=True)
    p = subprocess.run([sys.executable, os.path.join(here, 'm3c-run.py'), '--mode', 'lm', '--cfg', 'car', '--runs', '1', '--out', d,
                        '--dflags', a.dflags, '--qemu', a.qemu, '--extra', a.extra], capture_output=True, text=True)
    con = open(os.path.join(d, 'm3c-lm-console.log'), errors='replace').read() if os.path.exists(os.path.join(d, 'm3c-lm-console.log')) else ''
    sig = [l for l in con.split('\n') if 'terminated' in l and 'SIGSEGV' in l]
    return i, p.returncode, sig[:2]
with ThreadPoolExecutor(a.j) as ex:
    res = list(ex.map(one, range(a.first, a.first + a.n)))
bad = 0
for i, rc, sig in res:
    print(i, 'PASS' if rc == 0 else 'FAIL', *sig, flush=True); bad += rc != 0
print('FAILED %d / %d' % (bad, a.n)); sys.exit(1 if bad else 0)
