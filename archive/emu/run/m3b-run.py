#!/usr/bin/env python3
"""M3b runner: boot m3.ifs on QEMU (r2d + SM501), start io-display + our libgf client from the guest
shell, take a QMP screendump, check pixels.

  m3b-run.py                      one run: boot, `ksh /etc/m3b.sh draw`, wait for DRAWN, screendump, pixel check
  m3b-run.py --probe              run /etc/m3b.sh lm (inventory only), no pixel check
  m3b-run.py --runs 5             repeat (fresh QEMU each time); exit 0 only if all pass
  m3b-run.py --display cocoa      show the window (or --vnc :1) instead of headless
  m3b-run.py --keep               leave QEMU running for N seconds after the check (--hold)

Artefacts (last run): m3b-screen.png, m3b-screen.ppm, m3b-console.log, qemu-m3b.log in --out (default: this dir).
Console input is typed at 50 ms/char (the SCIF has no flow control).  Exit code 0 = all runs passed.
Python stdlib only."""
import argparse, json, os, shutil, socket, struct, subprocess, sys, tempfile, threading, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--runs', type=int, default=1)
ap.add_argument('--probe', action='store_true')
ap.add_argument('--ifs', default=os.path.join(HERE, '../ifs/out/m3b.ifs'))
ap.add_argument('--qemu', default=os.path.join(HERE, '../qemu-build/qemu-system-sh4'))
ap.add_argument('--entry', default=None)
ap.add_argument('--display', default='none')
ap.add_argument('--vnc', default=None)
ap.add_argument('--out', default=HERE)
ap.add_argument('--hold', type=int, default=0, help='seconds to keep QEMU alive after the check')
ap.add_argument('--timeout', type=int, default=240)
ap.add_argument('--dflags', default='guest_errors,unimp')
ap.add_argument('--cmd', default=None, help='shell command to type instead of the default')
ap.add_argument('--drvlog', action='store_true', help='dump the driver trace (/dev/shmem/qsm501.log) into the console log at the end')
ap.add_argument('--no-check', action='store_true')
ap.add_argument('--shell-check', action='store_true', help='after the check, type `uname -a` and expect the QNX banner (M1 regression)')
a = ap.parse_args()
if a.entry is None:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ifsentry import ifs_entry
    a.entry = ifs_entry(a.ifs)

# ---- the pattern: must match emu/m3/m3gf.c pixel_at() -------------------------------------------
BARS = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
BLOCKS = [(0x10, 0x20, 0x30), (0x40, 0x50, 0x60), (0x80, 0x90, 0xA0), (0xF0, 0xE0, 0xD0)]

