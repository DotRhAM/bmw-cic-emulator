#!/usr/bin/env python3
"""M5 runner: boot the car's HmiMain (as m4-run.py), then drive it with iDrive controller input through fake-mtp's
inject file (-i /dev/shmem/inj, commands typed on the guest console) and check that the screen reacts.

  m5-run.py                    acceptance run (menu -> rot +1 -> press), prints PASS/FAIL 3/3, writes m5-menu/rot/press.png
  (interactive driving moved to the shipped runner: cic-play.py + cic-ctl.py, control socket; --interactive/--script retired)
Python stdlib only.  Artefacts in --out (default var/runs/m5-run/): m5-console<tag>.log, m5-*.png/.ppm, qemu-m5<tag>.log.
Labels: results printed here are what this run saw (proven only for this run)."""
import argparse, json, os, re, socket, subprocess, sys, tempfile, threading, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE)); import paths
from ifsentry import ifs_entry
ap = argparse.ArgumentParser()
ap.add_argument('--ifs', default=paths.image('cic-plain.ifs'))
ap.add_argument('--qemu', default=paths.QEMU_BIN)
ap.add_argument('--tag', default='')
ap.add_argument('--out', default='')
ap.add_argument('--menu-wait', type=int, default=45, help='seconds after launch to wait for the menu to be drawn')
ap.add_argument('--settle', type=float, default=2.5, help='seconds to wait after an input before the screendump')
ap.add_argument('--prime-wait', type=float, default=25)
ap.add_argument("--nm-wait", type=float, default=20)
ap.add_argument('--guest', default='ksh /etc/cic.sh')
ap.add_argument('--hmiargs', default='')
ap.add_argument('--press-cmd', default='click', help='inject command used for the press step')
ap.add_argument('--rot-cmd', default='rot 1')
ap.add_argument('--back-cmd', default='', help="optional 4th step: inject command expected to leave the opened entry (e.g. 'key 2')")
ap.add_argument('--charms', type=float, default=0.02, help='console seconds per typed char for inject commands')
ap.add_argument('--qemu-args', default='', help='extra QEMU arguments (shell-split), e.g. a -plugin')
ap.add_argument('--snapshot', choices=['auto', 'off', 'refresh'], default='auto', help='boot snapshot at HMI-ready (emu/play-notes/snapshots.md)')
ap.add_argument('--prof', default='', help='pcprof plugin output prefix: adds the plugin and snapshots at menu/rot/press/back (emu/tools/pcprof)')
a = ap.parse_args()
a.out = os.path.abspath(a.out) if a.out else paths.run_dir('m5-run'); os.makedirs(a.out, exist_ok=True)
INJ = '/dev/shmem/inj'

def qmp(sock_path, cmds, timeout=15):
    s = socket.socket(socket.AF_UNIX); s.settimeout(timeout)
    for _ in range(100):
        try: s.connect(sock_path); break
        except OSError: time.sleep(0.1)
    f = s.makefile('rw'); f.readline()
    def call(c):
        f.write(json.dumps(c) + '\n'); f.flush()
        while True:
            r = json.loads(f.readline())
            if 'return' in r or 'error' in r: return r
    call({'execute': 'qmp_capabilities'})
    out = [call(c) for c in cmds]; s.close(); return out

def read_ppm(p):
    d = open(p, 'rb').read(); m = re.match(rb'P6\s+(\d+)\s+(\d+)\s+(\d+)\s', d)
    w, h = int(m.group(1)), int(m.group(2)); return w, h, d[m.end():]

def diff(p1, p2, region=None):
    """pixel diff between two ppm files: (n_pixels_differing, bbox or None, n_nonblack_in_p2)"""
    w, h, A = read_ppm(p1); w2, h2, B = read_ppm(p2)
    if (w, h) != (w2, h2): return -1, None, 0
    x0, y0, x1, y1 = region or (0, 0, w, h)
    n = 0; bb = [w, h, -1, -1]
    for y in range(y0, y1):
        ra = A[(y * w + x0) * 3:(y * w + x1) * 3]; rb = B[(y * w + x0) * 3:(y * w + x1) * 3]
        if ra == rb: continue
        for x in range(x1 - x0):
            if ra[3 * x:3 * x + 3] != rb[3 * x:3 * x + 3]:
                n += 1; X = x + x0
                if X < bb[0]: bb[0] = X
                if X > bb[2]: bb[2] = X
                if y < bb[1]: bb[1] = y
                if y > bb[3]: bb[3] = y
    return n, (bb if n else None), 0

