#!/usr/bin/env python3
"""One-command Doom-in-QEMU runner (emu/doom-notes/doom-emu.md).  Boots emu/ifs/out/doom.ifs, runs `ksh /etc/doom.sh`
(display stack + fake-ch4 + Doom), takes QMP screendumps, injects iDrive input through /dev/shmem/ch4.in.

  doom-run.py                       # acceptance A: unattended title/demo screenshots
  doom-run.py --test b              # acceptance B: inject input, diff screenshots, BACK hold quits Doom
  doom-run.py --steps 'wait 30;shot a;inj rot 1;wait 5;shot b'   # free-form (steps separated by ;)
Step verbs: wait SECS | shot NAME | inj <fake-ch4 inject command> | expect TEXT [SECS] | sh <guest command>
Outputs in --out (default emu/run): doom-<tag>-console.log, doom-<tag>-<shot>.png, doom-<tag>-qemu.log.
Python stdlib only; typing is 30 ms/char.  Exit code 0 when all `expect`s were met (and --test checks passed)."""
import argparse, json, os, socket, subprocess, sys, tempfile, threading, time, shutil, struct, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ifsentry import ifs_entry
ap = argparse.ArgumentParser()
ap.add_argument('--ifs', default=os.path.join(HERE, '../ifs/out/doom.ifs'))
ap.add_argument('--qemu', default=os.path.join(HERE, '../qemu-build/qemu-system-sh4'))
ap.add_argument('--test', choices=['a', 'b', 'c'], default='a')
ap.add_argument('--steps', default='')
ap.add_argument('--tag', default='1')
ap.add_argument('--out', default=HERE)
ap.add_argument('--doomms', default='150000', help='DOOM_MAX_MS time cap')
ap.add_argument('--doomargs', default='')
ap.add_argument('--doomenv', default='')
ap.add_argument('--replay', default='', help='guest path of a CH4 replay file instead of inject mode (e.g. /etc/ch4.replay)')
ap.add_argument('--scale', default='aspect')
ap.add_argument('--dflags', default='guest_errors,unimp')
ap.add_argument('--tail', type=int, default=20, help='seconds to wait at the end for the Doom exit line')
a = ap.parse_args()
P = lambda n: os.path.join(a.out, 'doom-%s-%s' % (a.tag, n))

def qmp(sock_path, cmds, timeout=30):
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

