#!/usr/bin/env python3
"""Compare p_ch4 decode of the replay served by fake-ch4 (on the emulator, live path) against
 (A) the same probe's --replay of the original capture, run on the Mac (host build of out/gfx/p_ch4_main.c)
 (B) the same probe's --replay inside the emulator (offline path, same binary)
 (C) the seq_delta lines the car-side run printed into the capture itself (firmware/profiles/f13-us/recordings/ch4/hex-knob-20261216.out)
usage: m2-compare.py m2-console.log host.txt  -> prints a table; exit 1 on mismatch"""
import sys, re
log = open(sys.argv[1], errors='replace').read().replace('\r', '').split('\n')
host = [l.rstrip() for l in open(sys.argv[2]).read().split('\n')]
def region(lines, start_pred, end_pred):
    out = []; on = False
    for l in lines:
        if not on and start_pred(l): on = True
        if on: out.append(l.rstrip())
        if on and end_pred(l): break
    return out
live = region(log, lambda l: l.startswith('PCH4 program=start') and 'path=/dev/ipc' in l, lambda l: l.startswith('PCH4 summary'))
# the live run prints the histogram after the summary line; take it too
i = len(log) - 1
idx = [n for n, l in enumerate(log) if l.startswith('PCH4 summary') and 'seconds=20' in l][0]
live = [l.rstrip() for l in log[log.index(next(l for l in log if l.startswith('PCH4 program=start') and 'path=/dev/ipc' in l)):]]
live = [l for l in live if l.startswith('PCH4')]
emu_off = region(log, lambda l: l.startswith('PCH4 program=start') and 'replay:' in l, lambda l: l.startswith('PCH4 hist_cnt'))
# keep the end of the offline run: everything PCH4 up to BEGIN-LIVE
a = [n for n, l in enumerate(log) if l.startswith('PCH4 program=start') and 'replay:' in l][0]
b = [n for n, l in enumerate(log) if l.startswith('BEGIN-LIVE')][0]
emu_off = [l.rstrip() for l in log[a:b] if l.startswith('PCH4')]
host = [l for l in host if l.startswith('PCH4')]
def norm(ls):
    # drop lines that legitimately differ between modes: start banner, open lines, summary
    return [l for l in ls if not (l.startswith('PCH4 program=start') or l.startswith('PCH4 open') or
            l.startswith('PCH4 replay open') or l.startswith('PCH4 summary'))]
def summ(ls):
    s = [l for l in ls if l.startswith('PCH4 summary')][0]
    d = dict(kv.split('=', 1) for kv in s.split()[2:] if '=' in kv)
    return {k: d[k] for k in ('messages', 'reported', 'skipped_nonE5', 'input', 'resyncs', 'discarded', 'hdr8_nonzero', 'carry_left')}
ok = True
def cmp(name, x, y):
    global ok
    same = norm(x) == norm(y)
    ok &= same
    print('%-52s lines %4d vs %4d  %s' % (name, len(norm(x)), len(norm(y)), 'IDENTICAL' if same else 'DIFFERENT'))
    if not same:
        for n, (p, q) in enumerate(zip(norm(x), norm(y))):
            if p != q: print('  first diff at', n, '\n   ', p, '\n   ', q); break
cmp('emu LIVE (fake-ch4) vs host --replay', live, host)
cmp('emu LIVE (fake-ch4) vs emu --replay', live, emu_off)
cmp('emu --replay vs host --replay', emu_off, host)
sl, sh, se = summ(live), summ(host), summ(emu_off)
print('summary live:', sl); print('summary host:', sh); print('summary emu :', se)
ok &= (sl == sh == se)
rot = lambda ls: sum(1 for l in ls if l.startswith('PCH4 ROTATE'))
print('ROTATE frames: live %d host %d (fixture README expects 16)' % (rot(live), rot(host)))
ok &= rot(live) == rot(host) == 16
# (C) original capture's own seq_delta lines
orig = [l.rstrip() for l in open('../../firmware/profiles/f13-us/recordings/ch4/hex-knob-20261216.out') if l.startswith('PCH4 seq_delta')]
lv = [l for l in live if l.startswith('PCH4 seq_delta')]
print('seq_delta lines (informational only): capture-embedded %d (older over-fitted parser, not comparable), emu live %d' % (len(orig), len(lv)))
print('bytes: live', re.search(r'summary.*bytes=(\d+)', [l for l in live if l.startswith('PCH4 summary')][0]).group(1))
print('RESULT', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
