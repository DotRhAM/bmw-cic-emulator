#!/opt/homebrew/bin/python3.14
"""Use the whole CIC in the emulator: the accepted m4v/M5 stack (car HmiMain + layermanager 8-layer + fake-mtp + fake-otf +
fake-eeprom coding) in a visible QEMU window, driven from the Mac keyboard, with Doom startable over the running HMI.
(emu/play-notes/cic-play.md)

  cic-play.py                    the emulated CAR (unit "car", emu/unit-notes/unit.md): boot (~1-2 min to a usable HMI), the ONE QEMU
                                 window takes the keys; network on (ftp/telnet/ssh forwards printed at start), state persists
  cic-play.py --unit NAME        another persistent unit (own disks, own ports);  --fresh: wipe the unit first (factory state)
  cic-play.py --headless         no window: drive it with emulator/runner/cic-ctl.py (control socket, path printed at start)
  cic-ctl.py key enter | rot +1 | hold BACK 1 | shot NAME | sh CMD | mtplog | wait-quiet | quit     (any running cic-play, any mode)
  CIC_TARGET=emu python3 probes/connect.py run ...   car tools against the running unit (probes/cictarget.py)
  cic-play.py --test boot        THE boot test: cold boot from scratch, checks the boot, saves the boot snapshot every other test of
                                 this configuration starts from (--snapshot auto|off|refresh; emu/play-notes/snapshots.md)
  cic-play.py --test accept      automated acceptance (headless): HMI menu, rotate moves exactly one row, press opens Radio, BACK
                                 returns, Doom over the HMI, BACK hold quits Doom and the HMI frame returns, HmiMain still alive
  cic-play.py --aa               the same CIC with Android Auto (var/images/cic-aa.ifs from emulator/image/mkimg-aa.sh):
                                 AAPlugin + libcicaa over a cic-hostpipe to the phone's head unit server (adb forward tcp:5277 tcp:5277),
                                 the AA picture is decoded on the Mac and shown INSIDE the CIC window where the car shows it (SM501
                                 host overlay, emu/aa-notes/aa-inwindow.md).  Start AA as on the car:
                                 CD/Multimedia (Enter), pad Left (source list), rotate to "Android Auto", Enter, Enter on "Connect";
                                 the AA page then takes the iDrive (rotate/press/pad/BACK go to the phone, MENU leaves AA)
  cic-play.py --naa [--naa-conf FILE] [--naa-mode MODE]   NATIVE Android Auto (emu/naa-notes/native-aa-design.md): settings from
                                 FILE (emu/naa/naa.conf documents every key) -> /mnt/hbuser/naa/naa.conf before boot; logs (logging = on)
                                 are copied to <out>/naa-logs-<tag>/ (default out: var/runs/<test>/) when the run ends.  --test naa (phone) / naaroute / naaconf / naaui
  cic-play.py --aa --test aa     automated: AA session + display flow ("Player started."), Connect->first-frame latency, picture in
                                 the CIC window, rotate / press / BACK through the key path change it, MENU returns the menu, a
                                 phone disconnect ends the session cleanly (emu/aa-notes/aa-route.md, aa-inwindow.md)
  cic-play.py --test nav         automated (emu/m4-notes/hmi-fidelity.md): open Navigation from the menu 4 times, every frame free of
                                 garbage colours, menu frame after BACK identical each time, no "out of vram" in the driver log
  cic-play.py --test settings    automated: Settings > Control display > Brightness +3, value kept after re-opening, saved on the host,
                                 and shown again after an emulator restart (two boots)
  cic-play.py --test displayoff  automated (emu/m4-notes/display-off.md): Telephone > Options > "Switch off control display" blanks
                                 the screen, rotate leaves it off, a press wakes it (Telephone page back); again, and MENU wakes it
                                 to the main menu, which still takes the knob
  cic-play.py --mirror car|SRC,..  SHADOW MODE (emu/mirror-notes/mirror.md): the HMI is fed the real car's MOST state + controller events
                                 (live: a READ-ONLY tap on the car over ssh, emu/mirror-notes/live-runbook.md; or recorded files); nothing
                                 is ever sent toward the car.  Image var/images/cic-mirror.ifs.   --test mirror: replay acceptance

UNITS (emulator/runner/unit.py): a unit = a PROFILE (the car: image, coding, flash images, HDD layout; firmware/profiles/) + its STATE
(var/units/<name>/): the car's four flash file systems (EFS_RO read-only at boot, as on the car), an 80 GB HDD with the
car's six qnx6 partitions, the settings fake-mtp keeps (display brightness: every change prints 'CIC-STATE ...' and is saved in the
unit), and a guard report per session (tripwires on the flash and the coding store, emulator/runner/guard.py).  Tests run on EPHEMERAL units
(--ephemeral, their default), so they never touch your unit.  The HMI's own rw store (/hbp, RAM flash) still starts empty each boot.

HMI WATCHDOG (--hmi-wd car, default; emu/m4-notes/watchdog-model.md): fake-mtp -W plays the car's MTP heartbeat watchdog and its reset
chain, so a hung HmiMain (slay -h) resets the emulated unit 60-90 s later and a dead one (crash, slay) at once, as on the car; the
runner performs the reset (QMP system_reset = the IOC) and runs the bring-up again.  --no-hmi-watchdog models the NO_HMI_WATCHDOG flag
(reset logged as ignored); --hmi-wd off = no model (old behaviour: a dead HMI stays black).  Images without the -W fake-mtp: unchanged.

Every key event goes ONE channel (2-byte frames -> QEMU SCIF0 -> guest /dev/ser2 -> fake-ch4 -S), which feeds the raw IOC ch4 path
(Doom) AND appends fake-mtp inject commands (HmiMain over MOST), like one physical iDrive event on the car.

KEYS (type into the QEMU window; --headless: the small Tk "CIC keys" window)
  Left/Right/Up/Down  pad          Enter  knob press            Q/E or ,/.  knob rotate -1/+1
  Space/Ctrl FIRE (knob)           Esc  knob long press         1 MENU 2 BACK 3 OPTION 4 RADIO 5 CD 6 NAV 7 TEL
  F1 or D   start Doom over the HMI (types the start command on the console)
  Backspace quit Doom (BACK held long enough)                   F12 quit the emulator
Console: `nc localhost <console port>` (printed at start) gives the guest serial ksh (the runner owns QEMU's stdio and bridges it).
"""
import argparse, json, os, re, socket, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import paths
import importlib.util
_sp = importlib.util.spec_from_file_location('doomplay', os.path.join(HERE, 'doom-play.py'))
dp = importlib.util.module_from_spec(_sp); sys.modules['doomplay'] = dp; _sp.loader.exec_module(dp)
from keybridge import Keys, KeyWindow, QemuKeySource, SerialSink, KEYMAP
import subprocess, tempfile, shutil
from ifsentry import ifs_entry
import unit as cicunit       # emulator/runner/unit.py: profile + state of an emulated car
import snapshot as cicsnap                                                          # emulator/runner/snapshot.py: boot snapshots (emu/play-notes/snapshots.md)

def read_ppm(p):
    d = open(p, 'rb').read(); m = re.match(rb'P6\s+(\d+)\s+(\d+)\s+(\d+)\s', d)
    return int(m.group(1)), int(m.group(2)), d[m.end():]
def pdiff(p1, p2):
    w, h, A = read_ppm(p1); w2, h2, B = read_ppm(p2)
    if (w, h) != (w2, h2): return -1
    n = 0
    for y in range(h):
        ra, rb = A[y * w * 3:(y + 1) * w * 3], B[y * w * 3:(y + 1) * w * 3]
        if ra == rb: continue
        for x in range(w):
            if ra[3 * x:3 * x + 3] != rb[3 * x:3 * x + 3]: n += 1
    return n
def rdiff(p1, p2, box=None, tol=40):
    """pixels inside box (x0, y0, x1, y1; None = whole frame) whose largest channel difference exceeds tol
    (decoded H.264 frames of an unchanged screen differ by a few levels everywhere)"""
    w, h, A = read_ppm(p1); w2, h2, B = read_ppm(p2)
    if (w, h) != (w2, h2): return -1
    x0, y0, x1, y1 = box or (0, 0, w, h); n = 0
    for y in range(y0, min(y1, h)):
        ra, rb = A[(y * w + x0) * 3:(y * w + min(x1, w)) * 3], B[(y * w + x0) * 3:(y * w + min(x1, w)) * 3]
        if ra == rb: continue
        for i in range(0, len(ra), 3):
            if max(abs(ra[i] - rb[i]), abs(ra[i + 1] - rb[i + 1]), abs(ra[i + 2] - rb[i + 2])) > tol: n += 1
    return n
def pdiff_hdr(p1, p2):
    """pdiff without the right status panel's title band (x >= 840, y < 56): the HMI re-lays out that title after a submenu visit
    ('Entertainment details' -> 'Entertainment d...' with the US coding; same on the pre-change image, emu/m4-notes/hmi-fidelity.md)"""
    w, h, A = read_ppm(p1); w2, h2, B = read_ppm(p2)
    if (w, h) != (w2, h2): return -1
    n = 0
    for y in range(h):
        x1 = 840 if y < 56 else w
        for x in range(w):
            if x < x1 and A[(y * w + x) * 3:(y * w + x) * 3 + 3] != B[(y * w + x) * 3:(y * w + x) * 3 + 3]: n += 1
    return n
def nonblack(p):
    w, h, A = read_ppm(p); z = bytes(3); return sum(1 for i in range(0, len(A), 3) if A[i:i + 3] != z)
def sel_row(p):
    """main-menu row with the orange selection frame (as m5-run.py: rows 50 px apart, row 0 at y=69; both the German and the US layout)"""
    w, h, A = read_ppm(p)
    for y in range(h):
        n = 0
        for x in range(200, min(w, 1230)):      # 200: the US layout frame starts at x=232 (German m4v at 520)
            i = (y * w + x) * 3
            if A[i] > 200 and 30 < A[i + 1] < 110 and A[i + 2] < 60: n += 1
        if n > 300: return (y - 69) // 50 if (y - 69) % 50 < 4 else None
    return None

def load_state(path):
    """host settings state: {(fb, inst, fkt): 'stat FB INST FKT PAYLOAD..'}"""
    st = {}
    try:
        for l in open(path):
            w = l.split()
            if len(w) >= 4 and w[0] == 'stat': st[tuple(x.upper() for x in w[1:4])] = ' '.join(w)
    except OSError: pass
    return st

# ---- boot snapshots (emulator/runner/snapshot.py, emu/play-notes/snapshots.md) ----
SNAP_SOURCES = [os.path.join(HERE, f) for f in ('cic-play.py', 'doom-play.py', 'keybridge.py', 'snapshot.py', 'ifsentry.py')] + \
               [os.path.join(HERE, 'unit.py'), os.path.join(paths.EMU_NAA, 'naaconf.py'), os.path.join(paths.EMU_MIRROR, 'mirror.py')]
def _norm_qextra(a):
    """QEMU arguments without what differs between two runs of the same configuration (unit dir, host ports, temp paths)"""
    u = getattr(a, 'unit', None); out = []
    for x in getattr(a, 'qextra', []):
        x = str(x)
        if u: x = x.replace(u.dir, '<UNIT>')
        x = re.sub(r'hostfwd=tcp:127\.0\.0\.1:\d+-', 'hostfwd=tcp:127.0.0.1:P-', x); x = re.sub(r'port=\d+', 'port=P', x)
        x = re.sub(r'host-overlay=.*', 'host-overlay=<OVL>', x)
        out.append(x)
    return out
