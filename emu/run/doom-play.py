#!/opt/homebrew/bin/python3.14
"""Play Doom interactively in the QEMU CIC emulator with the Mac keyboard (emu/doom-notes/doom-emu.md, "Interactive play").

  doom-play.py                 # boot, open the QEMU window, play (--headless: Tk key window instead)
  doom-play.py --test play     # automated acceptance: scripted key events through the serial path, screendump diffs, BACK-hold quits
  doom-play.py --test latency  # input-to-screen latency + wall-clock game speed measurement
  doom-play.py --test burst    # B41 loss check: N events back to back, compare with the guest counter

Needs a Python with tkinter (python3.14 from Homebrew; the default python3.15 has none).  Stdlib only.

Path of a key press: Tk KeyPress/KeyRelease -> 2-byte frame on a unix socket -> QEMU SCIF0 -> guest /dev/ser2
(devc-sersci) -> fake-ch4 -S -> CH4 messages -> Doom's dg_ch4.c.  The guest console (SCIF1, -serial stdio) is only
used at boot to start the script.  Frame: b0 = 0x80 | down<<6 | ev, b1 = ~b0 & 0x7F.

KEYS (type into the QEMU window; --headless: into the small Tk "Doom keys" window)
  arrows            pad up/right/down/left (press and release edges; two arrows = diagonal)
  Space, Ctrl       FIRE (knob push; held = auto-refire; the 600 ms long-press ESC rule is dodged by re-pressing at 450 ms)
  Enter             knob click (menu confirm / "use")        Esc  knob long press 700 ms (Doom menu)
  Q / E  or  , / .  knob rotation -1/+1 (repeats ~11/s while held; turns the view in game)
  1 MENU  2 BACK  3 OPTION  4 RADIO  5 CD  6 NAV  7 TEL   hard keys (hold 2 = BACK for 1 s quits Doom)
  F12 quit the emulator
"""
import argparse, json, os, shutil, socket, subprocess, struct, sys, tempfile, threading, time, zlib
try:
    import tkinter
except ImportError:
    for alt in ('/opt/homebrew/bin/python3.14', '/usr/bin/python3'):
        if os.path.exists(alt) and os.path.realpath(alt) != os.path.realpath(sys.executable):
            os.execv(alt, [alt] + sys.argv)
    sys.exit('doom-play.py needs a python with tkinter (brew python3.14)')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '../../emulator')); import paths
from ifsentry import ifs_entry
from keybridge import Keys, KeyWindow, QemuKeySource, SerialSink, KEYMAP, EV, frame

# ---- PNG helpers (same as doom-run.py) ---------------------------------------------------------------------------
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

def diff(p1, p2):
    w, h, bpp, r1 = png_rgb(p1); _, _, _, r2 = png_rgb(p2); n = 0
    for y in range(h):
        a1, a2 = r1[y], r2[y]
        if a1 != a2:
            for x in range(0, w * bpp, bpp):
                if a1[x:x + 3] != a2[x:x + 3]: n += 1
    return n

