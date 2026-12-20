#!/opt/homebrew/bin/python3.14
"""ARCHIVED (reorganisation phase 4): the native-app handoff prototype (emu/app) is superseded by native Android Auto; this driver loaded the
removed emulator/runner/cic-play.py and no longer runs.  Kept for the record (git history has the runner it needs).

Native-app handoff prototype in the CIC emulator (emu/app-notes/native-app-architecture.md).

Image var/images/cic-app.ifs (emu/app/build.sh + mkimg.sh): the cic-play CIC + Plugins/APPSHIM (handoff shim inside HmiMain) +
/usr/bin/appd (supervisor) + /usr/bin/napp (native test app, own process, own layermanager displayable).

  app-play.py                         play: the QEMU window; CD/Multimedia (Enter), pad Left, rotate to "Native App", Enter, Enter on Open
  app-play.py --test handoff          automated acceptance (headless)
  app-play.py --steps 'enter w20 ..'  free-form exploration (headless): key names (enter BACK MENU up down left right ...), rot+N / rot-N,
                                      wN (wait N s), s:NAME (screenshot + info), sh:CMD (guest shell, '_' = space), 

Reuses emulator/runner/cic-play.py (classes and helpers; that file is not modified) and keybridge.py: every key goes the one cic-play channel
(-> fake-ch4 -> raw ch4 AND fake-mtp MOST inject for HmiMain), as one physical iDrive event on the car.
"""
import os, sys, time, json, argparse, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE)); import paths
_src = open(os.path.join(HERE, 'cic-play.py')).read()
assert _src.rstrip().endswith('\nmain()')
_g = {'__name__': 'cicplay', '__file__': os.path.join(HERE, 'cic-play.py')}
exec(compile(_src.rstrip()[:-len('main()')], os.path.join(HERE, 'cic-play.py'), 'exec'), _g)
Cic, Keys, SerialSink = _g['Cic'], _g['Keys'], _g['SerialSink']
read_ppm, pdiff, rdiff, nonblack, sel_row, settle, qemu_slot = (_g[n] for n in ('read_ppm', 'pdiff', 'rdiff', 'nonblack', 'sel_row', 'settle', 'qemu_slot'))