def _mirror_sources_id(spec):
    ids = []
    for it in [x for x in (spec or '').split(',') if x]:
        path = it.split(':', 1)[-1].split('@', 1)[0]
        ids.append((it, cicsnap.file_id(path) if os.path.isfile(path) else None))
    return ids
def snap_plan(a, state):
    """what this boot does with snapshots: restore / create / cold (emu/play-notes/snapshots.md)"""
    mode = getattr(a, 'snapshot', 'off'); u = getattr(a, 'unit', None); ok, why = True, ''
    if getattr(a, 'mirror', '') == 'car': ok, why = False, 'live mirror of the car: its inputs cannot be reproduced'
    if u and not u.meta['factory_done']: ok, why = False, 'factory boot of unit %s (formats the HDD)' % u.name
    elif u and not getattr(u, 'pristine', False):
        ok, why = False, 'unit %s has been booted before: its disks are its own, a snapshot cannot stand in for this boot (cold boot; --fresh = pristine unit)' % u.name
    if mode == 'off' or not ok: return cicsnap.Snap('cic', {}, mode=mode, eligible=ok, why=why)
    nc_lines = _naaconf().lines_for(a) if getattr(a, 'script', '') == 'cic-naa.sh' else None
    inputs = {'qemu': cicsnap.file_id(a.qemu), 'ifs': cicsnap.file_id(a.ifs), 'qextra': _norm_qextra(a), 'script': a.script,
              'netdelay': getattr(a, 'netdelay', 45), 'state': sorted(state.values()), 'aa': bool(getattr(a, 'aa', False)),
              'aa_auto': bool(getattr(a, 'aa_auto', False)), 'hmi_wd': getattr(a, 'hmi_wd', 'car'), 'no_hmi_watchdog': bool(getattr(a, 'no_hmi_watchdog', False)),
              'wd': [getattr(a, 'wd_tick', 30000), getattr(a, 'wd_grace', 60000)], 'mirror': _mirror_sources_id(a.mirror) if getattr(a, 'mirror_on', False) else None,
              'naa_conf': nc_lines, 'reg_extra': [list(x) for x in getattr(a, 'reg_extra', [])], 'sources': cicsnap.sources_id(SNAP_SOURCES),
              'unit': u.snap_inputs() if u else None}
    return cicsnap.Snap('cic', inputs, files=u.snap_files() if u else [], mode=mode)