def nonblack(p):
    w, h, A = read_ppm(p); z = bytes(3); return sum(1 for i in range(0, len(A), 3) if A[i:i + 3] != z)

def sel_row(p):
    """index of the main-menu row carrying the orange selection frame, or None.  The frame's top edge is a run of >300 orange
    pixels in x 200..1230 (US layout frame starts at x=232, the old German one at 520); rows are 50 px apart, row 0 at y=69."""
    w, h, A = read_ppm(p)
    for y in range(h):
        n = 0
        for x in range(200, min(w, 1230)):
            i = (y * w + x) * 3
            if A[i] > 200 and 30 < A[i + 1] < 110 and A[i + 2] < 60: n += 1
        if n > 300: return (y - 69) // 50 if (y - 69) % 50 < 4 else None
    return None

work = tempfile.mkdtemp(prefix='m5run'); sock = os.path.join(work, 'qmp.sock')
entry = ifs_entry(a.ifs)
cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % sock, '-serial', 'null', '-serial', 'stdio',
       '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs, '-device', 'loader,addr=%s,cpu-num=0' % entry,
       '-display', 'none', '-d', 'guest_errors,unimp', '-D', os.path.join(a.out, 'qemu-m5%s.log' % a.tag)]
import shlex
cmd += shlex.split(a.qemu_args)
if a.prof: cmd += ['-plugin', os.path.join(paths.EMU_TOOLS, 'pcprof/pcprof.dylib') + ',out=' + a.prof]
def prof_snap(label):
    if not a.prof: return
    open(a.prof + '.trig', 'w').write(label + '\n')
    for _ in range(100):
        if not os.path.exists(a.prof + '.trig'): break
        time.sleep(0.05)
import snapshot as cicsnap          # emulator/runner/snapshot.py: start from the HMI-ready state of an earlier cold boot of the same inputs
snap = cicsnap.Snap('m5', {'qemu': cicsnap.file_id(a.qemu), 'ifs': cicsnap.file_id(a.ifs), 'qemu_args': a.qemu_args, 'guest': a.guest, 'hmiargs': a.hmiargs,
                           'nm_wait': a.nm_wait, 'prime_wait': a.prime_wait, 'charms': a.charms,
                           'sources': cicsnap.sources_id([os.path.join(HERE, f) for f in ('m5-run.py', 'snapshot.py', 'ifsentry.py')])},
                    mode=a.snapshot, eligible=not a.prof, why='--prof: the profiler must see the boot')
if snap.mode != 'off': print('[snapshot] %s: %s' % (snap.action, snap.why), flush=True)
cmd += snap.qemu_args()
q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = bytearray()
def rd():
    while True:
        b = q.stdout.read1(65536)
        if not b: break
        out.extend(b)
        try: open(os.path.join(a.out, 'm5-live%s.log' % a.tag), 'ab').write(b)
        except Exception: pass
threading.Thread(target=rd, daemon=True).start()
tx = threading.Lock()
def wait_for(s, t, start=0):
    end = time.time() + t
    while time.time() < end:
        if s in bytes(out[start:]): return True
        if q.poll() is not None: return False
        time.sleep(0.2)
    return False
def typ(c, d=0.05):
    with tx:
        for ch in c.encode() + b'\r':
            try: q.stdin.write(bytes([ch])); q.stdin.flush()
            except Exception: return
            time.sleep(d)
def inj(c):
    typ('echo "%s" >> %s' % (c, INJ), a.charms)
def shot(name, ppm_only=False):
    """screendump -> out/m5-<name>.png and .ppm; returns ppm path"""
    p = os.path.join(a.out, 'm5-%s' % name)
    qmp(sock, [{'execute': 'screendump', 'arguments': {'filename': p + '.ppm', 'format': 'ppm'}},
               {'execute': 'screendump', 'arguments': {'filename': p + '.png', 'format': 'png'}}])
    return p + '.ppm'
def dump_logs(tag):
    """cat otf.log and mtp.log to the console between markers; return (otf lines, mtp lines) dumped"""
    typ('echo OTFB-%s; while read -r l; do echo "$l"; done < /dev/shmem/otf.log; echo OTFE-%s' % (tag, tag), 0.01)
    wait_for(('\nOTFE-%s' % tag).encode(), 90, max(0, len(out) - 400000))
    typ('echo MTPB-%s; while read -r l; do echo "$l"; done < /dev/shmem/mtp.log; echo MTPE-%s' % (tag, tag), 0.01)
    wait_for(('\nMTPE-%s' % tag).encode(), 90, max(0, len(out) - 400000))