# ---- emulator wrapper ----------------------------------------------------------------------------------------------
class Emu:
    def __init__(s, a, window):
        s.a = a; s.work = tempfile.mkdtemp(prefix='doomplay')
        s.qmp_path = os.path.join(s.work, 'qmp.sock'); s.qkeys_path = os.path.join(s.work, 'qkeys.sock'); s.window = window; s.key_path = os.path.join(s.work, 'key.sock')
        entry = ifs_entry(a.ifs)
        disp = ['-display', 'cocoa', '-chardev', 'socket,id=keys,path=%s,server=on,wait=off' % s.qkeys_path, '-device', 'cic-keys,chardev=keys'] if window else ['-display', 'none']
        cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % s.qmp_path,
               '-serial', 'unix:%s,server,nowait' % s.key_path, '-serial', 'stdio',
               '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs, '-device', 'loader,addr=%s,cpu-num=0' % entry,
               '-d', 'guest_errors,unimp', '-D', os.path.join(a.out, 'doom-%s-qemu.log' % a.tag)] + disp + list(getattr(a, 'qextra', []))
        s.q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        s.out = bytearray(); s.echo = False; s.on_out = None; s.fl = []; s.tl = []; s.t_start = time.time()
        threading.Thread(target=s._rd, daemon=True).start()
        s.ks = None; s.klock = threading.Lock(); s.nsent = 0
    def _rd(s):
        buf = b''
        while True:
            b = s.q.stdout.read1(65536)
            if not b: break
            s.out.extend(b); now = time.time(); buf += b
            if s.on_out: s.on_out(b)
            while b'\n' in buf:
                ln, buf = buf.split(b'\n', 1); t = ln.decode('latin1').strip()
                s.tl.append('%.1f %s' % (now - s.t_start, t[:100]))
                if t.startswith('DOOM f='):
                    try: s.fl.append((now, int(t.split('t=')[1].split('ms')[0])))
                    except Exception: pass
                if s.echo and t.startswith(('DOOM', 'CH4SER')): print('[guest]', t, flush=True)
    def speed(s):
        """guest-s per host-s from the last >=6 s of 'DOOM f=' lines (default 0.4 until measured)"""
        if len(s.fl) < 3: return 0.4
        h1, g1 = s.fl[-1]
        for h0, g0 in reversed(s.fl[:-1]):
            if h1 - h0 >= 6: return max((g1 - g0) / 1000.0 / (h1 - h0), 0.05)
        return 0.4
    def front(s):
        """best effort: bring the QEMU cocoa window to the front"""
        time.sleep(1.5)
        subprocess.run(['osascript', '-e', 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % s.q.pid],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    def wait_doom(s, t=120):
        end = time.time() + t
        while not s.fl and time.time() < end: time.sleep(0.2)
        return bool(s.fl)
    def has(s, t, start=0): return t.encode() in bytes(s.out[start:])
    def wait_for(s, t, secs, start=0):
        end = time.time() + secs
        while time.time() < end:
            if s.has(t, start): return True
            if s.q.poll() is not None: return s.has(t, start)
            time.sleep(0.1)
        return False
    def typ(s, c):
        for ch in c.encode() + b'\r':
            try: s.q.stdin.write(bytes([ch])); s.q.stdin.flush()
            except Exception: return
            time.sleep(0.03)
    def connect_keys(s):
        k = socket.socket(socket.AF_UNIX); k.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        for _ in range(100):
            try: k.connect(s.key_path); break
            except OSError: time.sleep(0.1)
        s.ks = k
    def write(s, b):
        with s.klock: s.ks.sendall(b)
    def send(s, ev, down):
        s.write(frame(ev, down)); s.nsent += 1
    def qmp(s, cmds, timeout=30):
        c = socket.socket(socket.AF_UNIX); c.settimeout(timeout)
        for _ in range(100):
            try: c.connect(s.qmp_path); break
            except OSError: time.sleep(0.1)
        f = c.makefile('rw'); f.readline()
        def call(x):
            f.write(json.dumps(x) + '\n'); f.flush()
            while True:
                r = json.loads(f.readline())
                if 'return' in r or 'error' in r: return r
        call({'execute': 'qmp_capabilities'}); r = [call(x) for x in cmds]; c.close(); return r
    def shot(s, name):
        png = os.path.join(s.a.out, 'doom-%s-%s.png' % (s.a.tag, name))
        try: return png if 'error' not in s.qmp([{'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}])[0] else None
        except Exception: return None
    def boot(s, doomargs, doomms):
        t0 = time.time()
        ok = s.wait_for('starting ksh', 90); time.sleep(3)
        s.typ('export LMARGS="" DOOMMS="%s" DOOMSCALE="aspect" DOOMARGS="%s" DOOMENV="" CH4REPLAY="" CH4OPTS="%s"' % (doomms, doomargs, s.a.ch4opts)); time.sleep(1)
        mark = len(s.out); s.typ('ksh /etc/doom.sh')
        ok = ok and s.wait_for('DOOM-LAUNCHED', 300, mark)
        s.launch_t = time.time(); s.boot_s = round(s.launch_t - t0)
        s.wait_for('fake-ch4: key serial', 15, mark)
        s.connect_keys(); return ok
    def stop(s):
        try: s.q.terminate(); s.q.wait(5)
        except Exception:
            try: s.q.kill()
            except Exception: pass
        try: open(os.path.join(s.a.out, 'doom-%s-timeline.txt' % s.a.tag), 'w').write('\n'.join(s.tl[-300:]))
        except Exception: pass
        try: open(os.path.join(s.a.out, 'doom-%s-console.log' % s.a.tag), 'wb').write(bytes(s.out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
        except Exception: pass
        shutil.rmtree(s.work, ignore_errors=True)

# ---- modes -----------------------------------------------------------------------------------------------------
def run_manual(a):
    emu = Emu(a, window=not a.headless); emu.echo = True
    print('booting (about 10-15 s to Doom) ... play in the QEMU window (click it once if it is not focused).', flush=True)
    ok = emu.boot(a.doomargs, a.doomms)
    if not ok: print('boot/launch failed; see', os.path.join(a.out, 'doom-%s-console.log' % a.tag)); emu.stop(); return 1
    keys = Keys(SerialSink(emu.write), emu.speed)
    if emu.window:      # ONE window: key events typed into the QEMU window itself (cic-keys device)
        emu.front()
        done = threading.Event(); QemuKeySource(emu.qkeys_path, keys, on_quit=done.set)
        while not done.is_set() and emu.q.poll() is None and not emu.has('DOOM exit: BACK'): time.sleep(0.3)
        for n in list(keys.down): keys.release(n)
    else:               # --headless: no QEMU window, so a small Tk key window is the only capture
        win = KeyWindow(keys, poll=lambda: emu.q.poll() is not None or emu.has('DOOM exit: BACK')); win.run()
    emu.stop(); return 0

def run_test(a):
    emu = Emu(a, window=(a.window or a.test == 'winkeys')); res = {'ok': True, 'test': a.test}; t0 = time.time()
    dargs = a.doomargs
    if a.test in ('latency', 'burst') and not dargs: dargs = '-warp 1 -skill 2 -nomonsters'
    res['launched'] = emu.boot(dargs, '240000'); res['boot_to_launch_s'] = emu.boot_s
    keys = Keys(SerialSink(emu.write), emu.speed); R = {}
    def W(g): time.sleep(keys.hs(g))
    def S(n):
        p = emu.shot(n); R[n] = p; return p
    if a.test == 'play':
        emu.wait_doom(); W(3); S('title')
        keys.tap('enter'); W(3); S('menu')                       # knob click opens the Doom menu over the demo
        keys.tap('down'); W(2); S('menu_dn')                      # cursor moves
        keys.tap('up'); W(2); S('menu_up')
        keys.tap('enter'); W(a.loadwait); S('g0')                 # Enter on the skill menu (Enter on the title opened it) -> level start
        W(2); S('g1')                                             # idle baseline
        for _ in range(8): keys.tap('rotr', keys.hs(0.1)); time.sleep(0.05)       # knob rotation turns the view
        W(1); S('g2')
        keys.hold('up', keys.hs(1.0)); W(0.5); S('g3')                     # pad up walks forward
        keys.hold('left', keys.hs(0.5)); W(0.5); S('g4')                   # pad left turns
        keys.hold('fire', keys.hs(0.4)); W(0.5); S('g5')                   # fire
        mark = len(emu.out); t_back = time.time(); keys.hold('quit', 0.1)
        res['back_quit'] = emu.wait_for('DOOM exit: BACK', 30, mark)
        res['back_quit_s'] = round(time.time() - t_back, 1)
        d = {}
        for x, y in [('title', 'menu'), ('menu', 'menu_dn'), ('menu_dn', 'menu_up'), ('menu_up', 'g0'), ('g1', 'g2'), ('g2', 'g3'), ('g3', 'g4'), ('g4', 'g5')]:
            if R.get(x) and R.get(y): d['%s>%s' % (x, y)] = diff(R[x], R[y])
        d['g0>g1(idle)'] = diff(R['g0'], R['g1']) if R.get('g0') and R.get('g1') else 0
        res['diffpx'] = d
        res['pass_menu_opened'] = d.get('title>menu', 0) > 20000
        res['pass_cursor_moved'] = d.get('menu>menu_dn', 0) > 1000
        res['pass_game_started'] = d.get('menu_up>g0', 0) > 100000
        res['pass_turn'] = d.get('g1>g2', 0) > 20000
        res['pass_move'] = d.get('g2>g3', 0) > 20000
        res['ok'] = all(res[k] for k in ('launched', 'pass_menu_opened', 'pass_cursor_moved', 'pass_turn', 'pass_move', 'back_quit'))
    elif a.test == 'winkeys':     # keys injected with QMP send-key into the QEMU window's input path (cic-keys device -> QemuKeySource -> Keys -> serial)
        def sk(q, ms=150): emu.qmp([{'execute': 'send-key', 'arguments': {'keys': [{'type': 'qcode', 'data': q}], 'hold-time': ms}}])
        src = QemuKeySource(emu.qkeys_path, keys); emu.wait_doom(); W(3); S('title')
        sk('ret'); W(3); S('menu'); sk('down'); W(2); S('menu_dn'); sk('up'); W(2); S('menu_up'); sk('ret'); W(a.loadwait); S('g0'); W(2); S('g1')
        for _ in range(6): sk('e', 100); time.sleep(0.2)
        W(1); S('g2'); sk('up', int(keys.hs(1.0) * 1000)); W(0.5); S('g3')
        mark = len(emu.out); sk('backspace', 200); res['back_quit'] = emu.wait_for('DOOM exit: BACK', 40, mark)
        d = {}
        for x, y in [('title', 'menu'), ('menu', 'menu_dn'), ('menu_up', 'g0'), ('g1', 'g2'), ('g2', 'g3')]:
            if R.get(x) and R.get(y): d['%s>%s' % (x, y)] = diff(R[x], R[y])
        res['diffpx'] = d
        res['ok'] = res['back_quit'] and d.get('title>menu', 0) > 20000 and d.get('menu>menu_dn', 0) > 1000 and d.get('g1>g2', 0) > 20000 and d.get('g2>g3', 0) > 20000
    elif a.test == 'steps':
        for st in [x.strip() for x in a.steps.split(';') if x.strip()]:
            v = st.split()
            if v[0] == 'wait': time.sleep(float(v[1]))
            elif v[0] == 'shot': S(v[1])
            elif v[0] == 'tap': keys.tap(v[1], float(v[2]) if len(v) > 2 else 0.15)
            elif v[0] == 'hold': keys.hold(v[1], float(v[2]))
            elif v[0] == 'stat': emu.send(EV['stat'], 1)
        time.sleep(1); mark = len(emu.out); keys.hold('quit', 0.1); res['back_quit'] = emu.wait_for('DOOM exit: BACK', 30, mark)
    elif a.test == 'latency':
        emu.wait_doom(); time.sleep(4); base = os.path.join(a.out, 'doom-%s-lat.png' % a.tag)
        def grab():
            t = time.time(); r = emu.qmp([{'execute': 'screendump', 'arguments': {'filename': base, 'format': 'png'}}]); return time.time() - t
        sd = [grab() for _ in range(5)]; res['screendump_cost_s'] = round(sorted(sd)[2], 3)
        lat = []
        for i in range(8):
            grab(); ref = open(base, 'rb').read(); grab()
            if open(base, 'rb').read() != ref: time.sleep(1); continue     # screen not static; skip
            t = time.time(); emu.send(EV['right'], 1); end = t + 5; got = None
            while time.time() < end:
                r = emu.qmp([{'execute': 'screendump', 'arguments': {'filename': base, 'format': 'png'}}], 10)
                tt = time.time()
                if open(base, 'rb').read() != ref: got = tt - t; break
            emu.send(EV['right'], 0); time.sleep(1.5)
            if got: lat.append(round(got, 3))
        res['latency_s'] = lat; res['screendump_included'] = True
        if lat: res['latency_median_s'] = sorted(lat)[len(lat) // 2]
        # speed: guest time (Doom's own frame count at its 35 Hz cap) vs host wall time, ended with a BACK quit
        mark = len(emu.out); tq = time.time(); keys.hold('quit', 0.1)
        res['back_quit'] = emu.wait_for('DOOM exit: BACK', 30, mark); tend = time.time()
        txt = bytes(emu.out[mark:]).decode('latin1')
        import re
        m = re.search(r'DOOM exit: BACK long press \(frames=(\d+)', txt); st = re.search(r'DOOM stats frames=(\d+).*?fps=([\d.]+)', txt)
        if m:
            fr = int(m.group(1)); wall = tend - emu.launch_t - 1.0
            res['speed'] = dict(frames=fr, guest_s_at_35hz=round(fr / 35.0, 1), host_wall_s_since_launch=round(wall, 1), ratio=round(fr / 35.0 / wall, 2), doom_fps_stat=st.group(2) if st else None)
        res['ok'] = bool(lat) and res['back_quit']
    elif a.test == 'burst':
        emu.wait_doom(); time.sleep(4); N = a.burst
        mark = len(emu.out); emu.send(EV['stat'], 1); emu.wait_for('CH4SER rx=', 10, mark)
        import re
        def rx():
            t = bytes(emu.out).decode('latin1'); m = re.findall(r'CH4SER rx=(\d+) bad=(\d+)', t); return tuple(map(int, m[-1])) if m else (0, 0)
        r0 = rx(); sent0 = emu.nsent
        for i in range(N): emu.send(EV['ping'], 1) if a.burst_gap < 0 else (emu.send(EV['ping'], 1), time.sleep(a.burst_gap))
        time.sleep(1); m2 = len(emu.out); emu.send(EV['stat'], 1); emu.wait_for('CH4SER rx=', 10, m2); time.sleep(0.5); r1 = rx()
        got = r1[0] - r0[0] - 1                                              # minus the stat frame itself
        res['burst'] = dict(sent=N, received=got, lost=N - got, bad_frames=r1[1] - r0[1], gap_s=a.burst_gap)
        res['ok'] = got >= 0
        keys.hold('quit', 0.1); emu.wait_for('DOOM exit: BACK', 20, mark)
    if len(emu.fl) >= 3:
        (h0, g0), (h1, g1) = emu.fl[0], emu.fl[-1]
        res['speed_frame_log'] = dict(host_s=round(h1 - h0, 1), guest_s=round((g1 - g0) / 1000, 1), ratio=round((g1 - g0) / 1000 / (h1 - h0), 2), doom_first_frame_host_s_after_launch=round(h0 - emu.launch_t, 1))
    res['guest'] = [l for l in bytes(emu.out).decode('latin1').replace('\r', '\n').split('\n') if l.startswith(('DOOM exit', 'DOOM stats', 'DOOM input', 'CH4SER'))][-6:]
    emu.stop(); print(json.dumps(res, indent=1)); return 0 if res['ok'] else 1

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('KEYS')[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog='KEYS' + __doc__.split('KEYS', 1)[1])
    ap.add_argument('--ifs', default=paths.image('doom.ifs'))
    ap.add_argument('--qemu', default=paths.QEMU_BIN)
    ap.add_argument('--test', choices=['play', 'latency', 'burst', 'steps', 'winkeys'], default='')
    ap.add_argument('--tag', default='P1'); ap.add_argument('--out', default=paths.run_dir('doom-play'))
    ap.add_argument('--doomargs', default='', help='extra Doom args, e.g. "-warp 1 -skill 2 -nomonsters" to skip the menus')
    ap.add_argument('--doomms', default='3600000', help='Doom time cap in ms (manual mode; default 1 h)')
    ap.add_argument('--headless', action='store_true', help='no QEMU window (script debugging only; the default is a visible cocoa window)')
    ap.add_argument('--window', action='store_true', help='--test: also show the QEMU window')
    ap.add_argument('--steps', default='', help='--test steps: wait S | shot N | tap K [S] | hold K S | stat')
    ap.add_argument('--ch4opts', default='', help='extra fake-ch4 args, e.g. -v')
    ap.add_argument('--settle', type=float, default=20, help='test: seconds after launch before the first action')
    ap.add_argument('--loadwait', type=float, default=6)
    ap.add_argument('--burst', type=int, default=200); ap.add_argument('--burst-gap', type=float, default=-1)
    a = ap.parse_args()
    a.ifs = os.path.abspath(a.ifs); a.qemu = os.path.abspath(a.qemu)
    sys.exit(run_test(a) if a.test else run_manual(a))
if __name__ == '__main__': main()