class Cic(dp.Emu):
    def __init__(s, a, window, console_port):
        s.state_path = getattr(a, 'state', None); s.state = load_state(s.state_path) if s.state_path and not getattr(a, 'state_fresh', False) else {}
        s.t_created = time.time(); s.snap = snap_plan(a, s.state); s._skip_menu = s._skip_nm = s._ready_done = False; s._boot_ok = None
        u = getattr(a, 'unit', None)
        if u: u.pristine = False               # this boot (cold or restored) makes the unit's disks its own
        if s.snap.mode != 'off': print('[snapshot] %s: %s' % (s.snap.action, s.snap.why), flush=True)
        qx = list(getattr(a, 'qextra', []))
        if s.snap.action == 'restore':
            s.snap.prepare_restore()
            ms = getattr(a, '_mirror_session_obj', None)
            if ms: ms.br.feeder.skip_backlog_once = True     # the restored guest already has the backlog (in its pipe FIFO or consumed)
            a.qextra = qx + s.snap.qemu_args()
        try: dp.Emu.__init__(s, a, window)
        finally: a.qextra = qx
        s.clients = []; s.cl = threading.Lock(); s.on_out = s._fan; s._lb = b''
        if console_port: s._serve(console_port)
        if not hasattr(a, '_emus'): a._emus = []
        a._emus.append(s)                     # the unit's guard report reads every console of the session (UNIT-TRIP lines)
    def _state_line(s, ln):
        """'CIC-STATE stat FB INST FKT PAYLOAD..' from fake-mtp: keep it in the host state file"""
        w = ln.split('CIC-STATE', 1)[1].split()
        if not s.state_path or len(w) < 4 or w[0] != 'stat': return
        s.state[tuple(x.upper() for x in w[1:4])] = ' '.join(w)
        os.makedirs(os.path.dirname(s.state_path) or '.', exist_ok=True)
        with open(s.state_path + '.tmp', 'w') as f:
            f.write('# cic-play settings state (fake-mtp rules format), emu/m4-notes/hmi-fidelity.md\n' + ''.join(v + '\n' for v in s.state.values()))
        os.replace(s.state_path + '.tmp', s.state_path)
    # ---- console bridge: QEMU stdio <-> any number of telnet/nc clients ----
    def _fan(s, b):
        s._lb += b
        while b'\n' in s._lb:
            ln, s._lb = s._lb.split(b'\n', 1)
            if ln.lstrip().startswith(b'CIC-STATE stat'): s._state_line(ln.decode('latin1'))
            if ln.lstrip().startswith(b'CIC-IOC-RESET'): s._ioc_reset_req(ln.decode('latin1').strip())
            if ln.strip() == b'UNIT-FACTORY-DONE' and getattr(s.a, 'unit', None): threading.Thread(target=s.a.unit.factory_finished, daemon=True).start()
        if len(s._lb) > 4096: s._lb = s._lb[-512:]
        with s.cl:
            for c in list(s.clients):
                try: c.sendall(b)
                except OSError: s.clients.remove(c)
    def _serve(s, port):
        srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try: srv.bind(('127.0.0.1', port)); srv.listen(4)
        except OSError as e: print('console port %d unavailable: %s' % (port, e)); return
        def acc():
            while True:
                c, _ = srv.accept()
                with s.cl: s.clients.append(c)
                threading.Thread(target=s._cin, args=(c,), daemon=True).start()
        def cin(): pass
        threading.Thread(target=acc, daemon=True).start()
    def _cin(s, c):
        try:
            while True:
                d = c.recv(256)
                if not d: break
                d = bytes(x for x in d if x not in (0xFF,))        # drop telnet IAC bytes (rough)
                s.q.stdin.write(d.replace(b'\n', b'\r') if b'\r' not in d else d); s.q.stdin.flush()
        except Exception: pass
        with s.cl:
            if c in s.clients: s.clients.remove(c)
    # ---- boot ----
    def boot_cic(s, hmiargs='', script='cic.sh', start=0):
        if s.snap.action == 'restore' and not s._ready_done: return s._snap_restore()
        ok = s._boot_cic(hmiargs, script, start); s._boot_ok = ok; return ok
    # ---- boot snapshots: restore at boot_cic, save at the first HMI-ready (end of the first nm_bootstrap) ----
    def snap_facts(s): return {}                # subclasses: more host-side facts to keep with the snapshot
    def snap_restore_facts(s, extra): pass
    def _snap_restore(s):
        facts, con = s.snap.restore(s.qmp)
        s.out.extend(con); s.tl = facts.get('tl', []) + s.tl
        for ln in con.replace(b'\r', b'\n').split(b'\n'):        # host files the cold run wrote from these lines (settings state)
            if ln.lstrip().startswith(b'CIC-STATE stat'): s._state_line(ln.decode('latin1').strip())
        now = time.time(); s.t_start = now - facts['ready_rel']; s.launch_t = s.t_start + facts['launch_rel']; s.boot_s = facts['boot_s']
        s._nm_prepared = True; s._skip_menu = s._skip_nm = True; s._boot_ok = facts['launched']
        s.connect_keys(); ch = s._chardevs_connected()
        s.qmp([{'execute': 'cont'}])
        s.snap_restore_facts(facts.get('extra', {}))
        print('[snapshot] restored in %.1f s (state load %.2f s; cold boot to HMI-ready was %.0f s)' % (time.time() - s.t_created, s.snap.load_s, facts['ready_rel']), flush=True)
        s._at_ready(chardevs=ch)
        return facts['launched']
    def _chardevs_connected(s, secs=15):
        """every client socket chardev (host pipes: AA relay, video sink, mirror feeder) connected to its host end"""
        end = time.time() + secs; bad = []
        while time.time() < end:
            r = s.qmp([{'execute': 'query-chardev'}])[0].get('return', [])
            bad = [c['label'] for c in r if c.get('filename', '').startswith('disconnected:')]
            if not bad: return True
            time.sleep(0.1)
        print('[snapshot] WARNING: chardevs not connected: %s' % bad, flush=True); return False
    def _at_ready(s, chardevs=None):
        """first HMI-ready of this process: save the snapshot (cold boot), then the same health check on every path"""
        s._ready_done = True
        if s.snap.action == 'create':
            if not s._boot_ok or b'CIC-IOC-RESET' in bytes(s.out) or getattr(s, 'resets', None):
                print('[snapshot] not saved: the boot was not clean (launched %s, resets %s)' % (s._boot_ok, len(getattr(s, 'resets', []))), flush=True)
            else:
                now = time.time()
                facts = {'launched': s._boot_ok, 'boot_s': s.boot_s, 'launch_rel': s.launch_t - s.t_start, 'ready_rel': now - s.t_start,
                         'tl': s.tl[-300:], 'extra': s.snap_facts()}
                try:
                    s.snap.save(s.qmp, facts, bytes(s.out))
                    print('[snapshot] saved %s in %.1f s (cold boot to HMI-ready %.0f s)' % (s.snap.saved, s.snap.save_s, facts['ready_rel']), flush=True)
                except Exception as e: print('[snapshot] save failed: %s' % e, flush=True)
        if s.snap.mode == 'off': return
        s._ready_mark = len(s.out)
        if chardevs is None: chardevs = s._chardevs_connected()
        t = time.time(); s.gsh('/bin/sleep 1', 60); dt = time.time() - t
        s.snap_health = {'console_and_timer': bool(s.typ_wait), 'sleep1_host_s': round(dt, 2), 'chardevs': chardevs, 'restored': s.snap.restored}
        print('[snapshot] health at HMI-ready (%s): console + guest timer %s (guest sleep 1 took %.2f s host), host pipes/chardevs %s' % (
            'restored' if s.snap.restored else 'cold', 'ok' if s.typ_wait else 'FAILED', dt, 'connected' if chardevs else 'NOT connected'), flush=True)
    def stop(s):
        m = getattr(s, '_ready_mark', None)
        if m is not None and s.q.poll() is None:
            t = bytes(s.out[m:]).decode('latin1')
            s.snap_after = {'heartbeats_answered': t.count('Processed Heartbeat Response Message'), 'watchdog_failures': t.count('Watchdog failure '),
                            'ioc_resets': t.count('CIC-IOC-RESET')}
            print('[snapshot] after HMI-ready (%s run, %.0f s): %s' % ('restored' if s.snap.restored else 'cold', time.time() - s.t_start - 0, s.snap_after), flush=True)
        dp.Emu.stop(s)
    def _boot_cic(s, hmiargs='', script='cic.sh', start=0):
        t0 = time.time(); ok = s.wait_for('starting ksh', 90, start); time.sleep(3)
        aa = script == 'cic-aa.sh'
        u = getattr(s.a, 'unit', None)
        if u and script == 'unit-boot.sh':           # the emulated car's bring-up (flash, HDD, network, then cic.sh)
            s.typ('export UNIT_FACTORY="%s" NETDELAY="%d"' % ('' if u.meta['factory_done'] else '1', getattr(s.a, 'netdelay', 45))); time.sleep(0.5)
        mtp = '-q /etc/mtp-queue.txt -i /dev/shmem/inj' + (' -R /etc/aa-most.txt' if aa else '')   # AA: video route answers (emu/aa/aa-most.txt)
        for v in s.state.values(): s.typ('echo "%s" >> /dev/shmem/mtp-state.txt' % v)   # Settings devices + the saved state (a missing state file is fine)
        noauto = ' AA_NOAUTO="1"' if aa and not getattr(s.a, 'aa_auto', False) else ''           # AA: Connect from the AA page, as on the car
        s.typ('export HMIARGS="%s" LMARGS="" MTPARGS="%s" OTF="1" EEP="1" CH4OPTS=""%s' % (hmiargs, mtp, noauto)); time.sleep(1)
        # only images that carry the rules (older images' fake-mtp takes a single -R); with --aa: 3 rule files (fake-mtp takes 4)
        s.typ('[ -e /etc/cic-most.txt ] && MTPARGS="$MTPARGS -R /etc/cic-most.txt -R /dev/shmem/mtp-state.txt -S /dev/shmem/mtp-state.txt"'); time.sleep(0.5)
        s.wd_args()
        if getattr(s.a, 'mirror_on', False): s.typ(_mirror().GUEST_CMD); time.sleep(0.5)    # --mirror: guest end of the host pipe (emu/mirror)
        if script == 'cic-naa.sh': _naa_stage(s)              # --naa-conf / --naa-mode -> /mnt/hbuser/naa/naa.conf (emu/naa/naaconf.py)
        mark = len(s.out); s.typ('ksh /etc/%s' % script)
        fac = bool(u and script == 'unit-boot.sh' and not u.meta['factory_done'])
        if fac: print('[cic-play] FACTORY boot of unit %s: formatting the HDD partitions + seed (one time per profile, ~15-20 min)' % u.name, flush=True)
        end = time.time() + 400 + (1800 if fac else 0)
        while ok and time.time() < end and not s.has('M4-HMI-LAUNCHED', mark):
            if u and script == 'unit-boot.sh' and (s.has('UNIT-FACTORY-FAILED', mark) or s.has('UNIT-HDD-MOUNT-FAILED', mark) or s.has('UNIT-ABORT', mark)):
                t = bytes(s.out[mark:]).decode('latin1'); bad = [l.strip() for l in t.splitlines() if 'FAILED' in l or 'ABORT' in l]
                print('[cic-play] UNIT BRING-UP FAILED (unit %s, state %s): %s\n  The HDD/flash of this unit is not usable. A QEMU older than patch 0034 '
                      '(emulator/qemu/patches/README.md) corrupts HDD writes: rebuild var/qemu/build (emulator/qemu/build.sh), then start the unit again with --fresh.' % (u.name, u.dir, ' | '.join(bad[:4])), flush=True)
                ok = False; break
            if s.q.poll() is not None: break
            time.sleep(0.5)
        ok = ok and s.has('M4-HMI-LAUNCHED', mark); s.launch_t = time.time(); s.boot_s = round(s.launch_t - t0)
        s.wait_for('fake-ch4: key serial', 30, mark)
        if not s.ks: s.connect_keys()          # after an emulated IOC reset the host key channel is still connected
        return ok
    # ---- HMI watchdog model (emu/m4-notes/watchdog-model.md): fake-mtp -W plays Second's MTP heartbeat watchdog and Root's
    # CMtpStateFSM / CPMtpWrapper::handleWDError; a decided reset prints 'CIC-IOC-RESET' and this host side plays the IOC:
    # QMP system_reset (cold boot of the same image), then the normal bring-up runs again (script, menu, NetworkMaster bootstrap). ----
    def wd_args(s):
        a = s.a
        if getattr(a, 'hmi_wd', 'car') == 'off': return
        if getattr(a, 'no_hmi_watchdog', False): s.typ('echo > /dev/shmem/NO_HMI_WATCHDOG'); time.sleep(0.3)
        # only a fake-mtp that knows -W (older images: unchanged command line)
        # (no $(...) here: no pipe manager this early in the boot)
        s.typ('/usr/bin/fake-mtp -? 2>/dev/shmem/fmu; while read -r l; do case "$l" in *"-W ms"*) MTPARGS="$MTPARGS -W %d -X %d -N /dev/shmem/NO_HMI_WATCHDOG";; esac; done < /dev/shmem/fmu'
              % (getattr(a, 'wd_tick', 30000), getattr(a, 'wd_grace', 60000))); time.sleep(0.5)
    def _ioc_reset_req(s, line):
        if getattr(s.a, 'hmi_wd', 'car') == 'off' or getattr(s, '_resetting', False): return
        s._resetting = True
        threading.Thread(target=s.ioc_reset, args=(line,), daemon=True).start()
    def ioc_reset(s, line):
        s.resets = getattr(s, 'resets', []); t = time.time(); s.resets.append(t)
        print('[cic-play] %s -> IOC reset (QMP system_reset), reset #%d at %.1f s' % (line, len(s.resets), t - s.t_start), flush=True)
        mark = len(s.out)
        try: s.qmp([{'execute': 'system_reset'}])
        except Exception as e: print('[cic-play] system_reset failed: %s' % e, flush=True); s._resetting = False; return
        s._nm_prepared = False; s._resetting = False          # /dev/shmem is gone; a reset during the next bring-up is handled again
        ok = s.boot_cic(script=getattr(s.a, 'script', 'cic.sh'), start=mark)
        s.reboot_t = getattr(s, 'reboot_t', []); s.reboot_t.append((t, s.launch_t if ok else None))
        if ok and getattr(s, 'rebringup_menu', True) and s.wait_menu(getattr(s.a, 'menu_wait', 240)):
            s.nm_bootstrap(); print('[cic-play] HMI back after the reset (%.0f s)' % (time.time() - t), flush=True)
            if getattr(s, 'mirror', None): s.mirror.live()                # --mirror: the new guest starts empty, send the car state again
    def shotp(s, name):
        p = os.path.join(s.a.out, 'cic-%s-%s' % (s.a.tag, name))
        try:
            s.qmp([{'execute': 'screendump', 'arguments': {'filename': p + '.ppm', 'format': 'ppm'}},
                   {'execute': 'screendump', 'arguments': {'filename': p + '.png', 'format': 'png'}}]); return p + '.ppm'
        except Exception: return None
    def wait_menu(s, secs=240):
        if s._skip_menu: s._skip_menu = False; return True      # restored: the menu was drawn when the snapshot was taken
        s.nm_prepare()              # typed while the menu is still loading, so the bootstrap itself is one short line
        end = time.time() + secs
        while time.time() < end and s.q.poll() is None:
            time.sleep(1.5); p = s.shotp('boot')
            if p and nonblack(p) > 50000: time.sleep(1); return True
        return False
    # ---- NetworkMaster / Monitor bootstrap (time from "menu drawn" to "first key accepted"; emu/m1-notes/responsiveness.md section 4) ----
    # HmiMain answers each of the four telegrams within ~0.1 s (registry -> proxies active + notification registrations + C30 config,
    # acknowledged 130 ms later; Monitor / UserMonitorControl status -> enableScreen + second C30 config 20 ms later).  The former fixed
    # sleeps (2 + 20 + 2 + 2 + 25 s, plus ~11 s of console typing) were only waiting.  Now: the sequence is stored in the guest
    # (/dev/shmem/nmboot) while the menu loads; fake-mtp's own 'wait MS' inject command spaces the telegrams; nm_bootstrap appends the
    # stored lines to the inject file with one short console line.  Same telegrams, same order as before (and as m5-run.py).
    NMBOOT = '/dev/shmem/nmboot'
    def _typ_fast(s, c, d=0.012):
        for ch in c.encode() + b'\r':
            try: s.q.stdin.write(bytes([ch])); s.q.stdin.flush()
            except Exception: return
            time.sleep(d)
    def nm_prepare(s):
        if getattr(s, '_nm_prepared', False): return
        s._nm_prepared = True
        ent = [(0xE5, 1), (0xE5, 0xF), (0xE5, 2), (5, 0), (0xD1, 2), (0xC9, 0), (0xCF, 1), (0x10, 1), (0x6F, 1)] + list(getattr(s.a, 'reg_extra', []))
        if getattr(s.a, 'aa', False):   # AA video route: ConnectionMaster, VideoConnectionMaster, VideoSink, AuxIn of AAPlugin's factories
            ent += [x for x in [(0x03, 0), (0xD7, 1), (0xD8, 1), (0x24, 0x26)] if x not in ent]
        pl = b''.join(bytes([0x01, i + 1, fb, inst]) for i, (fb, inst) in enumerate(ent)); n = 12 + len(pl)
        t = bytes([n >> 8, n & 255, 2, 0, 1, 0, 2, 0, 0x0A, 0x01, 0x0C, 0]) + pl
        c = bytes([0, 13, 2, 0, 1, 0, 2, 0, 0x0A, 0x00, 0x0C, 0, 2])
        seq = ['hex ' + ' '.join('%02X' % x for x in t), 'wait 300', 'hex ' + ' '.join('%02X' % x for x in c), 'wait 300']
        for fb, inst, fkt in ((0x6F, 1, 0x400), (0xD1, 2, 0x432)):      # screen enable: Monitor 6F.01 0x400, D1.02 0x432 UserMonitorControl
            seq += ['hex 00 0D 02 00 01 00 %02X %02X %02X %02X 0C 00 01' % (fb, inst, fkt >> 8, fkt & 255), 'wait 200']
        for i, l in enumerate(seq): s._typ_fast('echo "%s" %s %s' % (l, '>>' if i else '>', s.NMBOOT))
    def nm_bootstrap(s, prime_wait=2.5):
        """as m5-run.py: NetworkMaster 02.00 registry + Configuration=2, then Monitor 6F.01 / D1.02 status (screen enable)"""
        if s._skip_nm: s._skip_nm = False; return                # restored: the bootstrap ran before the snapshot was taken
        s.nm_prepare()
        s._typ_fast('while read -r l; do echo "$l"; done < %s >> /dev/shmem/inj' % s.NMBOOT)
        time.sleep(1.0 + prime_wait)        # 1.0 s = the 'wait' lines; prime_wait lets the enableScreen redraw finish before a test's first shot
        if not s._ready_done: s._at_ready()
    def gsh(s, cmd, secs=60):
        """run a guest shell command on the console, return its output (text between two markers)"""
        s.nsh = getattr(s, 'nsh', 0) + 1; m = 'GSH%dEND' % s.nsh; mark = len(s.out)
        s.typ('%s; echo %s""%s' % (cmd, m[:3], m[3:]))     # marker split by "" so the echoed command line does not match
        s.typ_wait = s.wait_for(m + '\r', secs, mark) or s.wait_for(m + '\n', 1, mark)
        t = bytes(s.out[mark:]).decode('latin1'); e = t.find('%s""%s' % (m[:3], m[3:]))   # end of the echoed command (may wrap)
        i = t.find('\n', e if e >= 0 else 0); j = t.rfind(m)
        return t[i + 1:j] if j > i >= 0 else t
    def start_doom(s, doomargs=''):
        s.typ('DOOMARGS="%s" ksh /etc/cic-doom.sh' % doomargs)

