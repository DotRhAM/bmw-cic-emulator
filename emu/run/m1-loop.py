#!/usr/bin/env python3
"""Run the m1-console scenario N times (optionally in parallel), each in its own work dir; print a per-run table.
usage: m1-loop.py N [-j JOBS] [-d QEMU_DEBUG_FLAGS] [-o OUTDIR]
Per run: number of startup banners ("System page at phys" count; >1 = guest reset), banner completed, ksh up,
uname/pidin info/pidin OK, qemu.log mentions of PTEH_A7. Logs kept in OUTDIR/runN/{console.log,qemu.log}."""
import subprocess, sys, time, os, threading, argparse
from concurrent.futures import ThreadPoolExecutor
here = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('n', type=int); ap.add_argument('-j', type=int, default=1)
ap.add_argument('-d', default='guest_errors,unimp'); ap.add_argument('-o', default=os.path.join(os.environ.get('TMPDIR', '/tmp'), 'opencode/stab/loop'))
ap.add_argument('--entry', default=None); ap.add_argument('--qemu', default=os.path.join(here, '../qemu-build/qemu-system-sh4'))
ap.add_argument('--dfilter', default=None)
ap.add_argument('--boot-only', action='store_true', help='only check the startup banner + procnto/ksh come up (12 s), no shell commands')
ap.add_argument('--first', type=int, default=1)
a = ap.parse_args()
if a.entry is None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ifsentry import ifs_entry
    a.entry = ifs_entry(os.path.join(here, '../ifs/out/m1.ifs'))
cmds = ['uname -a', '/usr/bin/pidin info', '/usr/bin/pidin -F "%a %b %N %J"']

def one(i):
    d = os.path.join(a.o, 'run%d' % i); os.makedirs(d, exist_ok=True)
    q = subprocess.Popen([a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-display', 'none', '-monitor', 'none',
        '-serial', 'null', '-serial', 'stdio', '-device', 'loader,file=%s/../ifs/out/m1.ifs,addr=0x08010000,force-raw=on' % here,
        '-device', 'loader,addr=%s,cpu-num=0' % a.entry, '-d', a.d, '-D', os.path.join(d, 'qemu.log')] + (['-dfilter', a.dfilter] if a.dfilter else []),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = bytearray()
    def rd():
        while True:
            b = q.stdout.read1(4096)
            if not b: break
            out.extend(b)
    threading.Thread(target=rd, daemon=True).start()
    mark = [0]
    def wait_for(s, t):
        end = time.time() + t
        while time.time() < end:
            if s in bytes(out[mark[0]:]): return True
            time.sleep(0.1)
        return False
    ksh = wait_for(b'starting ksh', 30); time.sleep(3)
    cmds_ = [] if a.boot_only else cmds
    for c in cmds_:
        mark[0] = len(out)
        for ch in c.encode() + b'\r':
            q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
        time.sleep(12)
    q.terminate()
    try: q.wait(5)
    except Exception: q.kill()
    txt = bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n')
    open(os.path.join(d, 'console.log'), 'wb').write(txt)
    ql = open(os.path.join(d, 'qemu.log'), errors='replace').read()
    return dict(run=i, banners=txt.count(b'System page at phys'), banner_done=txt.count(b'Starting next program'), ksh=ksh,
                uname=b'QNX l6target 6.3.2' in txt, pidin_info=b'FreeMem:' in txt and b'Processor1' in txt,
                pidin=txt.count(b'procnto') >= 1 and b'devc-sersci' in txt, stabdbg=txt.count(b'STABDBG'), ptehA7=ql.count('PTEH_A7'), reset=ql.count('-> reset'))
with ThreadPoolExecutor(a.j) as ex:
    res = list(ex.map(one, range(a.first, a.first + a.n)))
keys = list(res[0].keys())
print('\t'.join(keys))
for r in res: print('\t'.join(str(r[k]) for k in keys))