def expected(x, y, W, H):
    if x < 2 or y < 2 or x >= W - 2 or y >= H - 2: return (255, 255, 255)
    if 16 <= y < H - 96: return BARS[x * 8 // W]
    if H - 96 <= y < H - 48:
        g = x * 255 // (W - 1); return (g, g, g)
    if H - 48 <= y < H - 16: return BLOCKS[x * 4 // W]
    return (0x20, 0x20, 0x20)

def read_ppm(path):
    d = open(path, 'rb').read()
    # P6\nW H\n255\n
    parts = []; i = 0
    while len(parts) < 4:
        while d[i:i + 1].isspace(): i += 1
        j = i
        while not d[j:j + 1].isspace(): j += 1
        parts.append(d[i:j]); i = j
    i += 1
    assert parts[0] == b'P6' and parts[3] == b'255', parts
    W, H = int(parts[1]), int(parts[2])
    return W, H, d[i:i + W * H * 3]

def check_pixels(path, tol=2):
    W, H, px = read_ppm(path)
    bad = []; n = 0
    pts = []
    for bx in range(8):                       # centre of every bar, three rows
        for y in (20, H // 2, H - 100):
            pts.append((bx * W // 8 + W // 16, y))
    for bx in range(4):                       # solid blocks
        pts.append((bx * W // 4 + W // 8, H - 32))
    for x in (1, 5, W // 3, W // 2, W - 6, W - 2): pts.append((x, H - 70))   # gradient
    for p in ((0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1), (1, H // 2), (W - 2, H // 2), (W // 2, 0), (W // 2, H - 1)):
        pts.append(p)                         # border
    pts.append((W // 2, 10)); pts.append((W // 2, H - 10))  # background strips
    for (x, y) in pts:
        got = tuple(px[(y * W + x) * 3:(y * W + x) * 3 + 3]); exp = expected(x, y, W, H); n += 1
        if any(abs(g - e) > tol for g, e in zip(got, exp)): bad.append(((x, y), exp, got))
    return W, H, n, bad

def qmp(sock_path, cmds, timeout=10):
    s = socket.socket(socket.AF_UNIX); s.settimeout(timeout)
    for _ in range(100):
        try: s.connect(sock_path); break
        except OSError: time.sleep(0.1)
    f = s.makefile('rw'); f.readline()
    out = []
    def call(c):
        f.write(json.dumps(c) + '\n'); f.flush()
        while True:
            r = json.loads(f.readline())
            if 'return' in r or 'error' in r: return r
    call({'execute': 'qmp_capabilities'})
    for c in cmds: out.append(call(c))
    s.close(); return out

def one(i):
    work = tempfile.mkdtemp(prefix='m3brun')
    sock = os.path.join(work, 'qmp.sock')
    qlog = os.path.join(a.out, 'qemu-m3b.log')
    cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % sock,
           '-serial', 'null', '-serial', 'stdio', '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs,
           '-device', 'loader,addr=%s,cpu-num=0' % a.entry, '-d', a.dflags, '-D', qlog]
    cmd += ['-display', a.display] if not a.vnc else ['-display', 'none', '-vnc', a.vnc]
    q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = bytearray()
    def rd():
        while True:
            b = q.stdout.read1(65536)
            if not b: break
            out.extend(b)
    threading.Thread(target=rd, daemon=True).start()
    def wait_for(s, t, start=0):
        end = time.time() + t
        while time.time() < end:
            if s in bytes(out[start:]): return True
            if q.poll() is not None: return False
            time.sleep(0.2)
        return False
    def typ(c):
        for ch in c.encode() + b'\r':
            q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
    res = {'run': i}
    ok = wait_for(b'starting ksh', 60); res['ksh'] = ok
    time.sleep(3)
    mode = 'lm' if a.probe else 'draw'
    mark = len(out)
    typ(a.cmd or 'ksh /etc/m3b.sh %s' % mode)
    done = b'M3-DONE' if a.probe else b'M3BC-DRAWN'
    res['drawn'] = wait_for(done, a.timeout, mark)
    if res['drawn'] and not a.probe: time.sleep(2)     # let the panel scan out a few frames
    if not a.no_check and res['drawn'] and not a.probe:
        ppm = os.path.join(work, 's.ppm'); png = os.path.join(work, 's.png')
        try:
            r = qmp(sock, [{'execute': 'screendump', 'arguments': {'filename': ppm, 'format': 'ppm'}},
                           {'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}])
            res['screendump'] = [('error' in x) for x in r] == [False, False]
        except Exception as e:
            res['screendump'] = False; res['qmp_error'] = repr(e)[:120]; res['qemu_alive'] = q.poll() is None
        if res['screendump']:
            W, H, n, bad = check_pixels(ppm)
            res.update(size='%dx%d' % (W, H), points=n, bad=len(bad), pixels_ok=(not bad and (W, H) == (1280, 480)))
            if bad: res['first_bad'] = bad[:4]
            shutil.copy(png, os.path.join(a.out, 'm3b-screen.png')); shutil.copy(ppm, os.path.join(a.out, 'm3b-screen.ppm'))
    if a.drvlog:
        typ('echo DRVLOG-BEGIN; while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log; echo DRVLOG-END'); wait_for(b'\nDRVLOG-END', 30)
    if a.shell_check:
        mark = len(out); typ('uname -a'); res['shell'] = wait_for(b'QNX l6target', 30, mark)
    if a.hold: time.sleep(a.hold)
    res['qemu_alive'] = q.poll() is None
    q.terminate()
    try: q.wait(5)
    except Exception: q.kill()
    open(os.path.join(a.out, 'm3b-console.log'), 'wb').write(bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
    shutil.rmtree(work, ignore_errors=True)
    return res

allok = True
for i in range(1, a.runs + 1):
    r = one(i)
    print(json.dumps(r), flush=True)
    good = r.get('ksh') and r.get('drawn') and (a.probe or a.no_check or r.get('pixels_ok'))
    if a.shell_check and not r.get('shell'): good = False
    allok &= bool(good)
print('RESULT', 'PASS' if allok else 'FAIL')
sys.exit(0 if allok else 1)