# ---- control socket: the public way to drive a running cic-play from outside (emulator/runner/cic-ctl.py), windowed or headless ----
class Control:
    """unix socket; one command per line, reply lines end with a line '.'.  Commands:
      key NAME..          tap keys (keybridge names: enter, BACK, MENU, OPTION, RADIO, CD, NAV, TEL, up/right/down/left, quit=BACK long)
      hold NAME SECS      hold a key            rot N           knob detents (+cw / -ccw)
      shot NAME           screenshot, replies the .png path            wait-quiet [SECS]   until the screen stops changing
      sh CMD              guest shell command on the serial console, replies its output
      mtplog [N]          last N lines of fake-mtp's log            inj LINE   one fake-mtp inject line (raw MOST telegram)
      doom                start Doom over the HMI                  status     unit, ports, HMI ready     quit   end the emulator
      reset               IOC reset (reboot; disks keep their state), returns when the HMI menu is back"""
    def __init__(s, emu, path, on_quit):
        s.emu = emu; s.path = path; s.on_quit = on_quit; s.lock = threading.Lock(); s.ready = threading.Event()
        s.keys = Keys(SerialSink(lambda b: emu.write(b) if emu.ks else None), emu.speed)
        try: os.unlink(path)
        except OSError: pass
        s.srv = socket.socket(socket.AF_UNIX); s.srv.bind(path); s.srv.listen(4)
        threading.Thread(target=s._acc, daemon=True).start()
    def _acc(s):
        while True:
            try: c, _ = s.srv.accept()
            except OSError: return
            threading.Thread(target=s._cl, args=(c,), daemon=True).start()
    def _cl(s, c):
        f = c.makefile('rw')
        try:
            for l in f:
                try: r = s.run(l.strip())
                except Exception as e: r = 'ERR %s' % e
                f.write(r.rstrip('\n') + '\n.\n'); f.flush()
        except OSError: pass
        c.close()
    def run(s, line):
        w = line.split(None, 1); c = w[0] if w else ''; arg = w[1] if len(w) > 1 else ''; e = s.emu
        if c in ('key', 'hold', 'rot', 'wait-quiet') and not s.ready.is_set(): return 'ERR HMI not input-ready yet (menu not drawn); try again'
        if c == 'key':
            for k in arg.split(): s.keys.tap(k); time.sleep(0.3)
            return 'ok'
        if c == 'hold': k, t = arg.split(); s.keys.hold(k, float(t)); return 'ok'
        if c == 'rot':
            n = int(arg)
            for _ in range(abs(n)): s.keys.sink('rot', 1 if n > 0 else 0); time.sleep(0.4)
            return 'ok'
        if c == 'shot': p = e.shotp(arg or 'shot'); return p[:-4] + '.png' if p else 'ERR screendump failed'
        if c == 'wait-quiet':
            ref = e.shotp('ctl-ref'); p = settle(e, 'ctl-quiet', ref, quiet=float(arg or 4), cap=120); return p[:-4] + '.png' if p else 'ERR'
        if c == 'sh':
            with s.lock: return e.gsh(arg, 300)
        if c == 'mtplog':
            with s.lock: return e.gsh('/mnt/EFS_RO/opt/bin/tail -n %d /dev/shmem/mtp.log 2>/dev/null || /bin/cat /dev/shmem/mtp.log' % int(arg or 40), 120)
        if c == 'inj':
            with s.lock: e.typ('echo "%s" >> /dev/shmem/inj' % arg.replace('"', '')); return 'ok'
        if c == 'doom': e.start_doom(); return 'ok'
        if c == 'reset':            # IOC reset (QMP system_reset), the unit's disks keep their state; full bring-up again
            s.ready.clear(); e.rebringup_menu = True
            e.ioc_reset('cic-ctl reset')                 # (bring-up, menu, NetworkMaster bootstrap)
            p = e.shotp('ctl-reset'); s.ready.set()
            return 'ok' if p and nonblack(p) > 50000 else 'ERR HMI menu not drawn after the reset'
        if c == 'status':
            u = getattr(e.a, 'unit', None)
            return json.dumps({'hmi_ready': s.ready.is_set(), 'unit': u.name if u else None, 'ports': getattr(u, 'ports', None), 'ephemeral': u.ephemeral if u else None})
        if c == 'quit': threading.Thread(target=s.on_quit, daemon=True).start(); return 'bye'
        return 'ERR unknown command %r (key, hold, rot, shot, wait-quiet, sh, mtplog, inj, doom, status, quit)' % c
    def close(s):
        try: s.srv.close(); os.unlink(s.path)
        except OSError: pass

def ctl_path(a):
    u = getattr(a, 'unit', None)
    return os.path.join(u.dir, 'ctl.sock') if u else os.path.join(tempfile.gettempdir(), 'cic-play-%d.sock' % os.getpid())

# ---- Android Auto (--aa): host ends of the two cic-hostpipes (emu/aa/hprelay.py -> phone, emu/aa/vidsink.py -> decoder ->
# SM501 host overlay file, shown inside the QEMU window by emulator/qemu/patches/0025) ----
AA = paths.EMU_AA
sys.path.insert(0, AA); import carvideo          # emu/aa/carvideo.py: reference of the car's post-decode chain (QEMU 0026)
class AaHost:
    def __init__(s, a, record=False):
        s.a = a; s.p = []; o = lambda n: os.path.join(a.out, n % a.tag)
        s.relay_log, s.vid, s.vlog = o('hprelay-cic-%s.log'), o('aa-video-cic-%s.h264'), o('vidsink-cic-%s.log')
        rp, vp = a.aa_ports
        for port in (rp, vp):         # a second cic-play (the user's, or a test) on the same ports would cross-connect the QEMUs
            with socket.socket() as t:
                if t.connect_ex(('127.0.0.1', port)) == 0: raise SystemExit('AA host port %d busy (another cic-play --aa running?): use --aa-ports' % port)
        s.ovl = os.path.join(tempfile.gettempdir(), 'cic-aa-overlay-%d.bin' % vp)     # decoded frames, mapped by QEMU (RAM-backed tmp)
        for f in (s.relay_log, s.vid, s.vlog, s.vlog + '.ffmpeg', s.ovl):
            if os.path.exists(f): os.remove(f)
        s.p.append(subprocess.Popen([sys.executable, '-I', os.path.join(AA, 'hprelay.py'), str(rp), str(a.aa_phone_port), s.relay_log]))
        s.p.append(subprocess.Popen([sys.executable, '-I', os.path.join(AA, 'vidsink.py'), str(vp), s.ovl, s.vlog] + (['--record', s.vid] if record else [])))
        for _ in range(50):
            if os.path.exists(s.ovl): break
            time.sleep(0.1)
        a.qextra = ['-chardev', 'socket,id=aa,host=127.0.0.1,port=%d,reconnect-ms=100' % rp, '-device', 'cic-hostpipe,chardev=aa',
                    '-chardev', 'socket,id=vid,host=127.0.0.1,port=%d,reconnect-ms=100' % vp, '-device', 'cic-hostpipe,chardev=vid,addr=0x06200000',
                    '-global', 'sysbus-sm501.host-overlay=' + s.ovl]
    def disconnect_phone(s):
        """drop the phone connection as a USB unplug would (hprelay SIGUSR1)"""
        s.p[0].send_signal(__import__('signal').SIGUSR1)
    def log_t(s, key, relay=False):
        """epoch time logged by vidsink ('first frame received' / 'first frame decoded') or hprelay ('session start'); None if not yet"""
        try:
            for l in open(s.relay_log if relay else s.vlog):
                if key in l and '@' in l: return float(l.rsplit('@', 1)[1])
        except OSError: pass
        return None
    def nframes(s):
        """frames decoded into the overlay so far (overlay file header seq)"""
        try:
            with open(s.ovl, 'rb') as f: h = f.read(12)
            return int.from_bytes(h[8:12], 'little') if h[:4] == b'QOVL' else 0
        except OSError: return 0
    def stop(s):
        for p in s.p:
            try: p.terminate(); p.wait(5)
            except Exception: pass
        for p in s.p:
            if p.poll() is None: p.kill()

def settle(emu, name, ref, quiet=4, cap=90):
    """poll screendumps until the frame has changed from ref and then stayed unchanged for `quiet` s (or cap); returns final ppm"""
    t0 = time.time(); prev = open(ref, 'rb').read() if ref else b''; last = t0; p = None
    while time.time() - t0 < cap:
        time.sleep(0.5); p = emu.shotp(name + '_t')
        if not p: continue
        b = open(p, 'rb').read()
        if b != prev: last = time.time(); prev = b
        elif last > t0 and time.time() - last >= quiet: break
    time.sleep(1); return emu.shotp(name)

def settle_big(emu, name, ref, minpx, cap=150, quiet=4):
    """like settle() but only accepts a frame that differs from ref by > minpx pixels (the Radio submenu appears after a 'please wait' stage)"""
    t0 = time.time(); p = None; last = None; lastt = t0
    while time.time() - t0 < cap:
        time.sleep(1); p = emu.shotp(name + '_t')
        if not p or pdiff(ref, p) <= minpx: continue
        b = open(p, 'rb').read()
        if b != last: last = b; lastt = time.time()
        elif time.time() - lastt >= quiet: break
    time.sleep(1); return emu.shotp(name)

def run_manual(a):
    if getattr(a, 'mirror', ''): return _mirror_manual(a)
    aah = AaHost(a) if a.aa or getattr(a, 'naa', False) else None
    try: return _run_manual(a, aah)
    finally:
        if aah: aah.stop()           # relay and video sink (+ its decoder) go with the emulator (also on Ctrl-C)

def _mirror():
    """emu/mirror/mirror.py (shadow mode: real CIC data -> this emulator, read-only toward the car; emu/mirror-notes/mirror.md)"""
    if 'cicmirror' not in sys.modules:
        sp = importlib.util.spec_from_file_location('cicmirror', os.path.join(paths.EMU_MIRROR, 'mirror.py'))
        m = importlib.util.module_from_spec(sp); sys.modules['cicmirror'] = m; sp.loader.exec_module(m)
    return sys.modules['cicmirror']
def mirror_session(a):
    out = a.mirror_out or os.path.join(paths.RUNS, 'mirror-sessions', time.strftime('%Y%m%dT%H%M%S') + '-%s.mirror' % ('car' if a.mirror == 'car' else 'replay'))
    ms = _mirror().Session(a.mirror, port=a.mirror_port, out=out, knob=a.mirror_knob, speed=a.mirror_speed, seconds=a.mirror_seconds,
                           trace=a.mirror_trace)
    a.qextra = list(getattr(a, 'qextra', [])) + ms.qemu_args(); a.mirror_on = True; a._mirror_session_obj = ms
    return ms
def _mirror_manual(a):
    """--mirror car|FILE: the emulator in shadow mode, in the window; the iDrive keys of the window still work"""
    ms = mirror_session(a); res = 1
    try:
        a._mirror_session = ms; res = _run_manual(a, None)
    finally:
        r = ms.stop(); print(_mirror().report_text(r), flush=True)
        json.dump(r, open(ms.br.out + '.report.json', 'w'), indent=1); print('mirror session: %s (+ .report.json)' % ms.br.out, flush=True)
    return res

