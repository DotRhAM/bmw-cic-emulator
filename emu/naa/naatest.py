"""emu/naa/naatest.py -- tests of the native Android Auto path, run through emulator/runner/cic-play.py (its classes and key path):

  cic-play.py --naa --test naa      acceptance (emu/naa-notes/native-aa-design.md section 9): open AA from the HMI -> phone picture in the
                                    CIC window; rotate / press / pad / BACK reach the phone; MENU -> HMI menu and keys go to the HMI;
                                    reopen -> AA back; kill the daemon -> HMI usable; HmiMain alive; Connect -> first frame; CPU of naad
  cic-play.py --test naaconf        settings file without the phone (emu/naa/naa.conf): staged by cic-play, read by naad at Open,
                                    turned into libcicaa's flag files + route.conf; screen mode in the overlay placement, logging on/off,
                                    invalid values -> default + a log line, keymap; a changed naa.conf takes effect at the next start
  cic-play.py --test naaui         settings on the HMI's AA page (no phone): declared by naad, changed with the iDrive, stored in naa.conf
  cic-play.py --test naaroute       route module without the phone (emu/naa-notes/route-module.md): firmware check, set / restore
                                    against the emulator's dev-videoctrl (car devctls), HMI takeover, refusal of the car build
  cic-play.py --aa --test aacpu     baseline for the comparison: the repo plugin path (AAPlugin in HmiMain + cicaalive), Connect -> first
                                    frame and guest CPU of HmiMain (idle vs streaming) and cicaalive over the same window

Both use their own relay/video ports and wait while another relay holds a phone session.  The phone is reached only through the
user's `adb forward tcp:5277 tcp:5277` (hprelay.py).  Screenshots with the phone's picture stay local in emu/run/."""
import os, re, time, json, subprocess, shutil

NAA_ENTRY = 'enter w20 left w8 rot+2 w2 s:list enter w12 s:naapage'


def _phone_busy(port):
    t = subprocess.run(['lsof', '-nP', '-iTCP:%d' % port, '-sTCP:ESTABLISHED'], capture_output=True, text=True).stdout
    return any(l.startswith('Python') and '->127.0.0.1:%d' % port in l for l in t.splitlines())


def _wait_phone(a):
    w = 0
    while _phone_busy(a.aa_phone_port):
        if w == 0: print('waiting: another AA relay has a session with the phone', flush=True)
        if w >= 2700: return False
        time.sleep(20); w += 20
    return True


def cpu_s(txt, name):
    """total CPU seconds (utime + stime) of the process from `pidin -p NAME times`; None if not found.
    QNX 6.3 format (proven, run NA1): pid name sid start-date start-time utime stime cutime cstime, e.g. '... 00:01  0.623  0.378  0.000  0.000'"""
    tot = None
    for l in txt.splitlines():
        if name not in l: continue
        f = re.findall(r'(?<![:\d])(\d+\.\d+)', l)
        if len(f) >= 4: tot = (tot or 0) + float(f[-4]) + float(f[-3])
    return tot


ROUTE_RE = re.compile(r'ROUTE (\w[\w-]*) VP1 (src=\S+ cap=\S+ mode=\S+ vp=\S+ dim=\S+ std=\S+ bri=\S+ con=\S+ sat=\S+ dirty=\S+)')


def route_state(emu, tag='status', binary='/usr/bin/naaroute'):
    """`naaroute status` (read-only): the capture state of VP1 as a string, or None"""
    t = emu.gsh('%s status' % binary, 60)
    m = [x.group(2) for x in ROUTE_RE.finditer(t) if x.group(1) == tag]
    return m[-1] if m else None


def route_ours(mode='normal'):
    """what `naaroute set` must have put on VP1 for a screen mode (default naa.conf: full route, WEAVE, B/C/S kept)"""
    return 'src=1 cap=1 mode=WEAVE vp=0,0,720,%d dim=720x576' % {'full': 270, 'native': 480}.get(mode, 360)


# screen mode -> (sx sy sw sh dx dy dw dh), as naad (aap_paths.h AAP_GEOM_* + Native); full with the default full_margins
GEO = {'normal': (0, 0, 720, 360, 256, 0, 960, 480), 'centred': (0, 0, 720, 360, 160, 0, 960, 480), 'left': (0, 0, 720, 360, 0, 0, 960, 480),
       'right': (0, 0, 720, 360, 320, 0, 960, 480), 'stretched': (0, 0, 720, 360, 0, 0, 1280, 480), 'full': (0, 0, 720, 270, 0, 0, 1280, 480),
       'native': (0, 0, 720, 480, 377, 0, 718, 480)}


def _conf():
    import importlib.util, sys
    if 'naaconf' not in sys.modules:
        sp = importlib.util.spec_from_file_location('naaconf', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'naaconf.py'))
        m = importlib.util.module_from_spec(sp); sys.modules['naaconf'] = m; sp.loader.exec_module(m)
    return sys.modules['naaconf']


def screen_of(a):
    """the screen mode naad will use in this run (naa.conf staged by cic-play: default + --naa-conf + --naa-mode + test lines)"""
    return _conf().value(_conf().lines_for(a), 'screen', 'normal')