def dump_drv(tag):
    typ('echo DRVB-%s; while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log; echo DRVE-%s' % (tag, tag), 0.01)
    wait_for(('\nDRVE-%s' % tag).encode(), 120, max(0, len(out) - 800000))
def section(b, e):
    t = bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n').decode('latin1')
    i = t.rfind(b); j = t.rfind(e)
    return t[i:j].split('\n')[1:] if i >= 0 and j > i else []

res = {}
t0 = time.time()
if snap.action == 'restore':
    facts, con = snap.restore(lambda c: qmp(sock, c)); out.extend(con); res.update(facts['res']); qmp(sock, [{'execute': 'cont'}])
    print('[snapshot] restored in %.1f s (cold boot to HMI-ready was %.0f s)' % (time.time() - t0, facts['ready_s']), flush=True)
def boot():
  res['ksh'] = wait_for(b'starting ksh', 60); time.sleep(3)
  typ('export HMIARGS="%s" LMARGS="" MTPARGS="-q /etc/mtp-queue.txt -i %s" OTF="1" EEP="1"' % (a.hmiargs, INJ)); time.sleep(1)
  typ(a.guest)
  res['launched'] = wait_for(b'M4-HMI-LAUNCHED', 400)
  tl = time.time()
  # wait for the menu: screen has content and stops changing
  prev = None; menu = None; first = os.path.join(a.out, 'm5-boot.ppm')
  while time.time() - tl < a.menu_wait + 10 and q.poll() is None:
      time.sleep(3)
      if time.time() - tl < 8: continue
      p = shot('boot'); nb = nonblack(p)
      if nb > 50000: menu = p; res['t_menu_s'] = round(time.time() - tl, 1); break
  res['menu_nonblack_px'] = nonblack(shot('boot')) if q.poll() is None else 0
  time.sleep(4)   # let transient drawing finish
  p0 = shot('menu'); res['menu_nonblack_px'] = nonblack(p0)
def nm_bootstrap():
    """NetworkMaster is FBlock 02.00 here (proven: proxy id bytes). Send CentralRegistry (0xA01) then Configuration=2 (OK) so that
    CSvcProxyManager activates the remote proxies (E5.01 -> state 2)."""
    ent = [(0xE5, 1), (0xE5, 0xF), (0xE5, 2), (5, 0), (0xD1, 2), (0xC9, 0), (0xCF, 1), (0x10, 1), (0x6F, 1)]
    pl = b''.join(bytes([0x01, i + 1, fb, inst]) for i, (fb, inst) in enumerate(ent))
    n = 12 + len(pl)
    t = bytes([n >> 8, n & 255, 2, 0, 1, 0, 2, 0, 0x0A, 0x01, 0x0C, 0]) + pl
    c = bytes([0, 13, 2, 0, 1, 0, 2, 0, 0x0A, 0x00, 0x0C, 0, 2])
    inj('hex ' + ' '.join('%02X' % x for x in t)); time.sleep(2)
    inj('hex ' + ' '.join('%02X' % x for x in c)); time.sleep(a.nm_wait)
    # screen enable: Monitor 6F.01 fkt 0x400 MonitorStatusFront and D1.02 fkt 0x432 UserMonitorControl status (payload 01 = on; PROBED, not car data)
    for fb, inst, fkt in ((0x6F, 1, 0x400), (0xD1, 2, 0x432)):
        inj('hex 00 0D 02 00 01 00 %02X %02X %02X %02X 0C 00 01' % (fb, inst, fkt >> 8, fkt & 255)); time.sleep(2)
    time.sleep(a.prime_wait)
    # first ZBE message makes HmiMain send its 0xC30 config; fake-mtp acks it