def _run_manual(a, aah):
    emu = Cic(a, window=not a.headless, console_port=a.console_port); emu.echo = True
    emu.mirror = getattr(a, '_mirror_session', None); done = threading.Event()
    ctl = Control(emu, ctl_path(a), done.set)
    print('booting the CIC%s ... console: nc localhost %d ; control: python3 emulator/runner/cic-ctl.py%s ...  (socket %s)%s' % (
        ' with Android Auto' if a.aa else '', a.console_port, '' if not getattr(a, 'unit', None) or a.unit.name == 'car' else ' --unit ' + a.unit.name,
        ctl.path, '' if a.headless else '; type into the QEMU window (click it once if not focused).'), flush=True)
    if not emu.boot_cic(script=a.script):
        print('boot failed'); ctl.close(); emu.stop(); return 1
    keys = Keys(SerialSink(emu.write), emu.speed)
    def boot_hmi():
        if emu.wait_menu():
            emu.nm_bootstrap(); ctl.ready.set(); print('HMI ready (iDrive keys now drive the menu). F1/D starts Doom.', flush=True)
            if emu.mirror: emu.mirror.live(); print('Shadow mode: car state + controller events from %s now drive the HMI.' % a.mirror, flush=True)
            if getattr(a, 'naa', False): print('Native Android Auto: CD/Multimedia (Enter), Left, rotate to "Android Auto", Enter, Enter on Open; MENU (key 1) leaves it, BACK held 1 s too.', flush=True)
            if a.aa: print('Android Auto: CD/Multimedia (Enter), Left, rotate to "Android Auto", Enter, Enter on Connect; the picture appears in this window (MENU = key 1 leaves it).', flush=True)
    threading.Thread(target=boot_hmi, daemon=True).start()
    if emu.window:      # ONE window: keys typed into the QEMU window itself (hw/sh4/cic-keys.c via emulator/qemu/patches/0022)
        emu.front()
        QemuKeySource(emu.qkeys_path, keys, extra={'f1': emu.start_doom, 'd': emu.start_doom}, on_quit=done.set)
    try:
        while not done.is_set() and emu.q.poll() is None: time.sleep(0.3)
    except KeyboardInterrupt: pass
    for n in list(keys.down): keys.release(n)
    _naa_pull_logs(a, emu)
    ctl.close(); emu.stop(); return 0

def run_accept(a):
    emu = Cic(a, window=a.window, console_port=0); res = {'ok': False, 'test': 'accept'}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['boot_to_launch_s'] = emu.boot_s
        res['menu_seen'] = emu.wait_menu(a.menu_wait)
        keys = Keys(SerialSink(emu.write), emu.speed)
        emu.nm_bootstrap(); p0 = emu.shotp('menu'); r0 = sel_row(p0)
        C('HMI menu drawn', res['menu_seen'] and nonblack(p0) > 50000, 'nonblack=%d row=%s' % (nonblack(p0), r0))
        keys.sink('rot', 1)                                       # one knob detent through the serial path
        p1 = settle(emu, 'rot', p0); r1 = sel_row(p1)
        C('rotate +1 moves exactly one row', r0 is not None and r1 is not None and r1 - r0 == 1, 'row %s -> %s, diff %d px' % (r0, r1, pdiff(p0, p1)))
        keys.tap('enter')                                         # knob press -> opens the selected entry
        p2 = settle_big(emu, 'press', p1, 100000); n2 = pdiff(p1, p2)
        C('press opens the Radio entry', n2 > 100000, 'diff %d px' % n2)
        keys.tap('BACK')                                          # hard key BACK (short)
        p3 = settle(emu, 'back', p2, quiet=8, cap=120); n3 = pdiff_hdr(p1, p3)
        C('BACK returns to the menu frame', n3 < 500, 'diff vs pre-press frame %d px outside the status-panel title (%d px in all), row %s' % (n3, pdiff(p1, p3), sel_row(p3)))
        mark = len(emu.out); emu.start_doom(a.doomargs)
        res['doom_started'] = emu.wait_for('DOOM f=100', 240, mark)
        time.sleep(3); pd = emu.shotp('doom'); nd = pdiff(p3, pd)
        C('Doom visible over the running HMI', res['doom_started'] and nd > 100000, 'diff vs HMI frame %d px (Doom colours may be R/B swapped: mainline driver)' % nd)
        keys.press('quit'); time.sleep(0.2); keys.release('quit')
        res['doom_exit'] = emu.wait_for('DOOM exit: BACK', 60, mark)
        pq = settle(emu, 'after', pd, cap=60); nq = pdiff(p3, pq)
        C('BACK hold quits Doom', res['doom_exit'])
        C('HMI menu frame returns', nq < 3000, 'diff vs pre-Doom frame %d px, row %s' % (nq, sel_row(pq)))
        m2 = len(emu.out); emu.typ('/usr/bin/pidin; echo PIDIN-DONE'); emu.wait_for('HmiMain', 150, m2); time.sleep(1)
        t = bytes(emu.out[m2:]).decode('latin1')
        C('HmiMain still alive', 'HmiMain' in t, '')
    finally:
        res['checks'] = [(n, o, e) for n, o, e in chk]; res['ok'] = bool(chk) and all(o for _, o, _ in chk) and len(chk) == 8
        res['speed_ratio'] = round(emu.speed(), 2)
        emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), 8)); return 0 if res['ok'] else 1

def run_boot(a):
    """THE definitive boot test (emu/play-notes/snapshots.md): cold boot from scratch to HMI-ready, check the boot itself, save the
    snapshot every other test of this configuration starts from.  Checks: launched, menu drawn, snapshot saved, health at HMI-ready
    (console + guest timer), input-ready (rotate +1 moves exactly one row), HMI watchdog armed (a heartbeat answered after HMI-ready,
    no watchdog failure, no reset), HmiMain alive."""
    a.snapshot = 'refresh'
    emu = Cic(a, window=a.window, console_port=0); res = {'ok': False, 'test': 'boot', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    try:
        t0 = time.time(); res['launched'] = emu.boot_cic(script=a.script); res['boot_to_launch_s'] = emu.boot_s
        C('cold boot: HMI launched', res['launched'], 'boot to launch %s s' % emu.boot_s)
        res['menu_seen'] = emu.wait_menu(a.menu_wait); keys = Keys(SerialSink(emu.write), emu.speed)
        emu.nm_bootstrap(); res['boot_to_ready_s'] = round(time.time() - t0); p0 = emu.shotp('menu'); r0 = sel_row(p0)
        C('HMI menu drawn', res['menu_seen'] and nonblack(p0) > 50000, 'row %s, %d s to HMI-ready' % (r0, res['boot_to_ready_s']))
        C('snapshot saved', emu.snap.saved, '%s (%s s)' % (emu.snap.saved, getattr(emu.snap, 'save_s', None)))
        h = getattr(emu, 'snap_health', {})
        C('health at HMI-ready: console answers, guest timer runs (sleep 1)', h.get('console_and_timer') and 0.8 < h.get('sleep1_host_s', 0) < 15, str(h))
        keys.sink('rot', 1); p1 = settle(emu, 'rot', p0); r1 = sel_row(p1)
        C('input-ready: rotate +1 moves exactly one row', r0 is not None and r1 == r0 + 1, 'row %s -> %s' % (r0, r1))
        armed = emu.has('Watchdog restart (or first start!)')
        if armed:
            n0 = emu.out.count(b'Processed Heartbeat Response Message', emu._ready_mark); end = time.time() + 75
            while time.time() < end and emu.out.count(b'Processed Heartbeat Response Message', emu._ready_mark) <= n0: time.sleep(1)
        hb = emu.out.count(b'Processed Heartbeat Response Message', emu._ready_mark)
        t = bytes(emu.out[emu._ready_mark:]).decode('latin1')
        C('HMI watchdog armed: heartbeat answered after HMI-ready, no failure, no reset', armed and hb > 0 and 'Watchdog failure ' not in t and 'CIC-IOC-RESET' not in t,
          'armed %s, heartbeats answered %d' % (armed, hb))
        m2 = len(emu.out); emu.typ('/usr/bin/pidin; echo PIDIN-DONE'); emu.wait_for('HmiMain', 150, m2); time.sleep(1)
        C('HmiMain still alive', 'HmiMain' in bytes(emu.out[m2:]).decode('latin1'))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk); emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1

def ovl_match(ppm, path, geo=(0, 0, 720, 360, 256, 0, 960, 480), step=6, tol=40):
    """fraction of sampled pixels of the AA destination rectangle in a CIC screendump that equal (within tol) the newest decoded
    AA frame in the host overlay file put through the car's post-decode chain (emu/aa/carvideo.py, the reference of what QEMU
    0026 shows; non-dark pixels only; 0 unless >= 20 % of the samples are non-dark): proves the picture in the window IS the
    phone's picture"""
    w, h, A = read_ppm(ppm); f = carvideo.frame(path)
    if not f: return 0.0
    car = carvideo.Car(f, geo); dx, dy, dw, dh = geo[4:]; n = ok = tot = 0
    for y in range(dy, min(dy + dh, h), step):
        for x in range(dx, min(dx + dw, w), step):
            r, g, b = car.px(x - dx, y - dy); i = (y * w + x) * 3; tot += 1
            if r + g + b < 90: continue                       # dark frame pixels prove nothing (the empty page is black too)
            n += 1
            if abs(A[i] - r) <= tol and abs(A[i + 1] - g) <= tol and abs(A[i + 2] - b) <= tol: ok += 1
    return ok / n if n >= tot // 5 and n else 0.0

# CD/Multimedia (opens the last source, Music collection) -> pad left = the source list (CD/DVD, Music collection, AUX front,
# Android Auto, Tone) -> rotate 2 to "Android Auto" -> open its page (Connect, Disconnect, ...); run_aa then presses Connect
AA_ENTRY = 'enter w20 left w8 rot+2 w2 s:list enter w12 s:aapage'
AA_FAIL = ('cicaalive not installed.', 'Error; resources released.', 'Timeout', 'CIC not responding', 'Cannot communicate',
           'not compatible', 'services missing', 'Unexpected', 'busy with another', 'refused', 'Could not')
AA_BOX = (256, 0, 1216, 480)           # AA picture on the 1280x480 panel (Normal mode, AAP_GEOM_NORMAL)
AA_RAIL = (256, 120, 352, 480)         # AA's left app rail (stream 0,90..72,360 scaled 4:3)
def qemu_slot(limit=4, cap=2700):
    """wait while >= limit qemu-system-sh4 run machine-wide (other agents / the user may be running one)"""
    w = 0
    while int(subprocess.run('pgrep -x qemu-system-sh4 | wc -l', shell=True, capture_output=True, text=True).stdout.strip() or 0) >= limit:
        if w == 0: print('waiting for a QEMU slot (>= %d qemu-system-sh4 running)' % limit, flush=True)
        if w >= cap: return False
        time.sleep(20); w += 20
    return True