def _match(g, ppm, path, geo, step=6, tol=40):
    """cic-play's ovl_match, but with the deinterlace mode naad requests (WEAVE, NAA_VCAP_FLAGS 1) in the car reference model"""
    cv, read_ppm = g['carvideo'], g['read_ppm']
    w, h, A = read_ppm(ppm); f = cv.frame(path)
    if not f: return 0.0
    car = cv.Car(f, geo, mode=cv.WEAVE); dx, dy, dw, dh = geo[4:]; n = ok = tot = 0
    for y in range(dy, min(dy + dh, h), step):
        for x in range(dx, min(dx + dw, w), step):
            r, gg, b = car.px(x - dx, y - dy); i = (y * w + x) * 3; tot += 1
            if r + gg + b < 90: continue
            n += 1
            if abs(A[i] - r) <= tol and abs(A[i + 1] - gg) <= tol and abs(A[i + 2] - b) <= tol: ok += 1
    return ok / n if n >= tot // 5 and n else 0.0


def run_naa(a, g):
    Cic, Keys, SerialSink, AaHost = g['Cic'], g['Keys'], g['SerialSink'], g['AaHost']
    settle, rdiff, pdiff, sel_row, nonblack, qemu_slot = (g[n] for n in ('settle', 'rdiff', 'pdiff', 'sel_row', 'nonblack', 'qemu_slot'))
    ovl_match = lambda ppm, path, geo, step=6: _match(g, ppm, path, geo, step)
    AA_BOX, AA_RAIL = g['AA_BOX'], g['AA_RAIL']
    quiet = os.environ.get('NAA_QUIET') == '1'          # NAA_QUIET=1: the CPU/latency numbers are taken with no other QEMU running
    if not qemu_slot(limit=1 if quiet else 4): print('QEMU-BUSY'); return 3   # functional test: up to 4 QEMUs machine-wide
    if not _wait_phone(a): print('PHONE-BUSY'); return 3
    a.naa_extra = ['logging = on']                      # naa.conf: the libcicaa / naad logs are saved with the results
    mode = screen_of(a)
    aah = AaHost(a, record=False); emu = Cic(a, window=a.window, console_port=a.console_port if a.window else 0)
    res = {'ok': False, 'test': 'naa', 'tag': a.tag, 'mode': mode}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def con(mark=0): return bytes(emu.out[mark:]).decode('latin1')
    def lines(pfx, mark=0): return [l[l.index(pfx):].strip() for l in con(mark).replace('\r', '\n').splitlines() if pfx in l and 'echo' not in l and 'kill' not in l]
    def save(name, text): open(os.path.join(a.out, 'naa-%s-%s.txt' % (a.tag, name)), 'w').write(text); return text
    def nav(seq, tag):
        for c in seq.replace(',', ' ').split():
            if c.startswith('rot'):
                n = int(c[3:])
                for _ in range(abs(n)): keys.sink('rot', 1 if n > 0 else 0); time.sleep(0.4)
                time.sleep(2)
            elif c.startswith('w') and c[1:].replace('.', '').isdigit(): time.sleep(float(c[1:]))
            elif c.startswith('s:'): emu.shotp('%s-%s' % (tag, c[2:]))
            else: keys.tap(c); time.sleep(2)
    def wait_pic(name, t0, cap):
        """poll screendumps until the AA picture (decoded phone frame through the car chain) is in the window"""
        while time.time() - t0 < cap and emu.q.poll() is None:
            time.sleep(0.3); p = emu.shotp(name + '_t')
            if p and ovl_match(p, aah.ovl, geo=geo, step=16) > 0.6:
                t = time.time(); shutil.copy(p, p.replace(name + '_t', name)); return t, p.replace(name + '_t', name)
            try: rl = open(aah.relay_log).read()
            except OSError: rl = ''
            if 'phone->guest 0 B' in rl or 'phone connect failed' in rl:
                print('PHONE-NOT-ANSWERING: on the phone: reconnect USB, Android Auto settings -> menu -> Stop/Start head unit server; '
                      'on the Mac: adb forward tcp:5277 tcp:5277', flush=True); res['phone'] = 'not answering'; return None, None
        return None, None
    def keyshot(name, ref, act, wait):
        act(); time.sleep(wait); p = emu.shotp('naa-' + name)
        return p, (rdiff(ref, p, box) if ref and p else -1), (rdiff(ref, p, rail) if ref and p else -1)
    def times(): return emu.gsh('/usr/bin/pidin -p naad times; /usr/bin/pidin -p HmiMain times', 60)
    geo = GEO[mode]; dx, dw = geo[4], geo[6]
    box = (dx, 0, dx + dw, 480)                         # normal: = AA_BOX
    rail = {'full': (0, 120, 128, 480), 'native': (377, 0, 457, 480)}.get(mode, (dx, 120, dx + 72 * dw // 720, 480))   # normal: = AA_RAIL; native: 1:1
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['menu_seen'] = emu.wait_menu(a.menu_wait)
        keys = Keys(SerialSink(emu.write), emu.speed)
        emu.nm_bootstrap(); pm0 = emu.shotp('menu'); row0 = sel_row(pm0)
        C('HMI menu drawn', res['menu_seen'] and nonblack(pm0) > 50000 and row0 is not None, 'row %s' % row0)
        s0 = res['capture_before'] = route_state(emu)
        nav(a.naa_entry, 'nav'); pg = emu.shotp('naa-page')
        # ---- Open -> picture in the window ----
        t_conn = time.time(); mk = len(emu.out); keys.tap('enter')
        t_win, p0 = wait_pic('naa-first', t_conn, a.aa_wait)
        t_ss, t_rx, t_dec = aah.log_t('session start', True), aah.log_t('first frame received'), aah.log_t('first frame decoded')
        lat = res['latency_s'] = {k: (round(v - t_conn, 2) if v else None) for k, v in
                                  (('phone_session_start', t_ss), ('first_frame_received', t_rx), ('first_frame_decoded', t_dec), ('picture_in_window', t_win))}
        print('INFO latency after Open: %s' % lat, flush=True)
        C('Open: daemon up (own process), session, phone picture in the CIC window', t_win is not None and lines('NAAD', mk) and lines('NAASUP', mk),
          'match %.2f | %s' % (ovl_match(p0, aah.ovl, geo=geo) if p0 else 0, ' | '.join(lines('NAAD', mk)[:4])))
        if t_win is None: return 1
        so = res['capture_aa'] = route_state(emu)
        C('Open: route module set the AA route (videoctrl: DSP source, crop, WEAVE, capture on; firmware check passed)',
          so and so.startswith(route_ours(mode)) and any('route set -> 0' in l for l in lines('NAAD', mk)),
          'before %s | AA %s | %s' % (s0, so, ' | '.join(l for l in lines('NAAD', mk) if 'route' in l)[:200]))
        time.sleep(a.aa_settle)
        # ---- CPU over a 30 s streaming window (guest time) ----
        c0 = times(); time.sleep(30); c1 = times(); n0 = aah.nframes()
        dn = (cpu_s(c1, 'naad') or 0) - (cpu_s(c0, 'naad') or 0); dh = (cpu_s(c1, 'HmiMain') or 0) - (cpu_s(c0, 'HmiMain') or 0)
        res['cpu_30s'] = {'naad_s': round(dn, 2), 'HmiMain_s': round(dh, 2)}; save('cpu', c0 + '\n----\n' + c1)
        print('INFO guest CPU in 30 s of streaming: naad %.2f s, HmiMain %.2f s' % (dn, dh), flush=True)
        # ---- iDrive -> phone ----
        pa = emu.shotp('naa-pre'); mk = len(emu.out)
        steps = [('rotl', lambda: keys.sink('rot', 0)), ('rotr', lambda: keys.sink('rot', 1)), ('press', lambda: keys.tap('enter')),
                 ('padright', lambda: keys.tap('right')), ('paddown', lambda: keys.tap('down')), ('back', lambda: keys.tap('BACK'))]
        prev = pa; d = {}
        for name, act in steps:
            p, dd, dr = keyshot(name, prev, act, a.key_wait); d[name] = (dd, dr); prev = p
        res['aa_diffs'] = d; kl = lines('NAAD', mk); kl = [l for l in kl if ' KEY ' in l]; save('keys', '\n'.join(kl))
        C('rotate ccw/cw reaches the phone (rail changes in the window)', d['rotl'][1] > a.min_rail and d['rotr'][1] > a.min_rail and
          any('rotary -1' in l for l in kl) and any('rotary +1' in l for l in kl), 'rail ccw %d px, cw %d px' % (d['rotl'][1], d['rotr'][1]))
        C('press reaches the phone (picture changes)', d['press'][0] > a.min_px and any('android 23 down' in l for l in kl), 'diff %d px' % d['press'][0])
        C('pad and BACK delivered to the phone (libcicaa input: DPAD_RIGHT 22, DPAD_DOWN 20, BACK 4)',
          all(any('android %d down' % k in l for l in kl) and any('android %d up' % k in l for l in kl) for k in (22, 20, 4)),
          'pad right %d px, pad down %d px, BACK %d px (window); %s' % (d['padright'][0], d['paddown'][0], d['back'][0], ' | '.join(kl[-6:])))
        pb = emu.shotp('naa-afterback'); mb = ovl_match(pb, aah.ovl, geo=geo)
        C('short BACK stays in AA (picture still shown)', mb > 0.6, 'match %.2f' % mb)
        # ---- MENU: HMI takes screen and keys ----
        mk = len(emu.out); keys.tap('MENU'); pmn = settle(emu, 'naa-menu', pb, quiet=4, cap=60)
        dmn = rdiff(pm0, pmn, (0, 60, 840, 480), 0)
        C('MENU: CIC main menu, AA hidden', dmn < 200 and sel_row(pmn) == row0 and any('focus lost' in l for l in lines('NAAD', mk)),
          'diff vs menu before AA %d px, row %s' % (dmn, sel_row(pmn)))
        sm = route_state(emu)
        C('MENU: route restored (capture state identical to before Open)', sm == s0 and any('route restore -> 0' in l for l in lines('NAAD', mk)),
          'before %s | after MENU %s' % (s0, sm))
        k0 = len([l for l in lines('NAAD') if ' KEY ' in l]); keys.sink('rot', 1); pr = settle(emu, 'naa-menu-rot', pmn); r1 = sel_row(pr)
        k1 = len([l for l in lines('NAAD') if ' KEY ' in l])
        C('at the menu: rotate moves the menu one row, the phone gets nothing', r1 == (row0 or 0) + 1 and k1 == k0, 'row %s -> %s, AA keys +%d' % (row0, r1, k1 - k0))
        keys.sink('rot', 0); time.sleep(3)
        # ---- reopen ----
        nav('enter w20', 'nav'); q = emu.shotp('naa-re1')
        if pdiff(pg, q) != 0: nav(a.naa_entry, 'nav2')
        t_re = time.time(); keys.tap('enter'); t_rw, _ = wait_pic('naa-reopen', t_re, 60)
        res['reopen_s'] = round(t_rw - t_re, 2) if t_rw else None
        C('reopen: AA picture back (same daemon, same session)', t_rw is not None and len(lines('NAASUP pid=')) == 1, 'picture after %s s' % res['reopen_s'])
        sr = route_state(emu)
        C('reopen: AA route set again', sr and sr.startswith(route_ours(mode)), sr)
        # ---- daemon killed while shown ----
        pid = next((l.split('pid=')[1].split()[0] for l in lines('NAAD +') if 'pid=' in l), None)   # first NAAD line carrying the pid (CONF lines come first)
        mk = len(emu.out); emu.gsh('kill -9 %s' % pid, 60); time.sleep(6); pkd = emu.shotp('naa-killed')
        # independent of the phone picture's content: the supervisor's own report, the capture state from the emulator's
        # dev-videoctrl, and the window's video area against the page before Open (only the shim's status label differs)
        sk = route_state(emu); ov = re.search(r'OVL ctrl=0x([0-9a-f]+) stat=0x([0-9a-f]+)', emu.gsh('/usr/bin/vctl ovl', 30))
        ovoff = bool(ov) and not int(ov.group(1), 16) & 1 and not int(ov.group(2), 16) & 2
        C('kill -9 naad: supervisor restores (capture state as before Open, overlay off and not shown), HmiMain untouched',
          lines('NAASUP daemon DIED', mk) and any('route restore -> 0' in l for l in lines('NAASUP', mk)) and sk == s0 and ovoff,
          'capture %s | %s | %s' % (sk, ov.group(0) if ov else 'no overlay state', ' | '.join(lines('NAASUP', mk)[-2:])))
        keys.sink('rot', 1); time.sleep(4); pk2 = settle(emu, 'naa-afterkill', pkd, quiet=4, cap=60)
        # the rows under "Open" are ours (status label + settings slots + hint, design 3a.1): after the Open they show naad's
        # declared settings (greyed now), before the first Open nothing -> compared outside them
        lab = rdiff(pg, pk2, (190, 128, 720, 480), 0); dk = pdiff(pg, pk2) - lab
        C('first key after the kill: shim leaves the AA page, HMI page as before Open', dk == 0, 'diff %d px outside the status/settings rows (rows %d px)' % (dk, lab))
        keys.tap('MENU'); pm2 = settle(emu, 'naa-killmenu', pk2, quiet=4, cap=60); keys.sink('rot', 1); pm3 = settle(emu, 'naa-killrot', pm2)
        C('HMI usable after the kill: MENU + rotate', sel_row(pm2) == row0 and sel_row(pm3) == (row0 or 0) + 1, 'row %s -> %s' % (sel_row(pm2), sel_row(pm3)))
        t = save('pidin', emu.gsh('/usr/bin/pidin -p HmiMain; /usr/bin/pidin -p naad', 60))
        C('HmiMain alive throughout (same process, no reset)', 'HmiMain' in t and not getattr(emu, 'resets', []), 'resets %d' % len(getattr(emu, 'resets', [])))
        save('console', '\n'.join(lines('NAAD') + lines('NAASUP') + lines('ROUTE') + lines('VCTL')))
        save('shim', emu.gsh('cat /dev/shmem/naashim.log', 120)); save('cicaa', emu.gsh('cat /mnt/hbuser/naa/logs/cicaa.log', 120))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk); res['frames_total'] = aah.nframes(); emu.stop(); aah.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1


def run_naaroute(a, g):
    """--test naaroute: the route module in the emulator without the phone.  Guest commands only (naaroute / vctl); HmiMain is up."""
    Cic, qemu_slot = g['Cic'], g['qemu_slot']
    if not qemu_slot(limit=4): print('QEMU-BUSY'); return 3
    emu = Cic(a, window=a.window, console_port=0); res = {'test': 'naaroute', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def run(cmd): t = emu.gsh(cmd, 60); log.append('$ ' + cmd + '\n' + t); return t
    log = []
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['menu_seen'] = emu.wait_menu(a.menu_wait)
        s0 = route_state(emu); C('status: capture state readable (dev-videoctrl found, firmware check passed)', s0 and 'dirty=0x0' in s0, s0)
        t = run('/usr/bin/naaroute check; echo RC=$?')
        C('check: emulator dev-videoctrl accepted by its signature', 'RC=0' in t and 'firmware ok' in t, t.strip().splitlines()[0] if t.strip() else '')
        t = run('/usr/bin/naaroute-car set; echo RC=$?'); s1 = route_state(emu)
        C('car build refuses the emulator dev-videoctrl (unknown code hash) and changes nothing', 'ROUTE-REFUSED' in t and 'RC=3' in t and s1 == s0,
          ' | '.join(l for l in t.splitlines() if 'ROUTE' in l))
        t = run('/usr/bin/naaroute set; echo RC=$?'); s2 = route_state(emu)
        C('set: AA route on VP1 (Root order: source, input size, viewport, deinterlace, capture, update)', 'RC=0' in t and s2 and s2.startswith(route_ours('normal')),
          s2)
        vl = [l for l in emu_lines(emu, 'VCTL')][-12:]
        t = run('/usr/bin/naaroute restore; echo RC=$?'); s3 = route_state(emu)
        C('restore: capture state identical to before', 'RC=0' in t and s3 == s0, s3)
        t = run('/usr/bin/naaroute restore; echo RC=$?')
        C('restore without a record does nothing', 'nothing recorded' in t and route_state(emu) == s0)
        # the HMI (Root) builds its own connection on the capture while AA holds it: rear-view camera = VP1 input 0, PAL crop
        run('/usr/bin/naaroute set'); run('/usr/bin/vctl 1 src 0 vp 0,0,720,576 cap 1')
        t = run('/usr/bin/naaroute restore; echo RC=$?'); s4 = route_state(emu)
        C('HMI took the capture during AA: restore leaves the HMI connection, puts back only the deinterlace mode',
          'RC=0' in t and s4 and s4.startswith('src=0 cap=1 mode=BOB vp=0,0,720,576'), s4)
        run('/usr/bin/vctl 1 cap 0')                           # the HMI ends its connection
        s5 = route_state(emu); C('afterwards the capture is as before', s5 == s0, s5)
        # another client changes one of our fields while AA holds the capture
        t = run('/usr/bin/naaroute set; /usr/bin/vctl 1 mode 2; /usr/bin/naaroute restore; echo RC=$?'); s6 = route_state(emu)
        C('a field the HMI changed after set is left as is (deinterlace changed by another client)', 'RC=0' in t and 'mode=ODD' in (s6 or ''), s6)
        run('/usr/bin/vctl 1 mode 0')
        t = run('echo route=di > /mnt/hbuser/naa/route.conf; /usr/bin/naaroute set; echo RC=$?'); s7 = route_state(emu)
        run('/usr/bin/naaroute restore; rm /mnt/hbuser/naa/route.conf'); s8 = route_state(emu)
        C('route=di (deinterlace only, for a DSP connection the HMI made itself): only the mode changes, restored after',
          'RC=0' in t and s7 == s0.replace('mode=BOB', 'mode=WEAVE') and s8 == s0, '%s / %s' % (s7, s8))
        tt = run('/usr/bin/pidin -p naaroute; /usr/bin/pidin -p HmiMain')
        C('HmiMain alive, no naaroute left running', 'HmiMain' in tt and 'naaroute ' not in tt.replace('-p naaroute', ''))
        res['vctl_log'] = vl
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
        open(os.path.join(a.out, 'naa-%s-route.txt' % a.tag), 'w').write('\n'.join(log) + '\n----\n' + '\n'.join(emu_lines(emu, 'VCTL')))
        emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1


def run_naaconf(a, g):
    """--test naaconf: the settings file (emu/naa/naa.conf) end to end, without the phone (no relay: libcicaa starts, logs, and ends
    its session at once).  Run 1: naa.conf staged by cic-play (screen native, logging on, audio usb, an invalid deinterlace, an unknown
    key, a keymap with one bad pair), Open from the HMI.  Run 2: naa.conf changed in the guest (invalid screen -> normal, logging off),
    the daemon stopped, Open again: the new values take effect."""
    Cic, Keys, SerialSink, qemu_slot, settle, pdiff = g['Cic'], g['Keys'], g['SerialSink'], g['qemu_slot'], g['settle'], g['pdiff']
    if not qemu_slot(limit=4): print('QEMU-BUSY'); return 3
    a.naa_extra = ['screen = native', 'logging = on', 'audio = usb', 'deinterlace = sideways', 'colour = red', 'keymap = 12:62, 15:9999']
    emu = Cic(a, window=a.window, console_port=0); res = {'test': 'naaconf', 'tag': a.tag}; chk = []; log = []
    D = '/mnt/hbuser/naa'
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def run(cmd, secs=60): t = emu.gsh(cmd, secs); log.append('$ ' + cmd + '\n' + t); return t
    def naad(mark): return [l for l in emu_lines_from(emu, 'NAAD', mark)]
    def nav(seq):
        for c in seq.replace(',', ' ').split():
            if c.startswith('rot'):
                for _ in range(abs(int(c[3:]))): keys.sink('rot', 1 if int(c[3:]) > 0 else 0); time.sleep(0.4)
                time.sleep(2)
            elif c.startswith('w') and c[1:].replace('.', '').isdigit(): time.sleep(float(c[1:]))
            elif c.startswith('s:'): pass
            else: keys.tap(c); time.sleep(2)
    def ovl():
        m = re.search(r'OVL ctrl=0x[0-9a-f]+ stat=0x[0-9a-f]+ dst=(\d+),(\d+) size=(\d+),(\d+)', run('/usr/bin/vctl ovl'))
        return tuple(int(x) for x in m.groups()) if m else None
    def wait_up(mark, secs=90): return emu.wait_for(' UP pid=', secs, mark)
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['menu_seen'] = emu.wait_menu(a.menu_wait)
        keys = Keys(SerialSink(emu.write), emu.speed); emu.nm_bootstrap()
        t = run('/bin/cat %s/naa.conf' % D)
        C('cic-play staged naa.conf = the image default (commented) + the host lines at the end',
          '# naa.conf -- settings of native Android Auto' in t and t.rstrip().splitlines()[-1].strip() == a.naa_extra[-1] and 'screen = native' in t,
          '%d lines, last: %s' % (len(t.splitlines()), t.rstrip().splitlines()[-1] if t.strip() else ''))
        # ---- run 1: Open ----
        nav(a.naa_entry); pg = emu.shotp('naaconf-page'); mk = len(emu.out); keys.tap('enter')
        up = wait_up(mk); time.sleep(12)                  # libcicaa: start, log, no host pipe peer -> session ends
        L = naad(mk); conf = [l for l in L if ' CONF ' in l]; log.append('\n'.join(L))
        summ = next((l for l in conf if 'CONF screen=' in l), '')
        C('Open: naad started and read naa.conf (screen native, logging on, deinterlace default weave)',
          up and 'screen=native' in summ and 'logging=on' in summ and 'deinterlace=weave' in summ and 'keymap=2:4,8:23,9:19,10:20,11:21,12:62' in summ, summ)
        C('invalid value / unknown key / bad keymap pair: one log line each, default used, nothing stops',
          any("deinterlace = 'sideways' is not valid" in l and 'default weave' in l for l in conf) and any("unknown key 'colour'" in l for l in conf)
          and any("keymap pair '15:9999'" in l for l in conf) and any('session start' in l for l in L),
          ' | '.join(l.split(' CONF ', 1)[1] for l in conf if 'line' in l))
        t = run('/bin/ls %s; /bin/cat %s/full_video.txt %s/route.conf %s/gps.txt' % (D, D, D, D))
        C('flag files from naa.conf: full_video.txt "82 0 140 topleft", route.conf viewport 0,0,720,480 weave, logs.on, gps.txt off, no aaaudio.on',
          '82 0 140 topleft' in t and 'viewport=0,0,720,480' in t and 'deinterlace=weave' in t and 'route=full' in t and 'logs.on' in t
          and 'aaaudio.on' not in t and '\noff' in t.replace('\r', ''), ' '.join(t.split()))
        C('audio = usb: accepted, logged as not available in native AA yet, Bluetooth used',
          any('USB audio is not available in native AA yet' in l for l in conf) and 'audio=bt(usb requested)' in summ)
        o = ovl(); res['ovl_native'] = o
        C('screen = native in the overlay placement (vctl ovl: dst 377,0 size 718x480)', o == (377, 0, 718, 480), str(o))
        t = run('/bin/cat %s/logs/cicaa.log; echo ===; /bin/cat %s/logs/naad.log' % (D, D), 120)
        C('logging = on: logs/cicaa.log (libcicaa) and logs/naad.log (naad, incl. the CONF lines) written',
          '=== libcicaa' in t and 'CONF screen=native' in t, '%d bytes' % len(t))
        mk2 = len(emu.out); keys.tap('right'); time.sleep(4); kl = [l for l in naad(mk2) if ' KEY ' in l]
        C('keymap from naa.conf: pad right (CIC 12) -> android 62', any('KEY 12 -> android 62 down' in l for l in kl), ' | '.join(kl))
        t = run('/usr/bin/naaroute set; echo RC=$?'); s1 = route_state(emu); run('/usr/bin/naaroute restore')
        C('the route module takes the crop from the generated route.conf (native: vp 0,0,720,480, WEAVE)', 'RC=0' in t and s1 and s1.startswith(route_ours('native')), s1)
        # ---- run 2: naa.conf edited on the unit, daemon stopped, Open again ----
        keys.tap('MENU'); time.sleep(6)
        pid = next((l.split('pid=')[1].split()[0] for l in L if ' UP pid=' in l), None)
        res['old_pid'] = pid
        run("echo 'screen = huge' > %s/naa.conf; echo 'logging = off' >> %s/naa.conf; kill %s; /bin/sleep 3; /bin/rm -f %s/logs/cicaa.log %s/logs/naad.log"
            % (D, D, pid, D, D))
        mk = len(emu.out)                                 # (the HMI may reopen the AA page itself on the way back: Open from there)
        nav('enter w20'); q = emu.shotp('naaconf-re')
        if pdiff(pg, q) != 0: nav(a.naa_entry)
        if not any(' UP pid=' in l for l in naad(mk)): keys.tap('enter')
        up = wait_up(mk); time.sleep(12)
        L = naad(mk); conf = [l for l in L if ' CONF ' in l]; log.append('\n'.join(L)); summ = next((l for l in conf if 'CONF screen=' in l), '')
        C('changed naa.conf takes effect at the next start: invalid screen -> default normal (logged), logging off',
          up and pid and not any(' UP pid=%s ' % pid in l for l in L) and any("screen = 'huge' is not valid" in l and 'default normal' in l for l in conf) and 'screen=normal' in summ and 'logging=off' in summ, summ)
        o = ovl(); res['ovl_normal'] = o
        t = run('/bin/ls %s %s/logs' % (D, D))
        C('screen = normal in the overlay (dst 256,0 size 960x480); full_video.txt removed; logging off: no logs.on, no new cicaa.log / naad.log',
          o == (256, 0, 960, 480) and 'full_video.txt' not in t and 'logs.on' not in t and 'cicaa.log' not in t and 'naad.log' not in t
          and any('session start' in l for l in L), '%s | %s' % (o, ' '.join(t.split())))
        tt = run('/usr/bin/pidin -p HmiMain')
        C('HmiMain alive throughout (no reset)', 'HmiMain' in tt and not getattr(emu, 'resets', []))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
        open(os.path.join(a.out, 'naa-%s-conf.txt' % a.tag), 'w').write('\n'.join(log))
        emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1


def run_naaui(a, g):
    """--test naaui: the settings on the HMI's Android Auto page (design 3a), without the phone.  Before the first Open: no settings
    (hidden slots + hint).  Open -> naad declares its settings in shared memory -> the page shows them from naa.conf.  Screen and
    Logging changed with iDrive keys on the page -> naad rewrites naa.conf (only those values; comments and the other lines kept),
    applies them (no session runs: at once) and the page shows the new values.  naad killed -> page greyed; Open -> the new naad
    reads the file and the page shows the stored values.  HmiMain alive, no watchdog reset."""
    Cic, Keys, SerialSink, qemu_slot = g['Cic'], g['Keys'], g['SerialSink'], g['qemu_slot']
    if not qemu_slot(limit=4): print('QEMU-BUSY'); return 3
    emu = Cic(a, window=a.window, console_port=0); res = {'test': 'naaui', 'tag': a.tag}; chk = []; log = []
    D = '/mnt/hbuser/naa'
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def run(cmd, secs=120): t = emu.gsh(cmd, secs); log.append('$ ' + cmd + '\n' + t); return t
    def naad(mark): return emu_lines_from(emu, 'NAAD', mark)
    def shim(): return [l.strip() for l in run('/bin/cat /dev/shmem/naashim.log').replace('\r', '\n').splitlines() if l.startswith('NAASHIM')]
    def nav(seq):
        for c in seq.replace(',', ' ').split():
            if c.startswith('rot'):
                for _ in range(abs(int(c[3:]))): keys.sink('rot', 1 if int(c[3:]) > 0 else 0); time.sleep(0.4)
                time.sleep(2)
            elif c.startswith('w') and c[1:].replace('.', '').isdigit(): time.sleep(float(c[1:]))
            elif c.startswith('s:'): pass
            else: keys.tap(c); time.sleep(2)
    def page_since(n0):                               # shim lines of the page renders after line n0
        L = shim(); return L, L[n0:]
    def to_page(n0):                                  # MENU was pressed: back to the AA page (the HMI may reopen it by itself)
        nav('enter w20'); L, new = page_since(n0)
        if not any('render page' in l for l in new): nav(a.naa_entry); L, new = page_since(n0)
        return L, new
    def press_slot(i, n0):                            # focus walks Open -> Status -> slots; press until slot i reports
        for _ in range(3):
            nav('rot+1 w1 enter w3'); L = shim()
            if any(l.startswith('NAASHIM setting %d ' % i) for l in L[n0:]): return L
        return shim()
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['menu_seen'] = emu.wait_menu(a.menu_wait)
        keys = Keys(SerialSink(emu.write), emu.speed); emu.nm_bootstrap()
        nav(a.naa_entry); emu.shotp('naaui-0-before-open')
        L = shim()
        C('before the first Open: nothing declared -> slots hidden, hint "Settings appear after Open"',
          any(l.startswith('NAASHIM render page 0 alive 0') for l in L) and 'NAASHIM Settings appear after Open 0' in L, ' | '.join(L))
        # ---- Open: naad starts, declares, publishes from naa.conf ----
        mk = len(emu.out); keys.tap('enter'); up = emu.wait_for(' UP pid=', 90, mk); time.sleep(8)
        Ln = naad(mk); pid = next((l.split('pid=')[1].split()[0] for l in Ln if ' UP pid=' in l), None); res['naad_pid'] = pid
        keys.tap('MENU'); time.sleep(6); n0 = len(L); L, new = to_page(n0)
        emu.shotp('naaui-1-declared')
        C('Open: naad declared its settings in shared memory; the page shows them from naa.conf (Normal / Off / Off / Left)',
          up and any('SETTINGS declared 4' in l for l in Ln) and any(l.startswith('NAASHIM render page 4 alive 1') for l in new)
          and all(x in new for x in ('NAASHIM Screen: Normal 0', 'NAASHIM Logging: Off 1', 'NAASHIM Autoconnect: Off 2', 'NAASHIM Driver side: Left 3')),
          ' | '.join(new))
        # ---- change Screen and Logging with the iDrive on the page ----
        mk = len(emu.out); n0 = len(L)
        L = press_slot(0, n0); n1 = len(L); L = press_slot(1, n1); time.sleep(3)
        emu.shotp('naaui-2-changed')
        new = L[n0:]; Ln = naad(mk); log.append('\n'.join(Ln))
        C('page: Screen Normal -> Centred, Logging Off -> On (shown at once after each press)',
          'NAASHIM setting 0 -> 1' in new and 'NAASHIM setting 1 -> 1' in new and 'NAASHIM Screen: Centred 0' in new and 'NAASHIM Logging: On 1' in new, ' | '.join(new))
        summ = [l for l in Ln if 'CONF screen=' in l]
        C('naad: naa.conf written for both, applied now (no session runs): CONF screen=centred logging=on',
          any('SET screen = centred: naa.conf written (now)' in l for l in Ln) and any('SET logging = on: naa.conf written (now)' in l for l in Ln)
          and summ and 'screen=centred' in summ[-1] and 'logging=on' in summ[-1], ' | '.join(l for l in Ln if ' SET ' in l or 'CONF screen=' in l))
        conf = run('/bin/cat %s/naa.conf' % D).replace('\r', ''); dflt = run('/bin/cat /etc/naa/naa.conf').replace('\r', '')
        cl, dl = conf.strip('\n').split('\n'), dflt.strip('\n').split('\n')
        diff = [(x, y) for x, y in zip(dl, cl) if x != y]
        C('naa.conf on the unit: screen = centred, logging = on; every other line (comments included) byte-identical',
          len(cl) == len(dl) and sorted(diff) == sorted([('screen = normal', 'screen = centred'), ('logging = off', 'logging = on')]),
          '%d/%d lines, diff %s' % (len(cl), len(dl), diff))
        t = run('/bin/ls %s %s/logs' % (D, D))
        C('derived files: logs.on + logs/naad.log written at once, no naa.conf.tmp left', 'logs.on' in t and 'naad.log' in t and 'naa.conf.tmp' not in t, ' '.join(t.split()))
        # ---- the page after leaving and coming back: naad's published state ----
        keys.tap('MENU'); time.sleep(6); n0 = len(L); L, new = to_page(n0)
        emu.shotp('naaui-3-reentered')
        C('page re-entered: shows naad\'s published values (Centred, On), no "next connection" star',
          'NAASHIM Screen: Centred 0' in new and 'NAASHIM Logging: On 1' in new and not any(' *' in l for l in new), ' | '.join(new))
        # ---- naad killed: page greyed; Open: the new naad reads the stored values ----
        keys.tap('MENU'); time.sleep(4)
        mk = len(emu.out); run('kill -9 %s; /bin/sleep 3' % pid); n0 = len(L); L, new = to_page(n0)
        emu.shotp('naaui-4-notrunning')
        C('naad dead: the page keeps the last values greyed (disabled) with "Not running: Open starts it"',
          any(l.startswith('NAASHIM render page 4 alive 0') for l in new) and 'NAASHIM Not running: Open starts it 4' in new and 'NAASHIM Screen: Centred 0' in new,
          ' | '.join(new))
        nav('rot-8')                                  # the HMI keeps the cursor on the (now disabled) row: back up to Open
        mk = len(emu.out); keys.tap('enter'); up = emu.wait_for(' UP pid=', 90, mk); time.sleep(8)
        Ln = naad(mk); summ = [l for l in Ln if 'CONF screen=' in l]
        keys.tap('MENU'); time.sleep(6); n0 = len(L); L, new = to_page(n0)
        emu.shotp('naaui-5-restarted')
        C('Open after the death: new naad reads naa.conf (screen=centred logging=on) and the page shows it live again',
          up and summ and 'screen=centred' in summ[0] and 'logging=on' in summ[0] and any(l.startswith('NAASHIM render page 4 alive 1') for l in new)
          and 'NAASHIM Screen: Centred 0' in new, (summ[0] if summ else '') + ' | ' + ' | '.join(new))
        res['reboot'] = 'not tested: cic-naa.ifs has no unit bring-up, /mnt/hbuser is the RAM stand-in (/dev/shmem/hbuser), lost at a reset'
        print('NOTE reboot persistence: %s' % res['reboot'], flush=True)
        tt = run('/usr/bin/pidin -p HmiMain')
        C('HmiMain alive throughout, no watchdog reset', 'HmiMain' in tt and not getattr(emu, 'resets', []), str(getattr(emu, 'resets', [])))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
        open(os.path.join(a.out, 'naa-%s-ui.txt' % a.tag), 'w').write('\n'.join(log))
        emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1


def emu_lines_from(emu, pfx, mark=0):
    return [l[l.index(pfx):].strip() for l in bytes(emu.out[mark:]).decode('latin1').replace('\r', '\n').splitlines() if pfx in l and 'echo' not in l]


def emu_lines(emu, pfx):
    return [l[l.index(pfx):].strip() for l in bytes(emu.out).decode('latin1').replace('\r', '\n').splitlines() if pfx in l and 'echo' not in l]


def run_aacpu(a, g):
    """baseline: the repo plugin path, same measurements as run_naa (latency + 30 s CPU window)"""
    Cic, Keys, SerialSink, AaHost = g['Cic'], g['Keys'], g['SerialSink'], g['AaHost']
    ovl_match, qemu_slot, nonblack = g['ovl_match'], g['qemu_slot'], g['nonblack']
    if not qemu_slot(limit=1): print('QEMU-BUSY'); return 3          # timing/CPU measurement: no other QEMU running
    if not _wait_phone(a): print('PHONE-BUSY'); return 3
    aah = AaHost(a, record=False); emu = Cic(a, window=a.window, console_port=0); res = {'test': 'aacpu', 'tag': a.tag}
    def times(): return emu.gsh('/usr/bin/pidin -p HmiMain times; /usr/bin/pidin -p cicaalive times', 60)
    try:
        emu.boot_cic(script=a.script); emu.wait_menu(a.menu_wait); keys = Keys(SerialSink(emu.write), emu.speed); emu.nm_bootstrap()
        for c in g['AA_ENTRY'].split():
            if c.startswith('rot'):
                for _ in range(int(c[4:])): keys.sink('rot', 1); time.sleep(0.4)
                time.sleep(2)
            elif c.startswith('w'): time.sleep(float(c[1:]))
            elif c.startswith('s:'): emu.shotp('aacpu-' + c[2:])
            else: keys.tap(c); time.sleep(2)
        i0 = times(); time.sleep(30); i1 = times(); hidle = (cpu_s(i1, 'HmiMain') or 0) - (cpu_s(i0, 'HmiMain') or 0)
        t_conn = time.time(); keys.tap('enter'); t_win = None
        while time.time() - t_conn < a.aa_wait:
            time.sleep(0.3); p = emu.shotp('aacpu-wait')
            if p and ovl_match(p, aah.ovl, step=16) > 0.6: t_win = time.time(); break
        t_ss, t_rx = aah.log_t('session start', True), aah.log_t('first frame received')
        res['latency_s'] = {'phone_session_start': round(t_ss - t_conn, 2) if t_ss else None, 'first_frame_received': round(t_rx - t_conn, 2) if t_rx else None,
                            'picture_in_window': round(t_win - t_conn, 2) if t_win else None}
        time.sleep(a.aa_settle); c0 = times(); time.sleep(30); c1 = times()
        res['cpu_30s'] = {'HmiMain_idle_s': round(hidle, 2), 'HmiMain_stream_s': round((cpu_s(c1, 'HmiMain') or 0) - (cpu_s(c0, 'HmiMain') or 0), 2),
                          'cicaalive_s': round((cpu_s(c1, 'cicaalive') or 0) - (cpu_s(c0, 'cicaalive') or 0), 2)}
        open(os.path.join(a.out, 'naa-%s-aacpu.txt' % a.tag), 'w').write('\n----\n'.join((i0, i1, c0, c1)))
    finally:
        emu.stop(); aah.stop()
    print(json.dumps(res, indent=1)); return 0