BARS = [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (32, 32, 32)]
def bars_frac(p, box_skip=None):
    """fraction of sampled pixels that equal napp's colour bars (the box area may be skipped)"""
    w, h, A = read_ppm(p); n = ok = 0
    for y in range(8, h, 16):
        for x in range(8, w, 16):
            if box_skip and box_skip[0] <= x < box_skip[0] + 80 and box_skip[1] <= y < box_skip[1] + 80: continue
            i = (y * w + x) * 3; n += 1
            if tuple(A[i:i + 3]) == BARS[x * 8 // w]: ok += 1
    return ok / n
def find_box(p):
    """top-left of napp's 80x80 box (white or orange), by scanning the 40 px grid"""
    w, h, A = read_ppm(p)
    for y in range(0, h - 79, 40):
        for x in range(0, w - 79, 40):
            c = tuple(A[((y + 40) * w + x + 40) * 3:((y + 40) * w + x + 40) * 3 + 3])
            if c in ((255, 255, 255), (255, 128, 0)) and all(tuple(A[((y + dy) * w + x + dx) * 3:((y + dy) * w + x + dx) * 3 + 3]) == c for dx, dy in ((2, 2), (77, 2), (2, 77), (77, 77))):
                if c == (255, 255, 255) and BARS[(x + 40) * 8 // w] == c and BARS[(x + 2) * 8 // w] == c and BARS[(x + 77) * 8 // w] == c: continue
                return x, y, 'orange' if c == (255, 128, 0) else 'white'
    return None

class Run:
    def __init__(s, a):
        s.a = a; s.emu = Cic(a, window=a.window, console_port=a.console_port if a.window else 0); s.keys = None; s.prev = None
    def boot(s):
        e = s.emu; ok = e.boot_cic(); menu = e.wait_menu(s.a.menu_wait)
        s.keys = Keys(SerialSink(e.write), e.speed); e.nm_bootstrap(); return ok and menu
    def con(s, mark=0): return bytes(s.emu.out[mark:]).decode('latin1')
    def lines(s, pfx, mark=0):
        """console lines from pfx on (app output can follow a shell prompt on the same line)"""
        return [l[l.index(pfx):].strip() for l in s.con(mark).replace('\r', '\n').splitlines() if pfx in l and 'echo' not in l and 'kill' not in l]
    def step(s, c):
        e, keys = s.emu, s.keys
        if c.startswith('rot'):
            n = int(c[3:])
            for _ in range(abs(n)): keys.sink('rot', 1 if n > 0 else 0); time.sleep(0.4)
            time.sleep(2)
        elif c.startswith('w') and c[1:].replace('.', '').isdigit(): time.sleep(float(c[1:]))
        elif c.startswith('s:'):
            p = e.shotp(c[2:]); info = 'shot %s nonblack=%d row=%s bars=%.2f box=%s' % (c[2:], nonblack(p), sel_row(p), bars_frac(p), find_box(p))
            if s.prev: info += ' diff_prev=%d' % pdiff(s.prev, p)
            s.prev = p; print(info, flush=True); return p
        elif c.startswith('sh:'): print(e.gsh(c[3:].replace('_', ' '), 90), flush=True)
        else: keys.tap(c); time.sleep(2)
    def steps(s, seq):
        for c in seq.replace(',', ' ').split(): s.step(c)

# main menu (CD/Multimedia selected) -> last source -> pad left = source list -> rotate to "Native App" -> its page (Open button)
ENTRY = 'enter w20 left w8 rot+2 w2 s:list enter w12 s:page'

def run_steps(a):
    if not qemu_slot(): print('QEMU-BUSY'); return 3
    r = Run(a)
    try:
        print('boot ok=%s' % r.boot(), flush=True); r.step('s:menu'); r.steps(a.steps)
        for pfx in ('NAPP', 'APPD'): print('\n'.join(r.lines(pfx)))
        print(r.emu.gsh('cat /dev/shmem/appshim.log', 120)); print(r.emu.gsh('pidin -p HmiMain; pidin -p napp; pidin -p appd', 120))
        if a.otf: open(os.path.join(a.out, 'app-%s-otf.txt' % a.tag), 'w').write(r.emu.gsh('cat /dev/shmem/otf.log', 600))
    finally: r.emu.stop()
    return 0

NCHK = 16
def run_handoff(a):
    """acceptance: open the app from the HMI, input goes to the app ONLY, BACK / MENU return to the HMI, the menu then takes the input
    and the app gets none, kill -9 of the app restores the HMI, the app can be opened again, HmiMain alive throughout"""
    if not qemu_slot(): print('QEMU-BUSY'); return 3
    r = Run(a); e = r.emu; res = {'ok': False, 'test': 'handoff', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def nev(): return len(r.lines('NAPP-EV'))
    def shimlog(): return e.gsh('cat /dev/shmem/appshim.log', 120)
    try:
        res['boot'] = r.boot(); pm = r.step('s:menu'); row0 = sel_row(pm)
        C('HMI menu drawn, HmiMain loaded the shim', nonblack(pm) > 50000 and row0 is not None, 'row %s' % row0)
        r.steps(a.entry); pg = r.prev
        # ---- open: HMI -> app ----
        r.steps('enter w10'); pa = r.step('s:app'); box0 = find_box(pa); b = bars_frac(pa, box0)
        C('Open: the native app has the screen (its test picture, own displayable)', b > 0.98 and box0 is not None and r.lines('NAPP-SHOW'),
          'bars %.3f, box %s, %s' % (b, box0, ' | '.join(r.lines('NAPP-')[:3])))
        # ---- input goes to the app ----
        n0 = nev(); r.steps('rot+2 w2'); p1 = r.step('s:app-rot'); box1 = find_box(p1)
        C('rotate +2: the app gets 2 detents (box +80 px)', box0 and box1 and box1[0] - box0[0] == 80 and box1[1] == box0[1], '%s -> %s, NAPP-EV +%d' % (box0, box1, nev() - n0))
        r.steps('down w2 left w2 enter w2'); p2 = r.step('s:app-pad'); box2 = find_box(p2)
        C('pad down, pad left, push: box +40 y, -40 x, colour toggled', box1 and box2 and box2[0] - box1[0] == -40 and box2[1] - box1[1] == 40 and box2[2] == 'orange', '%s -> %s' % (box1, box2))
        C('picture intact after 5 inputs', bars_frac(p2, box2) > 0.98, 'bars %.3f' % bars_frac(p2, box2))
        # ---- BACK: app -> HMI, and the HMI is exactly where it was ----
        nb = nev(); r.steps('BACK'); pb = settle(e, 'back', p2, quiet=4, cap=60); db = pdiff(pg, pb)
        C('BACK: HMI page back, pixel-identical to before Open (no key leaked into the HMI while the app had it)', db == 0 and r.lines('NAPP-HIDE'), 'diff %d px, app events during BACK %d' % (db, nev() - nb))
        # ---- reopen (same process), MENU hard key ----
        r.steps('enter w8'); p3 = r.step('s:app2'); box3 = find_box(p3)
        C('Open again: same app process, state kept', box3 == box2 and len(r.lines('NAPP-UP')) == 1 and bars_frac(p3, box3) > 0.98, 'box %s, NAPP-UP x%d' % (box3, len(r.lines('NAPP-UP'))))
        r.steps('MENU'); p4 = settle(e, 'menu2', p3, quiet=4, cap=60); d4 = rdiff(pm, p4, (0, 60, 840, 480), 0)
        C('MENU: the CIC main menu takes the screen', d4 < 200 and sel_row(p4) == row0 and len(r.lines('NAPP-HIDE')) == 2, 'diff vs boot menu %d px, row %s, NAPP-HIDE x%d' % (d4, sel_row(p4), len(r.lines('NAPP-HIDE'))))
        # ---- the other direction: the HMI has the input, the app gets nothing ----
        n1 = nev(); r.steps('rot+1'); p5 = settle(e, 'menu-rot', p4); r5 = sel_row(p5)
        C('at the menu: rotate moves the menu one row and the app receives nothing', r5 == row0 + 1 and nev() == n1 and bars_frac(p5) < 0.2, 'row %s -> %s, app events +%d' % (row0, r5, nev() - n1))
        r.steps('rot-1 w3')
        # ---- back in from the main menu (wherever CD/Multimedia lands now) ----
        r.steps('enter w20'); q = r.step('s:re1'); how = 'CD/Multimedia opened the app page directly'
        if bars_frac(q) < 0.9:
            if pdiff(pg, q) == 0: how = 'CD/Multimedia opened the Native App page; Open'
            else: r.steps(a.reentry); how = 'source list again; Open'
            r.steps('enter w8')
        p6 = r.step('s:app3'); box6 = find_box(p6)
        C('app opened again after MENU', bars_frac(p6, box6) > 0.98 and box6 == box2, 'box %s (%s)' % (box6, how))
        # ---- crash: kill -9 the app while it owns screen and input ----
        pid = r.lines('NAPP-UP')[-1].split('pid=')[1].split()[0]
        e.gsh('kill -9 %s' % pid, 60); time.sleep(6); p7 = r.step('s:killed')
        C('kill -9 while shown: the supervisor puts the HMI back on the screen', r.lines('APPD app DIED') and bars_frac(p7) < 0.2 and nonblack(p7) > 5000, 'bars %.2f nonblack %d | %s' % (bars_frac(p7), nonblack(p7), ' | '.join(r.lines('APPD app DIED')[-1:])))
        r.steps('rot+1 w4'); p8 = settle(e, 'afterkill', p7, quiet=4, cap=60); d8 = pdiff(pg, p8)
        C('first key after the crash: the shim leaves its page, HMI page as before Open', d8 == 0, 'diff vs the page before Open %d px' % d8)
        r.steps('enter w10'); p9 = r.step('s:app4'); box9 = find_box(p9)
        C('Open after the crash: a new app process, screen and input again', len(r.lines('NAPP-UP')) == 2 and bars_frac(p9, box9) > 0.98, 'NAPP-UP x%d box %s' % (len(r.lines('NAPP-UP')), box9))
        # ---- hang: stop the app (SIGSTOP = 23 on QNX) while it owns the screen ----
        pid = r.lines('NAPP-UP')[-1].split('pid=')[1].split()[0]
        e.gsh('kill -23 %s' % pid, 60); time.sleep(10); p10 = r.step('s:hung')
        C('app hung while shown: the supervisor kills it (heartbeat) and restores the HMI', r.lines('APPD app HUNG') and len(r.lines('APPD app DIED')) == 2 and bars_frac(p10) < 0.2 and nonblack(p10) > 5000,
          'bars %.2f | %s' % (bars_frac(p10), ' | '.join(r.lines('APPD app')[-2:])))
        r.steps('BACK w4'); p11 = settle(e, 'afterhang', p10, quiet=4, cap=60)
        C('key after the hang: HMI page back', pdiff(pg, p11) == 0, 'diff %d px' % pdiff(pg, p11))
        t = e.gsh('pidin -p HmiMain; pidin -p napp', 120); sl = shimlog()
        C('HmiMain alive at the end', 'HmiMain' in t, '')
        open(os.path.join(a.out, 'app-%s-shim.txt' % a.tag), 'w').write(sl)
        open(os.path.join(a.out, 'app-%s-console.txt' % a.tag), 'w').write('\n'.join(r.lines('NAPP') + r.lines('APPD')))
        open(os.path.join(a.out, 'app-%s-console-full.txt' % a.tag), 'w').write(r.con())
        if a.otf: open(os.path.join(a.out, 'app-%s-otf.txt' % a.tag), 'w').write(e.gsh('cat /dev/shmem/otf.log', 600))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk) and len(chk) == NCHK; e.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), NCHK)); return 0 if res['ok'] else 1

def run_manual(a):
    a.aa = False; return _g['_run_manual'](a, None)

def main():
    import signal; signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ifs', default=paths.image('cic-app.ifs')); ap.add_argument('--qemu', default=paths.QEMU_BIN)
    ap.add_argument('--test', choices=['handoff'], default=''); ap.add_argument('--steps', default='')
    ap.add_argument('--entry', default=ENTRY); ap.add_argument('--reentry', default=ENTRY)
    ap.add_argument('--tag', default='N1'); ap.add_argument('--out', default=paths.run_dir('app-play')); ap.add_argument('--otf', action='store_true')
    ap.add_argument('--headless', action='store_true'); ap.add_argument('--window', action='store_true')
    ap.add_argument('--console-port', type=int, default=4446); ap.add_argument('--menu-wait', type=int, default=240)
    a = ap.parse_args(); a.ifs = os.path.abspath(a.ifs); a.qemu = os.path.abspath(a.qemu); a.state = None; a.reg_extra = []; a.aa = False
    if a.test: sys.exit(run_handoff(a))
    if a.steps: sys.exit(run_steps(a))
    sys.exit(run_manual(a))
main()