def run_aa(a):
    """--aa --test aa: AA display flow, picture inside the CIC window (SM501 host overlay), Connect->first-frame latency, iDrive input
    through the cic-play key path, decoder crash recovery, MENU back to the menu, phone disconnect ends the session cleanly"""
    if not qemu_slot(): print('QEMU-BUSY'); return 3
    w = 0                             # the phone takes one AA session: wait while another relay (e.g. the user's cic-play --aa) holds one
    def phone_busy():
        t = subprocess.run(['lsof', '-nP', '-iTCP:%d' % a.aa_phone_port, '-sTCP:ESTABLISHED'], capture_output=True, text=True).stdout
        return any(l.startswith('Python') and '->127.0.0.1:%d' % a.aa_phone_port in l for l in t.splitlines())
    while phone_busy():
        if w == 0: print('waiting: another AA relay (cic-play --aa) has a session with the phone', flush=True)
        if w >= 2700: print('PHONE-BUSY'); return 3
        time.sleep(20); w += 20
    aah = AaHost(a, record=True); emu = Cic(a, window=a.window, console_port=a.console_port if a.window else 0)
    res = {'ok': False, 'test': 'aa', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    def save(name, text): open(os.path.join(a.out, 'aa-cic-%s-%s.txt' % (a.tag, name)), 'w').write(text); return text
    def plog(): return emu.gsh('cat /mnt/hbdebug/aap/logs/plugin.log', 60)
    def nav(seq, tag):
        """key sequence through the cic-play key path: rot+N / rot-N, enter, BACK, MENU, CD, up/down/left/right, wN (wait N s),
        s:NAME (CIC screenshot)"""
        for i, c in enumerate(seq.replace(',', ' ').split()):
            if c.startswith('rot'):
                n = int(c[3:]); [keys.sink('rot', 1 if n > 0 else 0) or time.sleep(0.4) for _ in range(abs(n))]; time.sleep(2)
            elif c.startswith('w') and c[1:].replace('.', '').isdigit(): time.sleep(float(c[1:]))
            elif c.startswith('s:'): emu.shotp('%s-%s' % (tag, c[2:]))
            else: keys.tap(c); time.sleep(2)
    def keyshot(name, ref, act, wait):
        act(); time.sleep(wait); p = emu.shotp('aa-' + name)
        return p, (rdiff(ref, p, AA_BOX) if ref and p else -1), (rdiff(ref, p, AA_RAIL) if ref and p else -1)
    try:
        res['launched'] = emu.boot_cic(script=a.script); res['boot_to_launch_s'] = emu.boot_s
        res['menu_seen'] = emu.wait_menu(a.menu_wait)
        keys = Keys(SerialSink(emu.write), emu.speed)
        emu.nm_bootstrap(); pm0 = emu.shotp('menu'); row0 = sel_row(pm0)
        if a.nav: nav(a.nav, 'nav')
        # ---- Connect -> first frame in the CIC window ----
        if a.aa_start == 'auto':      # the page's Autoconnect button: the plugin's aux thread presses Connect itself within ~2 s
            for _ in range(5): keys.sink('rot', 1); time.sleep(0.5)
            time.sleep(2)
        pg = emu.shotp('aa-page'); t_conn = time.time(); keys.tap('enter'); t_win = None; txt = ''; last_log = 0
        while time.time() - t_conn < a.aa_wait and emu.q.poll() is None:
            time.sleep(0.3); p = emu.shotp('aa-wait')
            if t_win is None and p and ovl_match(p, aah.ovl, step=16) > 0.6:
                t_win = time.time(); shutil.copy(p, p.replace('aa-wait', 'aa-first'))
            if time.time() - last_log > 15 or t_win:
                last_log = time.time(); txt = plog()
                if t_win and 'Player started.' in txt: break
                if 'AA video -> start display' in txt and any(f in txt.split('AA video -> start display', 1)[1] for f in AA_FAIL): break
            try: rl = open(aah.relay_log).read()
            except OSError: rl = ''
            if 'phone->guest 0 B' in rl:                    # the phone accepted but never answered the VERSION_REQUEST (libcicaa gives up after 5 s)
                print('PHONE-NOT-ANSWERING: the head unit server took the connection but sent nothing (twice). On the phone: Android Auto '
                      'settings -> menu -> Stop head unit server, then Start head unit server; on the Mac: adb forward tcp:5277 tcp:5277', flush=True)
                res['phone'] = 'not answering'; C('phone answers (AA session starts)', False); return 1
        save('plugin-flow', txt); res['flow_s'] = round(time.time() - t_conn)
        t_ss, t_rx, t_dec = aah.log_t('session start', True), aah.log_t('first frame received'), aah.log_t('first frame decoded')
        lat = res['latency_s'] = {k: (round(v - t_conn, 2) if v else None) for k, v in
                                  (('phone_session_start', t_ss), ('first_frame_received', t_rx), ('first_frame_decoded', t_dec), ('picture_in_window', t_win))}
        print('INFO latency after Connect: %s' % lat, flush=True)
        C('AA session delivers video (libcicaa ring has SPS/PPS)', 'AA video -> start display' in txt)
        C('display flow reaches "Player started."', 'Player started.' in txt, 'last lines: ' + ' | '.join(txt.strip().splitlines()[-4:]))
        time.sleep(a.aa_settle); n0 = aah.nframes(); time.sleep(5); n1 = aah.nframes()
        C('video decoded on the host (overlay frames advance)', n1 > n0, 'frames %d -> %d in 5 s' % (n0, n1))
        p0 = emu.shotp('aa'); m0 = ovl_match(p0, aah.ovl)
        C('AA picture inside the CIC window (AA page area = the decoded phone frame)', t_win is not None and m0 > 0.6,
          'match %.2f of sampled pixels, changed vs the page before Connect %d px' % (m0, rdiff(pg, p0, AA_BOX)))
        # ---- iDrive -> phone, seen in the CIC window ----
        steps = [('rotl', lambda: keys.sink('rot', 0)), ('rotr', lambda: keys.sink('rot', 1)), ('press', lambda: keys.tap('enter')),
                 ('padright', lambda: keys.tap('right')), ('back', lambda: keys.tap('BACK')),
                 ('gridrot', lambda: keys.sink('rot', 1)), ('backhold', lambda: keys.hold('BACK', 1.0))]
        fr = {'pre': p0}; prev = p0; d = {}
        for name, act in steps:
            p, dd, dr = keyshot(name, prev, act, a.key_wait); fr[name] = p; d[name] = (dd, dr); prev = p
        res['aa_diffs'] = d
        txt = save('plugin-keys', plog())
        keyl = [l for l in txt.splitlines() if l.startswith('KEY ')]
        C('iDrive keys reach the plugin (KEY lines)', any(l.startswith('KEY 13') or l.startswith('KEY 14') for l in keyl) and any(l.startswith('KEY 8') for l in keyl),
          ' | '.join(keyl[-12:]))
        C('rotate moves the AA focus in the CIC window (rail changes, ccw then cw)', d['rotl'][1] > a.min_rail and d['rotr'][1] > a.min_rail,
          'rail diff ccw %d px, cw %d px' % (d['rotl'][1], d['rotr'][1]))
        C('press opens the focused item (AA picture changes in the CIC window)', d['press'][0] > a.min_px, 'diff %d px' % d['press'][0])
        print('INFO pad right %d px, BACK %d px, rotate in the grid %d px, BACK held %d px (window AA area)' % (
            d['padright'][0], d['back'][0], d['gridrot'][0], d['backhold'][0]), flush=True)
        # ---- host decoder dies mid-session: vidsink restarts it, the picture comes back, the guest never notices ----
        pid = None
        for l in open(aah.vlog):
            if 'decoder pid' in l: pid = int(l.split('decoder pid')[1].split()[0])
        if pid: os.kill(pid, 9)
        k0 = aah.nframes(); time.sleep(12); k1 = aah.nframes(); pk = emu.shotp('aa-afterkill'); mk = ovl_match(pk, aah.ovl)
        C('decoder killed: restarted, picture back in the window', pid and k1 > k0 and mk > 0.6, 'frames %d -> %d, match %.2f' % (k0, k1, mk))
        # ---- MENU while the session runs: the CIC menu covers the picture ----
        # (compared below the header band and left of the status panel: the HMI alternates "Main menu" and the clock in the header by itself, and the panel shows the current source)
        keys.tap('MENU'); pmn = settle(emu, 'aa-menu', pk, quiet=4, cap=60); dmn = rdiff(pm0, pmn, (0, 60, 840, 480), 0); omn = ovl_match(pmn, aah.ovl)
        C('MENU: CIC main menu shown over the running session (picture hidden)', dmn < 200 and sel_row(pmn) == row0,
          'diff vs the menu before AA %d px (menu area), row %s (info: AA picture match %.2f, grey areas match by chance)' % (dmn, sel_row(pmn), omn))
        # ---- phone disconnect (USB unplug) ends the session; the HMI is normal afterwards ----
        t_dc = time.time(); aah.disconnect_phone(); end = ''
        while time.time() - t_dc < 120:
            time.sleep(10); end = plog()
            if 'cicaalive exit status' in end.split('Player started.')[-1]: break
        save('plugin-end', end); tail = end.split('Player started.')[-1]
        C('disconnect: plugin stops the display and reaps cicaalive', 'cicaalive exit status' in tail, ' | '.join(tail.strip().splitlines()[-6:]))
        t = save('pidin', emu.gsh('/usr/bin/pidin -p HmiMain; /usr/bin/pidin -p cicaalive', 60))
        C('disconnect: cicaalive gone, HmiMain alive', 'HmiMain' in t and 'cicaalive' not in t.split('HmiMain', 1)[-1].split('\n', 1)[-1])
        keys.tap('MENU'); pe = settle(emu, 'aa-end-menu', pmn, quiet=4, cap=60); de = rdiff(pm0, pe, (0, 60, 840, 480), 0)
        C('after the session: MENU shows the normal menu frame', de < 200 and sel_row(pe) == row0, 'diff %d px, row %s' % (de, sel_row(pe)))
        keys.sink('rot', 1); pr = settle(emu, 'aa-end-rot', pe); r1 = sel_row(pr)
        C('after the session: the menu still takes the iDrive (rotate +1 moves one row)', row0 is not None and r1 == row0 + 1, 'row %s -> %s' % (row0, r1))
        save('cicaa', emu.gsh('cat /mnt/hbdebug/aap/logs/cicaa.log', 120))
        save('otf', emu.gsh('cat /dev/shmem/otf.log', 600))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
        res['frames_total'] = aah.nframes(); emu.stop(); aah.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1

# ---- HMI fidelity tests (emu/m4-notes/hmi-fidelity.md) ----
def garbage(p):
    """pixels in colours the CIC HMI never draws: saturated yellow (the old blit-path / byte-order symptom) and saturated blue (the
    VRAM-exhaustion symptom, emu/m4-notes/hmi-fidelity.md); every ResDB.colors entry has blue <= 0xdc and is far from both"""
    w, h, A = read_ppm(p); n = 0
    for i in range(0, len(A), 3):
        r, g, b = A[i], A[i + 1], A[i + 2]
        if (r > 200 and g > 200 and b < 60) or (b > 200 and r < 60 and g < 60): n += 1
    return n
def drv_log_vram(emu):
    t = emu.gsh('cat /dev/shmem/qsm501.log', 300)
    tops = [int(x) for x in re.findall(r'top=(\d+)', t)]
    return t.count('out of vram'), max(tops) if tops else -1, t.count('alloc_surface:'), t.count('free_surface')
def boot_ready(emu, a, res):
    res['launched'] = emu.boot_cic(script=a.script); res['boot_to_launch_s'] = emu.boot_s
    res['menu_seen'] = emu.wait_menu(a.menu_wait); keys = Keys(SerialSink(emu.write), emu.speed)
    emu.nm_bootstrap(); return keys

def run_nav(a):
    """Navigation (no map data, as decided): the start screen must draw cleanly and leave the renderer intact.  Opens it from the main
    menu (rotate to row 3, press), polls frames while it opens, BACK, and repeats; the menu frame after every BACK must be identical."""
    emu = Cic(a, window=a.window, console_port=0); res = {'ok': False, 'test': 'nav', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    try:
        keys = boot_ready(emu, a, res); p0 = emu.shotp('menu'); r0 = sel_row(p0)
        C('HMI menu drawn', res['menu_seen'] and nonblack(p0) > 50000, 'row=%s' % r0)
        keys.sink('rot', 1); time.sleep(0.4); keys.sink('rot', 1); time.sleep(0.4); keys.sink('rot', 1)
        pr = settle(emu, 'navrow', p0); C('rotate to Navigation', sel_row(pr) == 3, 'row %s' % sel_row(pr))
        ref = None; worst = 0; ws = ''
        for k in range(a.nav_rounds):
            keys.tap('enter'); t0 = time.time(); last = pr
            while time.time() - t0 < a.nav_wait:                # every frame while Navigation opens and runs
                time.sleep(1); f = emu.shotp('nav%d_t' % k)
                if f:
                    g = garbage(f)
                    if g > worst: worst = g; ws = 'round %d t=%.0fs' % (k, time.time() - t0); shutil.copy(f, f.replace('_t.ppm', '_worst.ppm'))
                    last = f
            pn = emu.shotp('nav%d' % k); dn = pdiff(pr, pn)
            C('round %d: Navigation screen open' % k, dn > 100000, 'diff vs menu %d px' % dn)
            keys.tap('BACK'); pb = settle(emu, 'back%d' % k, pn, quiet=6, cap=120)
            if ref is None: ref = pb
            else:
                db = pdiff(ref, pb); C('round %d: menu frame after BACK identical to round 0' % k, db == 0, 'diff %d px, row %s' % (db, sel_row(pb)))
            C('round %d: menu after BACK clean' % k, garbage(pb) == 0 and sel_row(pb) == 3, 'garbage %d px, row %s' % (garbage(pb), sel_row(pb)))
        C('no garbage-colour frame while Navigation is open', worst == 0, 'max %d px %s' % (worst, ws))
        oov, top, na, nf = drv_log_vram(emu)
        C('driver: no "out of vram"', oov == 0, 'VRAM top %d of %d, %d allocs / %d frees' % (top, 0x2000000, na, nf))
        m2 = len(emu.out); emu.typ('/usr/bin/pidin; echo PIDIN-DONE'); emu.wait_for('HmiMain', 150, m2); time.sleep(1)
        C('HmiMain still alive', 'HmiMain' in bytes(emu.out[m2:]).decode('latin1'))
    finally:
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk); emu.stop()
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1

def bar_end(p, y=141):
    """right end of the filled part of the Control display > Brightness slider (x; centre = 561, 8 px per detent)"""
    w, h, A = read_ppm(p); xs = [x for x in range(470, 650) if sum(A[(y * w + x) * 3:(y * w + x) * 3 + 3]) > 330]
    return max(xs) if xs else None
def open_brightness(emu, keys, p0):
    """main menu (CD/Multimedia selected) -> Settings (row 7) -> Control display -> Brightness slider shown"""
    for _ in range(7): keys.sink('rot', 1); time.sleep(0.4)
    p = settle(emu, 'setrow', p0); keys.tap('enter'); p = settle_big(emu, 'settings', p, 50000)
    keys.tap('enter'); return settle_big(emu, 'ctrldisp', p, 20000)
def run_settings(a):
    """Settings > Control display > Brightness: +3 detents must stick within the session (re-open shows it), be saved on the host
    (state file), and be shown again after a restart.  Two boots; the state file starts empty."""
    res = {'ok': False, 'test': 'settings', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    a.state = os.path.join(a.out, 'cic-%s-state.txt' % a.tag)
    if os.path.exists(a.state): os.remove(a.state)
    tag = a.tag
    try:
        a.tag = tag + 'a'; emu = Cic(a, window=a.window, console_port=0)
        try:
            keys = boot_ready(emu, a, res); p0 = emu.shotp('menu')
            p1 = open_brightness(emu, keys, p0); b0 = bar_end(p1)
            C('Brightness slider shown', b0 is not None, 'bar end x=%s' % b0)
            keys.tap('enter'); time.sleep(2)
            for _ in range(3): keys.sink('rot', 1); time.sleep(0.5)
            time.sleep(2); keys.tap('enter'); p2 = settle(emu, 'bright', p1, quiet=5); b1 = bar_end(p2)
            C('value kept after confirming (+3 detents)', b0 is not None and b1 == b0 + 24, 'bar end %s -> %s' % (b0, b1))
            keys.tap('BACK'); p3 = settle(emu, 'setback', p2); keys.tap('enter'); p4 = settle_big(emu, 'reopen', p3, 20000); b2 = bar_end(p4)
            C('value shown again after re-opening the page', b2 == b1, 'bar end %s' % b2)
            st = open(a.state).read() if os.path.exists(a.state) else ''
            C('saved on the host', 'stat 6F 01 4F0 24' in st, st.strip().splitlines()[-1] if st.strip() else '(no state file)')
        finally: emu.stop()
        a.tag = tag + 'b'; emu = Cic(a, window=a.window, console_port=0)
        try:
            keys = boot_ready(emu, a, res); p0 = emu.shotp('menu')
            p5 = open_brightness(emu, keys, p0); b3 = bar_end(p5)
            C('after restart: saved value shown', b0 is not None and b3 == b0 + 24, 'bar end %s (first boot default %s)' % (b3, b0))
            m2 = len(emu.out); emu.typ('/usr/bin/pidin; echo PIDIN-DONE'); emu.wait_for('HmiMain', 150, m2); time.sleep(1)
            C('HmiMain still alive', 'HmiMain' in bytes(emu.out[m2:]).decode('latin1'))
        finally: emu.stop()
    finally:
        a.tag = tag; res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1

def opt_row(p):
    """Options panel row with the orange selection frame (rows 58 px apart, row 0 'Split screen' at y=71), None if none"""
    w, h, A = read_ppm(p)
    for y in range(h):
        n = 0
        for x in range(470, min(w, 1230)):
            i = (y * w + x) * 3
            if A[i] > 200 and 30 < A[i + 1] < 110 and A[i + 2] < 60: n += 1
        if n > 300: return (y - 71) // 58 if (y - 71) % 58 < 4 else None
    return None
def display_off(emu, keys, name):
    """from the Telephone page: pad right twice (Options panel), select row 1 'Switch off control display', press; returns the shot.
    Fixed waits, not settle(): the Telephone page's 'Please wait' spinner never stops animating."""
    keys.tap('right'); time.sleep(2); keys.tap('right'); time.sleep(5); p = emu.shotp(name + 'opt')
    for _ in range(4):
        r = opt_row(p)
        if r == 1 or r is None: break
        keys.sink('rot', 1 if r < 1 else 0); time.sleep(3); p = emu.shotp(name + 'opt')
    print('options panel row %s' % opt_row(p), flush=True)
    keys.tap('enter'); time.sleep(6); return emu.shotp(name), opt_row(p)
def run_displayoff(a):
    """'Switch off control display' (emu/m4-notes/display-off.md): HmiMain shows its black window and Sets D1.02 UserMonitorControl 0x432
    = 0; the Status from the PowerState device (fake-mtp sset rule standing in for CicHighEceUsaRoot) disables the screen; a press /
    hard key Sets it back to 1 and the Status re-enables it.  Rotate is not a wake key in HmiMain (keycode table at 0x0821d86c)."""
    emu = Cic(a, window=a.window, console_port=0); res = {'ok': False, 'test': 'displayoff', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''): chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    try:
        keys = boot_ready(emu, a, res); p0 = emu.shotp('menu')
        C('HMI menu drawn', res['menu_seen'] and nonblack(p0) > 50000)
        keys.tap('TEL'); time.sleep(15); pt = emu.shotp('tel')
        poff, r = display_off(emu, keys, 'off1'); n = nonblack(poff)
        C('Options panel: Switch off control display selected', r == 1, 'row %s' % r)
        C('display off: screen black', n == 0, '%d non-black px' % n)
        keys.sink('rot', 1); time.sleep(5); n = nonblack(emu.shotp('rot'))
        C('rotate does not wake it (HmiMain wake-key table)', n == 0, '%d non-black px' % n)
        keys.tap('enter'); time.sleep(6); pw = emu.shotp('wake1'); d = pdiff_hdr(pt, pw)
        C('press wakes it: Telephone page back', nonblack(pw) > 50000 and 0 <= d < 5000, '%d non-black px, %d px from the page before' % (nonblack(pw), d))
        poff2, r = display_off(emu, keys, 'off2'); n = nonblack(poff2)
        C('display off again: screen black', r == 1 and n == 0, 'row %s, %d non-black px' % (r, n))
        keys.tap('MENU'); pm = settle(emu, 'wake2', poff2, quiet=5); r0 = sel_row(pm)
        C('MENU wakes it to the main menu', nonblack(pm) > 50000 and r0 is not None, 'row %s' % r0)
        keys.sink('rot', 1); pr = settle(emu, 'rot2', pm); r1 = sel_row(pr)
        C('menu takes the knob after the wake', r0 is not None and r1 == r0 + 1, 'row %s -> %s' % (r0, r1))
        log = emu.gsh('cat /dev/shmem/mtp.log', 300)
        sets = re.findall(r'MTP in .*fb=D1 inst=02 fkt=0432 op=0 .*payload\[1\]=(\w\w)', log)
        sts = log.count('rule set: D1.02 fkt 432')
        C('UserMonitorControl 0x432 Set 0/1 each answered with its Status', sets == ['00', '01', '00', '01'] and sts == 4, 'Sets %s, Status answers %d' % (sets, sts))
    finally:
        emu.stop(); res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
    print(json.dumps(res, indent=1)); print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1

def _mirrortest():
    """emu/mirror/mirrortest.py: --test mirror (shadow-mode replay acceptance)"""
    sp = importlib.util.spec_from_file_location('mirrortest', os.path.join(paths.EMU_MIRROR, 'mirrortest.py'))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

def _naaconf():
    """emu/naa/naaconf.py: native AA settings file (naa.conf) staging and log pull"""
    if 'naaconf' not in sys.modules:
        sp = importlib.util.spec_from_file_location('naaconf', os.path.join(paths.EMU_NAA, 'naaconf.py'))
        m = importlib.util.module_from_spec(sp); sys.modules['naaconf'] = m; sp.loader.exec_module(m)
    return sys.modules['naaconf']
def _naa_stage(emu):
    nc = _naaconf(); lines = nc.lines_for(emu.a)
    if lines is None: return
    conf = getattr(emu.a, 'naa_conf', '')
    for c in nc.stage_cmds(lines, ('--naa-conf %s' % os.path.basename(conf)) if conf else 'options'): emu._typ_fast(c)
    time.sleep(0.3)
def _naa_pull_logs(a, emu):
    """--naa run ends: /mnt/hbuser/naa/logs/* (written while naa.conf has logging = on) -> <out>/naa-logs-<tag>/"""
    if not getattr(a, 'naa', False) or emu.q.poll() is not None: return
    try:
        got = _naaconf().pull_logs(emu, os.path.join(a.out, 'naa-logs-%s' % a.tag))
        if got: print('native AA logs copied to the Mac: %s' % ', '.join(got), flush=True)
    except Exception as e: print('native AA log pull failed: %s' % e, flush=True)

def _naatest():
    """emu/naa/naatest.py: --test naa / aacpu (native Android Auto, emu/naa-notes/native-aa-design.md)"""
    sp = importlib.util.spec_from_file_location('naatest', os.path.join(paths.EMU_NAA, 'naatest.py'))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m

def main():
    import signal; signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))   # kill/pkill: still run the finally blocks (QEMU, relay, sink)
    ap = argparse.ArgumentParser(description=__doc__.split('KEYS')[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog='KEYS' + __doc__.split('KEYS', 1)[1])
    ap.add_argument('--ifs', default=paths.image('cic.ifs'))
    ap.add_argument('--qemu', default=paths.QEMU_BIN)
    ap.add_argument('--snapshot', choices=['auto', 'off', 'refresh'], default='auto',
                    help='boot snapshots (emu/play-notes/snapshots.md): auto = start from the snapshot of this configuration when one is valid '
                         '(else cold boot and save one); off = always cold boot; refresh = cold boot and save the snapshot again')
    ap.add_argument('--test', choices=['boot', 'accept', 'aa', 'nav', 'settings', 'displayoff', 'naa', 'naaroute', 'naaconf', 'naaui', 'aacpu', 'mirror'], default='')
    ap.add_argument('--mirror', default='', help='shadow mode (emu/mirror-notes/mirror.md): "car" = live READ-ONLY tap on the car over ssh '
                    '(emu/mirror-notes/live-runbook.md), or comma-separated recorded sources (session file, :7331 log, p_ch4 dump; see emu/mirror/mirror.py)')
    ap.add_argument('--mirror-port', type=int, default=15302); ap.add_argument('--mirror-out', default='')
    ap.add_argument('--mirror-knob', choices=['most', 'ch4'], default='most', help='--mirror: controller events from the :7331 trace (default) or decoded from ch4')
    ap.add_argument('--mirror-speed', type=float, default=1.0); ap.add_argument('--mirror-seconds', type=int, default=900, help='--mirror car: tap lifetime on the car')
    ap.add_argument('--mirror-trace', choices=['car', 'mac', 'off'], default='car', help='--mirror car: read :7331 on the car (p_mirror -t), from the Mac, or not')
    ap.add_argument('--unit', dest='unit_name', default='car', help='persistent emulated car to run (default: car; see UNITS)')
    ap.add_argument('--profile', default=paths.DEFAULT_PROFILE, help='profile of a NEW unit (firmware/profiles/)')
    ap.add_argument('--fresh', action='store_true', help='wipe the unit first: factory state (flash = the profile\'s images, factory HDD)')
    ap.add_argument('--ephemeral', action='store_true', help='throwaway unit, deleted at exit (the default of every --test)')
    ap.add_argument('--netdelay', type=int, default=45, help='s after the HMI launch until en0/inetd come up (car: ~24 s after HMIReady)')
    ap.add_argument('--nav-rounds', type=int, default=4); ap.add_argument('--nav-wait', type=int, default=25)
    ap.add_argument('--tag', default='C1'); ap.add_argument('--out', default='', help='output directory of this run (default: var/runs/<test>/)')
    ap.add_argument('--headless', action='store_true', help='no QEMU window (script debugging only)')
    ap.add_argument('--window', action='store_true', help='--test: also show the QEMU window')
    ap.add_argument('--console-port', type=int, default=0, help='guest serial console bridge (default: the unit\'s slot port, else 4444)'); ap.add_argument('--doomargs', default='')
    ap.add_argument('--menu-wait', type=int, default=240)
    ap.add_argument('--hmi-wd', choices=['car', 'off'], default='car', help='HMI watchdog model (fake-mtp -W, emu/m4-notes/watchdog-model.md): car = a hung or dead HmiMain resets the emulated unit as on the car; off = no model (HMI death = black screen)')
    ap.add_argument('--no-hmi-watchdog', action='store_true', help='model /mnt/HBpersistence/NO_HMI_WATCHDOG present (absent on this car): the reset is logged as ignored')
    ap.add_argument('--wd-tick', type=int, default=30000, help='MTP heartbeat watchdog period in ms (car: 30000)')
    ap.add_argument('--wd-grace', type=int, default=60000, help='CMtpStateFSM WDTimer in ms (car: 60000)')
    ap.add_argument('--aa', action='store_true', help='Android Auto image + host pipes (see above)')
    ap.add_argument('--reg-extra', default='', help='extra FBlock.inst pairs for the nm_bootstrap CentralRegistry, e.g. 03.00,D8.01')
    ap.add_argument('--aa-auto', action='store_true', help='--aa: AAPlugin autoconnect on (session + video start by themselves, but HmiMain refuses to open the AA page from the main menu, so iDrive keys do not reach AA)')
    ap.add_argument('--aa-ports', default='15288,15289', help='--aa: host ports of the phone relay and the video sink')
    ap.add_argument('--aa-phone-port', type=int, default=5277)
    ap.add_argument('--aa-wait', type=int, default=420, help='--test aa: seconds to wait for "Player started."')
    ap.add_argument('--aa-start', choices=['connect', 'auto'], default='connect', help='--test aa: start AA with the page\'s Connect or Autoconnect button')
    ap.add_argument('--aa-settle', type=int, default=10); ap.add_argument('--key-wait', type=float, default=6.0)
    ap.add_argument('--min-px', type=int, default=5000, help='--test aa: AA picture change threshold for press (pixels of the AA area in the CIC window)')
    ap.add_argument('--min-rail', type=int, default=300, help='--test aa: change threshold in the AA app rail for rotate')
    ap.add_argument('--nav', default=AA_ENTRY, help='--test aa: key sequence after the HMI is up (see run_aa nav()); default: open AA as on the car')
    ap.add_argument('--naa', action='store_true', help='NATIVE Android Auto (emu/naa-notes/native-aa-design.md): image var/images/cic-naa.ifs '
                    '(emulator/image/mkimg-naa.sh), NAA shim in HmiMain + naad daemon; same host pipes as --aa; entry as --aa, then Open')
    ap.add_argument('--naa-conf', default='', help='--naa: host naa.conf (emu/naa/naa.conf documents every key) put on the unit as /mnt/hbuser/naa/naa.conf '
                    'before boot (the image default + its lines, which win).  Without it the unit keeps its own naa.conf (or gets the default)')
    ap.add_argument('--naa-mode', choices=['normal', 'centred', 'left', 'right', 'stretched', 'full', 'native'], default=None,
                    help='--naa: shorthand for the naa.conf line "screen = MODE" (after the --naa-conf lines)')
    ap.add_argument('--naa-entry', default='enter w20 left w8 rot+2 w2 s:list enter w12 s:naapage', help='--test naa: key sequence to the NAA page')
    a = ap.parse_args()
    a.out = os.path.abspath(a.out) if a.out else paths.run_dir(a.test or 'play'); os.makedirs(a.out, exist_ok=True)
    if a.test in ('naa', 'naaroute', 'naaconf', 'naaui'): a.naa = True
    if a.naa_conf:
        if not os.path.isfile(a.naa_conf): raise SystemExit('--naa-conf %s: no such file' % a.naa_conf)
        a.naa_conf = os.path.abspath(a.naa_conf)
    if a.naa:                       # (separate from --aa: own image/script, no AAPlugin, no MOST video-route rules)
        if a.test == 'naa' and a.aa_ports == ap.get_default('aa_ports'): a.aa_ports = '15296,15297'   # tests never share the manual ports
        if a.test in ('naaroute', 'naaconf', 'naaui') and a.aa_ports == ap.get_default('aa_ports'): a.aa_ports = '15292,15293'
        if a.ifs == ap.get_default('ifs'): a.ifs = paths.image('cic-naa.ifs')
    if a.test == 'aacpu' and a.aa_ports == ap.get_default('aa_ports'): a.aa_ports = '15294,15295'
    if a.test == 'aa' and a.aa_ports == ap.get_default('aa_ports'): a.aa_ports = '15298,15299'   # tests never share the manual ports
    a.aa_ports = [int(x) for x in a.aa_ports.split(',')]; a.script = 'cic.sh'
    a.reg_extra = [tuple(int(v, 16) for v in x.split('.')) for x in a.reg_extra.split(',') if x]
    if a.naa: a.script = 'cic-naa.sh'
    if a.aa or a.test in ('aa', 'aacpu'):
        a.aa = True; a.script = 'cic-aa.sh'
        if a.ifs == ap.get_default('ifs'): a.ifs = paths.image('cic-aa.ifs')
    if a.mirror or a.test == 'mirror':
        if a.aa or a.naa: raise SystemExit('--mirror is not combined with --aa/--naa')
        if a.ifs == ap.get_default('ifs'): a.ifs = paths.image('cic-mirror.ifs')
    a.ifs = os.path.abspath(a.ifs); a.qemu = os.path.abspath(a.qemu); a.state = None; a.unit = None
    if a.test and a.unit_name == 'car': a.ephemeral = True          # tests never touch the user's unit
    with open(a.ifs, 'rb') as f: unit_img = b'unit-boot.sh' in f.read()
    if unit_img: a.unit = cicunit.Unit(a.unit_name, prof=a.profile, fresh=a.fresh, ephemeral=a.ephemeral)
    rc = 1
    try:
        if a.unit:
            ports = a.unit.start()
            if a.test not in ('boot', 'accept', 'nav', 'displayoff', 'aa', 'naa', 'naaroute', 'naaconf', 'naaui', 'aacpu'): a.state = a.unit.state   # settings state lives in the unit
            if not a.unit.meta['factory_done'] and not os.path.exists(a.unit.seed): a.unit.build_seed()
            a.qextra = list(getattr(a, 'qextra', [])) + a.unit.qemu_args(factory=not a.unit.meta['factory_done'])
            if a.script == 'cic.sh': a.script = 'unit-boot.sh'
            a.console_port = a.console_port or ports['console']
            print(a.unit.banner(), flush=True)
        else:
            a.console_port = a.console_port or 4444
            print('[cic-play] image %s has no unit bring-up (etc/unit-boot.sh): no network, no persistent disks' % os.path.basename(a.ifs), flush=True)
        rc = _dispatch(a)
    finally:
        if a.unit: a.unit.stop('\n'.join(bytes(e.out).decode('latin1') for e in getattr(a, '_emus', [])))
    sys.exit(rc)

def _dispatch(a):
    tests = {'boot': run_boot, 'aa': run_aa, 'accept': run_accept, 'nav': run_nav, 'settings': run_settings, 'displayoff': run_displayoff,
             'naa': lambda a: _naatest().run_naa(a, globals()), 'naaroute': lambda a: _naatest().run_naaroute(a, globals()), 'aacpu': lambda a: _naatest().run_aacpu(a, globals()),
             'naaconf': lambda a: _naatest().run_naaconf(a, globals()), 'naaui': lambda a: _naatest().run_naaui(a, globals()),
             'mirror': lambda a: _mirrortest().run_mirror(a, globals())}
    return tests[a.test](a) if a.test else run_manual(a)
main()
