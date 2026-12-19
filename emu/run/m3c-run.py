#!/usr/bin/env python3
"""M3c runner: compositor / host-blit tests on the emulated CIC display (QEMU r2d + SM501, our devg-qsm501.so).

  m3c-run.py --mode blit      m3cb: gf_draw_blit2 from every source-surface kind; PASS = all kinds copy
  m3c-run.py --mode layers    m3cl: 8 layers driven directly through libgf (viewports, z-order, blend, chroma, rgb565); pixel check
  m3c-run.py --mode lm        the car's layermanager + two m3cc client displayables on different layers; pixel check
        --cfg car|single      layermanager.cfg: the car's 8-layer one (needs qsm501 layers=8, see --conf) or the 1-layer one
  --runs N                    repeat (fresh QEMU each); exit 0 only if all pass
Artefacts (last run): m3c-<mode>-screen.png/.ppm, m3c-<mode>-console.log in --out.  Python stdlib only."""
import argparse, json, os, shutil, socket, struct, subprocess, sys, tempfile, threading, time, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('--mode', default='layers', choices=['blit', 'layers', 'lm'])
ap.add_argument('--cfg', default='car', choices=['car', 'single'])
ap.add_argument('--runs', type=int, default=1)
ap.add_argument('--ifs', default=os.path.join(HERE, '../ifs/out/m3c.ifs'))
ap.add_argument('--qemu', default=os.path.join(HERE, '../qemu-build/qemu-system-sh4'))
ap.add_argument('--entry', default=None)
ap.add_argument('--display', default='none')
ap.add_argument('--out', default=HERE)
ap.add_argument('--timeout', type=int, default=300)
ap.add_argument('--dflags', default='guest_errors,unimp')
ap.add_argument('--extra', default='', help='extra QEMU args (e.g. "-global sm501.vram-size=33554432")')
ap.add_argument('--env', default='', help='extra shell env prefix for the guest script, e.g. "LMASK=1 LSKIP=7"')
ap.add_argument('--drvlog', action='store_true', help='dump the driver trace into the console log at the end')
ap.add_argument('--shell-check', action='store_true')
ap.add_argument('--settle', type=float, default=3.0)
a = ap.parse_args()
if a.entry is None:
    sys.path.insert(0, HERE)
    from ifsentry import ifs_entry
    a.entry = ifs_entry(a.ifs)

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


def px_at(d, x, y):
    W, H, px = d
    return tuple(px[(y * W + x) * 3:(y * W + x) * 3 + 3])

# ---- expected pixels per mode: (x, y, (r,g,b), tolerance, label) ------------------------------------------------
BG = (0x20, 0x40, 0x60)
CHECKS = {
 'layers': [
   (10, 10, BG, 2, 'L0 background'), (1270, 470, BG, 2, 'L0 corner'),
   (150, 60, (255, 0, 0), 2, 'L1 only (red)'),
   (350, 280, (0, 255, 0), 2, 'L2 only (green)'),
   (400, 150, (255, 0, 0), 2, 'L1 over L2 (custom z-order 0,2,1,...)'),
   (650, 250, (0, 128, 128), 3, 'L3 50% blue over L2 green'),
   (800, 300, (16, 32, 175), 3, 'L3 50% blue over L0'),
   (100, 400, BG, 2, 'L4 chroma-keyed half shows L0'),
   (200, 400, (255, 255, 0), 2, 'L4 opaque half (yellow)'),
   (1050, 60, (255, 255, 255), 8, 'L5 rgb565 src viewport (white half only)'),
   (1000, 60, (255, 255, 255), 8, 'L5 left edge of dst is the white half'),
   (1160, 60, BG, 2, 'right of L5 dst'),
   (700, 450, BG, 2, 'L7 disabled (red) not shown'),
   (60, 20, BG, 2, 'above L1/L2'),
 ],
 'lm': [],
}
# car cfg, layersOrder (bottom to top) 0,6,1,3,4,5,7,2: cid 301 (A, 900x480 at 0,0) -> gf layer 2 = TOP, cid 302 (B, 400x200 at 600,100) -> layer 7 below it,
# layer 0 = the server's black background.  A: left half (0x20,0x40,0x60), right half (0x00,0x60,0x40) from x=450; B: left half orange, right half (223,160,32) from local x=200.
CHECKS['lm'] = [
   (100, 100, (0x20, 0x40, 0x60), 2, 'A left half (layer 2)'),
   (500, 400, (0x00, 0x60, 0x40), 2, 'A right half (layer 2)'),
   (700, 150, (0x00, 0x60, 0x40), 2, 'overlap A/B: A (layer 2) is above B (layer 7)'),
   (850, 250, (0x00, 0x60, 0x40), 2, 'overlap A/B lower part'),
   (950, 150, (223, 160, 32), 2, 'B only, right half (layer 7)'),
   (990, 290, (223, 160, 32), 2, 'B only, bottom-right corner'),
   (1100, 400, (0, 0, 0), 2, 'uncovered: layer 0 black background'),
   (1100, 50, (0, 0, 0), 2, 'uncovered top right'),
   (950, 320, (0, 0, 0), 2, 'below B'),
]