def png_rgb(path):
    d = open(path, 'rb').read(); i = 8; idat = b''; w = h = 0
    while i < len(d):
        ln, ty = struct.unpack('>I4s', d[i:i + 8])
        if ty == b'IHDR': w, h, bd, ct = struct.unpack('>IIBB', d[i + 8:i + 18])
        if ty == b'IDAT': idat += d[i + 8:i + 8 + ln]
        i += 12 + ln
    bpp = {2: 3, 6: 4}[ct]; raw = zlib.decompress(idat); st = w * bpp; rows = []; prev = bytearray(st); p = 0
    for _ in range(h):
        f = raw[p]; line = bytearray(raw[p + 1:p + 1 + st]); p += 1 + st
        for x in range(st):
            l = line[x - bpp] if x >= bpp else 0; u = prev[x]; ul = prev[x - bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + l) & 255
            elif f == 2: line[x] = (line[x] + u) & 255
            elif f == 3: line[x] = (line[x] + ((l + u) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(u - ul), abs(l - ul), abs(l + u - 2 * ul)
                line[x] = (line[x] + (l if pa <= pb and pa <= pc else (u if pb <= pc else ul))) & 255
        rows.append(line); prev = line
    return w, h, bpp, rows

def stats(path):
    """(w,h,nonblack_px, distinct_colours_sampled, red_px) -- red = clearly red (r>150,g<60,b<60), the id logo."""
    w, h, bpp, rows = png_rgb(path); nb = red = 0; cols = set()
    for y in range(0, h, 2):
        r = rows[y]
        for x in range(0, w, 2):
            R, G, B = r[x * bpp], r[x * bpp + 1], r[x * bpp + 2]
            if R or G or B: nb += 1
            if R > 150 and G < 60 and B < 60: red += 1
            cols.add((R >> 4, G >> 4, B >> 4))
    return dict(w=w, h=h, nonblack=nb * 4, colours=len(cols), red=red * 4)

def diff(p1, p2):
    w, h, bpp, r1 = png_rgb(p1); _, _, _, r2 = png_rgb(p2); n = 0
    for y in range(h):
        a1, a2 = r1[y], r2[y]
        if a1 != a2:
            for x in range(0, w * bpp, bpp):
                if a1[x:x + 3] != a2[x:x + 3]: n += 1
    return n

work = tempfile.mkdtemp(prefix='doomrun'); sock = os.path.join(work, 'qmp.sock')
entry = ifs_entry(a.ifs)
cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % sock, '-serial', 'null', '-serial', 'stdio',
       '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs, '-device', 'loader,addr=%s,cpu-num=0' % entry,
       '-display', 'none', '-d', a.dflags, '-D', P('qemu.log')]
q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = bytearray()
def rd():
    while True:
        b = q.stdout.read1(65536)
        if not b: break
        out.extend(b)
threading.Thread(target=rd, daemon=True).start()
def has(s, start=0): return s.encode() in bytes(out[start:])
def wait_for(s, t, start=0):
    end = time.time() + t
    while time.time() < end:
        if has(s, start): return True
        if q.poll() is not None: return has(s, start)
        time.sleep(0.2)
    return False
def typ(c):
    for ch in c.encode() + b'\r':
        try: q.stdin.write(bytes([ch])); q.stdin.flush()
        except Exception: return
        time.sleep(0.03)
def shot(name):
    png = P(name + '.png')
    try: r = qmp(sock, [{'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}]); ok = 'error' not in r[0]
    except Exception as e: ok = False
    return png if ok else None

if a.test == 'a' and not a.steps:
    steps = 'wait 20;shot t20;wait 20;shot t40;wait 20;shot t60;wait 20;shot t80'
elif a.test == 'b' and not a.steps:
    # title -> (knob press) main menu -> rotate -> press ; then BACK held 1.5 s quits
    steps = ('wait 25;shot title;inj click;wait 8;shot menu;inj pad down;inj padr down;wait 4;shot menu_dn;'
             'inj pad up;inj padr up;wait 4;shot menu_up;inj hold BACK 1500;expect DOOM exit: 40')
elif a.test == 'c' and not a.steps:
    # in-game (started with -warp/-skill via --doomargs): idle baseline, then knob rotation turns the view, pad moves, BACK quits
    steps = ('wait 20;shot g0;wait 4;shot g1;inj rot 4;wait 4;shot g2;inj pad up;wait 2;inj padr up;wait 3;shot g3;'
             'inj hold BACK 1500;expect DOOM exit: 40')
else: steps = a.steps

res = {'ok': True}; t0 = time.time()
res['ksh'] = wait_for('starting ksh', 90); time.sleep(3)
typ('export LMARGS="" DOOMMS="%s" DOOMSCALE="%s" DOOMARGS="%s" DOOMENV="%s" CH4REPLAY="%s"' % (a.doomms, a.scale, a.doomargs, a.doomenv, a.replay)); time.sleep(1)
mark = len(out)
typ('ksh /etc/doom.sh')
res['launched'] = wait_for('DOOM-LAUNCHED', 300, mark); tl = time.time(); res['boot_to_launch_s'] = round(tl - t0)
shots = {}; exp = {}
for st in [x.strip() for x in steps.split(';') if x.strip()]:
    v, _, arg = st.partition(' ')
    if q.poll() is not None and v != 'expect': break
    if v == 'wait': time.sleep(float(arg))
    elif v == 'shot':
        shots[arg] = shot(arg)
        if shots[arg]: res['shot_' + arg] = stats(shots[arg])
    elif v == 'inj': typ('echo "%s" >> /dev/shmem/ch4.in' % arg)
    elif v == 'sh': typ(arg)
    elif v == 'expect':
        s_, _, t_ = arg.rpartition(' ')
        try: tt = float(t_); s_ = s_
        except ValueError: s_, tt = arg, 20
        exp[s_] = wait_for(s_, tt, mark)
res['expect'] = exp
time.sleep(1)
# final: wait for Doom's own exit line (time cap) then collect
if not has('DOOM exit:', mark): wait_for('DOOM exit:', a.tail, mark)
res['doom_exit'] = [l for l in bytes(out[mark:]).decode('latin1').replace('\r', '\n').split('\n') if l.startswith('DOOM exit') or l.startswith('DOOM stats') or l.startswith('DOOM input') or l.startswith('DOOM hardkey')][-12:]
q.terminate()
try: q.wait(5)
except Exception: q.kill()
open(P('console.log'), 'wb').write(bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
if a.test == 'c' and not a.steps:
    d = {}
    for x, y in [('g0', 'g1'), ('g1', 'g2'), ('g2', 'g3')]:
        if shots.get(x) and shots.get(y): d['%s>%s' % (x, y)] = diff(shots[x], shots[y])
    res['diffpx'] = d
    res['pass_rot_turns_view'] = d.get('g1>g2', 0) > 3 * max(d.get('g0>g1', 0), 2000)
    res['pass_pad_moves'] = d.get('g2>g3', 0) > 3 * max(d.get('g0>g1', 0), 2000)
    res['pass_back_quit'] = any(exp.values()) and any('BACK long press' in l for l in res['doom_exit'])
    res['ok'] = res['pass_rot_turns_view'] and res['pass_pad_moves'] and res['pass_back_quit']
if a.test == 'b' and not a.steps:
    d = {}
    for x, y in [('title', 'menu'), ('menu', 'menu_dn'), ('menu_dn', 'menu_up')]:
        if shots.get(x) and shots.get(y): d['%s>%s' % (x, y)] = diff(shots[x], shots[y])
    res['diffpx'] = d
    res['pass_menu_opened'] = d.get('title>menu', 0) > 20000          # click opened the menu over the demo
    res['pass_pad_moved_cursor'] = d.get('menu>menu_dn', 0) > 1000    # skull row changed (see the PNGs)
    res['pass_back_quit'] = any(exp.values()) and any('BACK long press' in l for l in res['doom_exit'])
    res['ok'] = all(res[k] for k in ('pass_menu_opened', 'pass_pad_moved_cursor', 'pass_back_quit'))
if a.test == 'a' and not a.steps:
    sv = [res.get('shot_' + k) for k in ('t20', 't40', 't60', 't80') if res.get('shot_' + k)]
    res['ok'] = bool(sv) and any(s['red'] > 500 and s['colours'] > 20 for s in sv)
shutil.rmtree(work, ignore_errors=True)
print(json.dumps(res, indent=1)); sys.exit(0 if res['ok'] and all(exp.values()) else 1)