T_INJ = [0.0, None]
def settle_shot(name):
    # timing: poll the screen until it has changed and then not changed for 4 s (60 s cap); t_<name>_s = seconds from the START of typing the inject command
    # (T_INJ, set just before inj()) to the last change, compared against the frame shown before the inject
    t0 = T_INJ[0]; prevb = open(T_INJ[1], 'rb').read() if T_INJ[1] else b''; last = t0
    while time.time() - t0 < max(a.settle, 60):
        time.sleep(0.25); b = open(shot(name + '_t'), 'rb').read()
        if b != prevb: last = time.time(); prevb = b
        elif last > t0 and time.time() - last >= 4: break     # first change seen, then 4 s without change
    res['t_%s_s' % name] = round(last - t0, 2)
    prof_snap(name)
    rest = a.settle - (time.time() - t0)
    if rest > 0: time.sleep(rest)
    p = shot(name + '_a'); time.sleep(2); p2 = shot(name)
    return p2, diff(p, p2)[0]

results = []
try:
    if True:
        # acceptance
        if snap.action != 'restore':
            boot(); nm_bootstrap()
            if snap.action == 'create':
                try:
                    snap.save(lambda c: qmp(sock, c), {'res': dict(res), 'ready_s': round(time.time() - t0, 1)}, bytes(out))
                    print('[snapshot] saved %s in %.1f s' % (snap.saved, snap.save_s), flush=True)
                except Exception as e: print('[snapshot] save failed: %s' % e, flush=True)
        if snap.mode != 'off':           # same on the cold and the restored path: console + guest timer answer at HMI-ready
            m = len(out); th = time.time(); typ('/bin/sleep 1; echo SNAPH""OK', 0.02); okh = wait_for(b'SNAPHOK', 60, m)
            print('[snapshot] health at HMI-ready (%s): console + guest timer %s (%.2f s)' % ('restored' if snap.restored else 'cold', 'ok' if okh else 'FAILED', time.time() - th), flush=True)
        p0 = shot('menu')
        dump_logs('pre')
        ok1 = res['menu_nonblack_px'] > 50000
        results.append(('menu drawn (nonblack px %d)' % res['menu_nonblack_px'], ok1))
        prof_snap('menu')
        typ('echo INJ-ROT', 0.02)
        T_INJ[:] = [time.time(), p0]
        inj(a.rot_cmd)
        p1, stab = settle_shot('rot')
        n, bb, _ = diff(p0, p1)
        r0, r1 = sel_row(p0), sel_row(p1)
        want = int(a.rot_cmd.split()[1]) if a.rot_cmd.startswith('rot ') else None
        # the highlight must move by exactly the commanded number of detents (a bare pixel diff also passes on a wrong row)
        ok2 = n > 200 and r0 is not None and r1 is not None and (want is None or r1 - r0 == want)
        results.append(('rotate moves the highlight by %s row(s): row %s -> %s (diff px %d, bbox %s, frame unstable %d px)' % (want, r0, r1, n, bb, stab), ok2))
        typ('echo INJ-PRESS', 0.02)
        prof_snap('prepress')
        T_INJ[:] = [time.time(), p1]
        inj(a.press_cmd)
        p2, stab2 = settle_shot('press')
        n2, bb2, _ = diff(p1, p2)
        dump_logs('post'); dump_drv('post')
        otf_pre = section('OTFB-pre', 'OTFE-pre'); otf_post = section('OTFB-post', 'OTFE-post')
        new_otf = max(0, len(otf_post) - len(otf_pre))
        ok3 = n2 > 2000   # OTF line count is heartbeat noise, not evidence
        results.append(('press changes screen (diff px %d, bbox %s, new OTF lines %d)' % (n2, bb2, new_otf), ok3))
        if a.back_cmd:
            # press opened the selected entry; the back key must return to the main menu with the same row selected
            typ('echo INJ-BACK', 0.02)
            prof_snap('preback')
            T_INJ[:] = [time.time(), p2]
            inj(a.back_cmd)
            p3, stab3 = settle_shot('back')
            n3, bb3, _ = diff(p1, p3)
            results.append(('back (%s) returns to the pre-press frame (diff px vs rot frame %d, bbox %s, selected row %s)' % (a.back_cmd, n3, bb3, sel_row(p3)), n3 == 0))
finally:
    res['qemu_alive'] = q.poll() is None
    q.terminate()
    try: q.wait(5)
    except Exception: q.kill()
    for e in ('', ): pass
    open(os.path.join(a.out, 'm5-console%s.log' % a.tag), 'wb').write(bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
    shutil.rmtree(work, ignore_errors=True)
    for f in ('menu', 'rot', 'press'):
        pass
print(json.dumps(res))
for d, ok in results: print('PASS' if ok else 'FAIL', d)
if results: print('%d/%d' % (sum(1 for _, o in results if o), len(results)))