def check_png(path, mode):
    d = read_ppm(path); W, H, _ = d
    bad = []; n = 0
    for (x, y, exp, tol, label) in CHECKS[mode]:
        got = px_at(d, x, y); n += 1
        if any(abs(g - e) > tol for g, e in zip(got, exp)): bad.append((label, (x, y), exp, got))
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
    work = tempfile.mkdtemp(prefix='m3crun')
    sock = os.path.join(work, 'qmp.sock')
    qlog = os.path.join(a.out, 'qemu-m3c.log')
    cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % sock,
           '-serial', 'null', '-serial', 'stdio', '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs,
           '-device', 'loader,addr=%s,cpu-num=0' % a.entry, '-d', a.dflags, '-D', qlog] + a.extra.split()
    cmd += ['-display', a.display]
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
    res = {'run': i, 'mode': a.mode}
    res['ksh'] = wait_for(b'starting ksh', 60)
    time.sleep(3)
    mark = len(out)
    env = a.env + ' ' if a.env else ''
    if a.mode == 'lm': env += 'CFG=/etc/layermanager%s.cfg ' % ('-car' if a.cfg == 'car' else '')
    typ("%sksh /etc/m3c.sh %s" % (env, {'blit': 'blit', 'layers': 'layers', 'lm': 'lm'}[a.mode]))
    done = {'blit': b'M3CB-DONE', 'layers': b'M3CL-DRAWN', 'lm': b'M3CC-ALLDRAWN'}[a.mode]
    res['done'] = wait_for(done, a.timeout, mark)
    text = bytes(out[mark:]).decode('latin1')
    if a.mode == 'blit':
        lines = [l.strip() for l in text.replace('\r', '\n').split('\n') if l.strip().startswith('M3CB case=') and 'blit_rc' in l]
        res['cases'] = len(lines); res['failed'] = [l for l in lines if l.endswith('FAIL')]
        res['pixels_ok'] = bool(res['done'] and lines and not res['failed'] and 'M3CB-DONE fails=0' in text)
    elif res['done']:
        time.sleep(a.settle)
        ppm = os.path.join(work, 's.ppm'); png = os.path.join(work, 's.png')
        try:
            r = qmp(sock, [{'execute': 'screendump', 'arguments': {'filename': ppm, 'format': 'ppm'}},
                           {'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}])
            res['screendump'] = [('error' in x) for x in r] == [False, False]
        except Exception as e:
            res['screendump'] = False; res['qmp_error'] = repr(e)[:120]
        if res.get('screendump'):
            W, H, n, bad = check_png(ppm, a.mode)
            res.update(size='%dx%d' % (W, H), points=n, bad=len(bad), pixels_ok=(not bad and (W, H) == (1280, 480)))
            if bad: res['first_bad'] = bad[:6]
            shutil.copy(png, os.path.join(a.out, 'm3c-%s-screen.png' % a.mode)); shutil.copy(ppm, os.path.join(a.out, 'm3c-%s-screen.ppm' % a.mode))
    if a.drvlog:
        typ('echo DRVLOG-BEGIN; while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log; echo DRVLOG-END'); wait_for(b'\nDRVLOG-END', 60)
    if a.shell_check:
        mark2 = len(out); typ('uname -a'); res['shell'] = wait_for(b'QNX l6target', 30, mark2)
    res['qemu_alive'] = q.poll() is None
    q.terminate()
    try: q.wait(5)
    except Exception: q.kill()
    open(os.path.join(a.out, 'm3c-%s-console.log' % a.mode), 'wb').write(bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
    shutil.rmtree(work, ignore_errors=True)
    return res

allok = True
for i in range(1, a.runs + 1):
    r = one(i)
    print(json.dumps(r), flush=True)
    good = r.get('ksh') and r.get('done') and r.get('pixels_ok')
    if a.shell_check and not r.get('shell'): good = False
    allok &= bool(good)
print('RESULT', 'PASS' if allok else 'FAIL')
sys.exit(0 if allok else 1)
