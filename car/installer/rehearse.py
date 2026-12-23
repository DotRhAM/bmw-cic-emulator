#!/usr/bin/env python3
"""Installer rehearsal on an emulated car unit, exactly as on the car (car/installer/README.md, docs/research/INSTALLER-WORKLOG.md).
EMULATOR ONLY: every connection goes to 127.0.0.1 forwards of the unit; the car is never on 127.0.0.1.

  rehearse.py full [--tag R1] [--out DIR]    three emulator sessions of one fresh unit, each with its own guard report.  Everything the user
     does on the car is done with the user's own commands, `cic car ... --target emu:<unit>`:
     1. base install: `cic run --headless rehearse-R1 --fresh` -> `cic car install --dry-run` writes nothing -> `cic car install aa` is refused
        (no platform) -> `cic car install`, G2 not confirmed: nothing changed -> fault runs of install.sh in a telnet shell: no backup receipt / a
        receipt that does not match the live tree: refused before any window -> a telnet session dropped inside the G2 window ->
        `cic car install`, G2 and POWER typed (the one G2 window; the platform + the status app only) -> again: nothing to do -> reboot
        (`cic ctl reset`) -> sshd -> the status app declared, its settings published -> ssh from the Mac -> verify.sh -> QUIT
     2. no flash: start the same unit again -> ssh -> changed platform files on the hard disk are put back by `cic car install` -> an app built
        for another shared-memory layout is refused -> `cic car install aa` -> the app is declared, Opens from the HMI (iDrive keys), its settings
        page changes naa.conf -> kill -9 naad -> the supervisor runs its restore hooks (capture state as before) -> `cic car uninstall aa` ->
        QUIT; guard report: no flash window at all
     3. base uninstall: uninstall.sh refuses while the Mac's backup is one from before the install (fault run), then `cic car uninstall` (a fresh
        backup first) -> reboot -> Plugins tree = never installed, no platform process, telnet -> QUIT
Drives the emulator only through its public interfaces: the `cic run` process, the control socket (cic.control.Client), the forwarded
ftp/telnet/ssh ports from the unit's target.env, `cic car`.  The unit is deleted at the end.  <tag>.json carries the installer id: `cic car
install` on the car asks for a passed rehearsal of the same id (P4).
Results: <out>/<tag>.json + <tag>-*.txt (default out: var/runs/installer).
"""
import os, re, sys, time, json, socket, subprocess, argparse, signal
HERE = os.path.dirname(os.path.abspath(__file__))
_d = HERE
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
sys.path.insert(0, paths.CAR_TOOLS)
import cictarget
sys.path.insert(0, paths.CAR_PLATFORM)
import apppkg
from cic import control, unit as cicunit
from cic.qemu import wait_for_slot
PY = sys.executable
STAGE = '/mnt/hbuser/cicapps-stage'

class Rehearsal:
    def __init__(s, a):
        s.a = a; s.tag = a.tag; s.unit = 'rehearse-' + a.tag; s.chk = []; s.out = os.path.abspath(a.out) if a.out else os.path.join(paths.RUNS, 'installer'); os.makedirs(s.out, exist_ok=True)
        s.p = None; s.iid = None; s.log = open(os.path.join(s.out, '%s-log.txt' % s.tag), 'a'); s.udir = os.path.join(cicunit.UNITS, s.unit)
        os.environ['CIC_TARGET'] = 'emu:' + s.unit
    def P(s, *x):
        m = ' '.join(str(v) for v in x); print(m, flush=True); s.log.write(m + '\n'); s.log.flush()
    def C(s, name, ok, extra=''):
        s.chk.append((name, bool(ok), extra)); s.P('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra))
    def save(s, name, text):
        open(os.path.join(s.out, '%s-%s.txt' % (s.tag, name)), 'w').write(text); return text
    # ---- the emulator, as a user runs it ----
    def power_on(s, fresh=False):
        cmd = [PY, '-m', 'cic', 'run', s.unit, '--headless', '--out', s.out] + (['--fresh'] if fresh else [])
        wait_for_slot()
        s.plog = open(os.path.join(s.out, '%s-cic-run.txt' % s.tag), 'a')
        s.p = subprocess.Popen(cmd, stdout=s.plog, stderr=subprocess.STDOUT, env=dict(os.environ, CIC_BOOT_NETDELAY='20'))      # telnet up sooner
        end = time.time() + 5400
        while time.time() < end and s.p.poll() is None:
            time.sleep(5)
            try: st = json.loads(s.ctl('status'))
            except Exception: continue
            if st.get('hmi_ready'): s.cfg = cictarget.config(); return True
        return False
    def ctl(s, line, timeout=600):
        """one control command (the same text `cic ctl` sends) -> its reply"""
        try: return control.Client.for_unit(s.unit).send(line, timeout) + '\n'
        except (OSError, SystemExit): return ''
    def sh(s, cmd, timeout=600): return s.ctl('sh ' + cmd, timeout)
    def power_off(s):
        if s.p and s.p.poll() is None:
            try: s.ctl('quit', 30)
            except Exception: pass
            try: s.p.wait(120)
            except subprocess.TimeoutExpired: s.p.terminate(); s.p.wait(60)
        s.p = None
    def wait_telnet(s, secs=400):
        end = time.time() + secs
        while time.time() < end:
            try:
                k = socket.create_connection(('127.0.0.1', int(s.cfg['CIC_TELNET_PORT'])), timeout=5); k.settimeout(5)
                b = b''
                try:
                    while b'login' not in b:
                        d = k.recv(512)
                        if not d: break
                        i = 0                   # telnetd negotiates options before the prompt: refuse them all, as telnet() does
                        while i < len(d):
                            if d[i] == 255 and i + 2 < len(d) and d[i + 1] in (251, 252, 253, 254):
                                k.sendall(bytes([255, 254 if d[i + 1] in (251, 252) else 252, d[i + 2]])); i += 3; continue
                            b += d[i:i + 1]; i += 1
                except socket.timeout: pass
                k.close()
                if b'login' in b: return True
            except OSError: pass
            time.sleep(5)
        return False
    def telnet(s, cmds, timeout=900):
        """log in over telnet as the user would (raw socket, refuse every option), run the commands, return their outputs"""
        sk = socket.create_connection(('127.0.0.1', int(s.cfg['CIC_TELNET_PORT'])), timeout=30); buf = b''
        def rd(until=None, idle=3.0, cap=60.0):
            nonlocal buf; end = time.time() + cap; last = time.time()
            while time.time() < end:
                sk.settimeout(0.5)
                try: d = sk.recv(4096)
                except socket.timeout: d = None
                if d is None:
                    if until is None and time.time() - last > idle: break
                    continue
                if not d: break
                last = time.time(); o = b''; i = 0
                while i < len(d):
                    if d[i] == 255 and i + 1 < len(d):
                        c = d[i + 1]
                        if c in (251, 252, 253, 254) and i + 2 < len(d): sk.sendall(bytes([255, 254 if c in (251, 252) else 252, d[i + 2]])); i += 3; continue
                        i += 2; continue
                    o += bytes([d[i]]); i += 1
                buf += o
                if until and until in buf: break
        rd(b'login:', cap=60); sk.sendall(s.cfg['CIC_USER'].encode() + b'\r\n'); rd(b'assword', cap=20)
        sk.sendall(s.cfg['CIC_PASS'].encode() + b'\r\n'); rd(None, idle=3, cap=20); res = []
        for i, c in enumerate(cmds):
            m = 'TNEND%d' % i; buf = b''
            sk.sendall(('%s; echo %s""%s\r\n' % (c, m[:3], m[3:])).encode()); rd(m.encode() + b'\r', cap=timeout)
            t = buf.decode('latin1'); j = t.find('\n'); k = t.rfind(m); res.append(t[j + 1:k] if k > j >= 0 else t)
        sk.sendall(b'exit\r\n'); sk.close(); return res
    def telnet_drop(s, cmd, marker, timeout=900):
        """log in over telnet, start CMD, and close the connection (no exit, no Ctrl-C: a dropped session) as soon as MARKER is printed"""
        sk = socket.create_connection(('127.0.0.1', int(s.cfg['CIC_TELNET_PORT'])), timeout=30); buf = b''
        def rd(until, cap):
            nonlocal buf; end = time.time() + cap
            while time.time() < end:
                sk.settimeout(0.5)
                try: d = sk.recv(4096)
                except socket.timeout: continue
                if not d: return False
                i = 0
                while i < len(d):
                    if d[i] == 255 and i + 2 < len(d) and d[i + 1] in (251, 252, 253, 254): sk.sendall(bytes([255, 254 if d[i + 1] in (251, 252) else 252, d[i + 2]])); i += 3; continue
                    buf += d[i:i + 1]; i += 1
                if until in buf: return True
            return False
        rd(b'login:', 60); sk.sendall(s.cfg['CIC_USER'].encode() + b'\r\n'); rd(b'assword', 20)
        sk.sendall(s.cfg['CIC_PASS'].encode() + b'\r\n'); rd(b'#', 20); buf = b''
        sk.sendall((cmd + '\r\n').encode()); seen = rd(marker.encode(), timeout)
        sk.close(); return seen, buf.decode('latin1')
    def ssh(s, cmd, timeout=180):
        """ssh as the user would, with the key and pinned host key the unit's target.env names"""
        kh = s.cfg['CIC_KNOWN_HOSTS']
        if not os.path.exists(kh):   # the host key the installer made, read on the unit's console
            pub = re.search(r'ssh-ed25519 \S+', s.sh('/bin/cat /mnt/hbuser/openssh/etc/ssh_host_ed25519_key.pub'))
            if pub:
                os.makedirs(os.path.dirname(kh), exist_ok=True)
                with open(kh, 'w') as f: f.write('[127.0.0.1]:%s %s\n' % (s.cfg['CIC_SSH_PORT'], pub.group(0)))
        for n in range(1, 4):        # a user retries a connect that times out (TCG under load: sshd's first kex can exceed 20 s)
            r = subprocess.run(['ssh', '-p', s.cfg['CIC_SSH_PORT'], '-i', s.cfg['CIC_SSH_KEY'], '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                                '-o', 'UserKnownHostsFile=' + kh, '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=60', 'root@127.0.0.1', cmd],
                               capture_output=True, text=True, timeout=timeout)
            if r.returncode != 255 or 'timed out' not in r.stderr: break
            s.P('ssh attempt %d timed out: %s' % (n, r.stderr.strip()[-120:])); time.sleep(10)
        return r.returncode, r.stdout + r.stderr
    def car(s, name, *args, answers=None, code=None):
        """`cic car ARGS --target emu:<unit>` as the user types it, ANSWERS typed at its questions; CODE: Python run before it (a changed Mac side)"""
        cmd = [PY, '-c', code + '; import sys; from cic.cli import app; sys.argv[0] = "cic"; app()'] if code else [PY, '-m', 'cic']
        r = subprocess.run([*cmd, 'car', *args, '--target', 'emu:' + s.unit], input=answers or '', capture_output=True, text=True, timeout=1800)
        s.save(name, r.stdout + r.stderr); return r.returncode, r.stdout + r.stderr
    def idrive(s, seq):
        """iDrive input as the user gives it: key names, rot+N, wN (wait N s)"""
        for k in seq.split():
            if k.startswith('rot'): s.ctl('rot %d' % int(k[3:]), 30); time.sleep(2)
            elif k[0] == 'w' and k[1:].isdigit(): time.sleep(int(k[1:]))
            else: s.ctl('key ' + k, 30); time.sleep(2)
    def plugins(s): return s.sh('/mnt/EFS_RO/bin/ls -lR /mnt/EFS_RO/Hmi/data/ro/Plugins')
    def sup_log(s): return s.sh('/bin/cat /mnt/hbuser/cicapps/log/cicsup.log')
    def wait_sup(s, needle, secs=400):
        end = time.time() + secs
        while time.time() < end:
            if needle in s.sup_log().split(' START pid ')[-1]: return True     # this boot only (the log keeps earlier boots)
            time.sleep(10)
        return False
    def guard(s):
        g = os.path.join(s.udir, 'guard'); f = sorted(os.listdir(g))[-1]; return json.load(open(os.path.join(g, f))), os.path.join(g, f)
    def finish(s):
        n = len(s.chk); ok = sum(1 for _, o, _ in s.chk if o)
        json.dump({'tag': s.tag, 'unit': s.unit, 'installer_id': s.iid, 'pass': ok, 'total': n, 'checks': s.chk}, open(os.path.join(s.out, '%s.json' % s.tag), 'w'), indent=1)
        if ok == n > 0 and s.iid:                        # the result that ships with the project (cic car install reads it)
            p = os.path.join(HERE, 'tested.txt')
            if s.iid not in open(p).read(): open(p, 'a').write('%s %s %d\n' % (s.iid, time.strftime('%Y-%m-%d'), n))
        s.P('%s full: %d/%d' % (s.tag, ok, n)); return 0 if ok == n else 1

def run_full(a):
    r = Rehearsal(a)
    try:
        r.C('fresh unit: cic run --headless %s --fresh, HMI menu, control socket ready' % r.unit, r.power_on(fresh=True))
        ro = r.sh('/usr/bin/touch /mnt/EFS_RO/Hmi/data/ro/Plugins/.rotest 2>&1; /mnt/EFS_RO/bin/ls /mnt/EFS_RO/Hmi/data/ro/Plugins/.rotest 2>&1')
        r.C('EFS_RO (the car\'s fs0p3 image) is read-only at boot: a write is refused', 'No such file' in ro and ('Read-only' in ro or 'ermission' in ro), ro.strip().replace('\n', ' | ')[:160])
        mt = r.sh('/bin/mount'); r.save('mount', mt)
        r.C('car mounts present: EFS_RO, HBpersistence, equalizing, logistics (flash) + hbuser/hbdata/... (qnx6 HDD)',
            all(' on %s ' % m in mt for m in ('/mnt/EFS_RO', '/mnt/HBpersistence', '/mnt/equalizing', '/mnt/logistics', '/mnt/hbuser', '/mnt/hbdebug')), mt.strip().replace('\n', ' | ')[:300])
        base = r.plugins(); r.save('baseline-plugins', base)
        r.C('telnet (inetd, late as on the car) answers on the forwarded port', r.wait_telnet())
        t = r.telnet(['/bin/echo TELNET_$((6*7))'])[0]
        r.C('telnet login from the Mac (emulator-only account from target.env)', 'TELNET_42' in t, t.strip()[-60:])
        NEW = '/mnt/EFS_RO/bin/ls /mnt/EFS_RO/Hmi/data/ro/Plugins/APP /mnt/hbuser/cicapps %s 2>&1' % STAGE      # nothing of these: 3 x No such file
        rc, o = r.car('install-plan', 'install', '--dry-run'); m = re.search(r'here +installer id ([0-9a-f]{12})', o); r.iid = m.group(1) if m else None
        ls = r.sh(NEW)
        r.C('cic car install --dry-run: checks and plan with an installer id (P4: the id of this rehearsed installer), nothing written to the unit',
            rc == 0 and r.iid and 'Dry run: nothing was written' in o and ls.count('No such file') == 3, 'rc %d, installer id %s, %s' % (rc, r.iid, ' '.join(ls.split())[:120]))
        rc, o = r.car('install-app-early', 'install', 'aa')
        r.C('cic car install aa without a platform: refused, nothing written', rc == 1 and ('not installed yet' in o or 'cannot be installed' in o) and r.sh(NEW).count('No such file') == 3, o.strip()[-120:])
        rc, o = r.car('install-refused', 'install', answers='no\n'); ls = r.sh(NEW)
        r.C('cic car install, G2 not confirmed: install.sh stops, no plugin directory and no platform on the hard disk (only the uploaded stage)',
            rc == 1 and 'ABORT: not confirmed' in o and 'window opens' not in o and ls.count('No such file') == 2, 'rc %d, %s' % (rc, ' '.join(ls.split())[:120]))
        bm = re.search(r'Snapshot on the Mac: (\S+)\n +Plugins +(\d+) ', o)
        nb = sum(len(f) for _, _, f in os.walk(os.path.join(paths.ROOT, bm.group(1), 'Plugins'))) if bm else -1
        r.C('before the upload the Plugins tree went to the Mac (FTP GET), read back and verified: file count = the unit\'s listing; a report lies next to it', bm and nb == int(bm.group(2)) > 0
            and os.path.isfile(os.path.join(paths.ROOT, bm.group(1), 'report.txt')) and os.path.isfile(os.path.join(paths.ROOT, bm.group(1), 'unit.json')), '%s files on the Mac (%s)' % (nb, bm.group(1) if bm else 'no snapshot line'))
        # ---- fault runs: no verified backup on the Mac -> install.sh refuses before any change (no EFS_RO window) ----
        R = STAGE + '/plugins-backup.txt'
        o = r.telnet(['/bin/mv %s %s.away' % (R, R), 'ksh %s/install.sh -y' % STAGE, '/bin/mv %s.away %s' % (R, R),
                      '/bin/cp %s %s.good' % (R, R), '/bin/echo "0123456789abcdef 1 NOPE/extra.so" >> %s' % R, 'ksh %s/install.sh -y' % STAGE,
                      '/bin/mv %s.good %s' % (R, R), '/mnt/EFS_RO/bin/ls /mnt/EFS_RO/Hmi/data/ro/Plugins/APP /mnt/hbuser/cicapps 2>&1'])
        r.save('install-nobackup', o[1] + '\n----\n' + o[5])
        r.C('fault run: no backup receipt -> install.sh refuses in the preflight, nothing changed', 'ABORT: no verified backup' in o[1] and 'window opens' not in o[1],
            next((l.strip() for l in o[1].splitlines() if 'ABORT' in l), '')[:120])
        r.C('fault run: the receipt does not match the live tree -> install.sh refuses in the preflight, nothing changed (no APP, no HDD tree)',
            'ABORT: no verified backup' in o[5] and 'window opens' not in o[5] and o[7].count('No such file') == 2,
            ' | '.join(l.strip() for l in o[5].splitlines() if 'backup check' in l or 'ABORT' in l)[:200])
        # ---- a session dropped inside the G2 window: the trap must undo this run's files and leave EFS_RO read-only ----
        T = '/mnt/EFS_RO/Hmi/data/ro/Plugins/APP'
        r.telnet(['/usr/bin/touch %s/HOLD_G2' % STAGE])
        seen, dout = r.telnet_drop('ksh %s/install.sh -y' % STAGE, 'FLASH HOLD'); r.save('install-dropped', dout)
        ro = ''
        for _ in range(30):                     # the trap runs once the window's 1 s sleep returns
            ro = r.sh('/mnt/hbuser/cicapps/bin/cicprobe ro /mnt/EFS_RO').strip()
            if ro.endswith('1'): break
            time.sleep(2)
        left = r.sh('/mnt/EFS_RO/bin/ls %s 2>&1' % T)
        r.telnet(['/usr/bin/rm -f %s/HOLD_G2' % STAGE])
        tl = r.sh('/mnt/EFS_RO/opt/bin/grep -h "FLASH TRAP" %s/install-*.log' % STAGE); r.save('install-dropped-trap', tl)
        r.C('session dropped inside the G2 window (telnet closed while the window was held open): EFS_RO read-only again, this run\'s plugin '
            'directory removed, the trap logged it', seen and ro.endswith('1') and 'No such file' in left and 'EFS_RO is read-only again' in tl,
            'held %s, ro=%s, dir: %s, trap: %s' % (seen, ro[-1:], left.strip()[:60], tl.strip().replace('\n', ' | ')[:200]))
        rc, o = r.car('install', 'install', answers='INSTALL\nPOWER\n')
        r.C('cic car install, INSTALL and POWER typed: preflight, HDD part, G2 window, verify, all shown on the Mac', rc == 0 and 'flash verified' in o and 'ABORT' not in o and 'Restart the CIC yourself' in o,
            'rc %d, ' % rc + ' | '.join(l.strip() for l in o.splitlines() if 'window' in l or 'HMI version:' in l or 'REMOTE_HMI' in l)[:400])
        r.C('install: the Mac\'s backup matched the live tree right before the window; the status app installed with the platform',
            o.count('Plugins backup on the Mac matches the live tree') == 2 and 'INFO  app status' in o, ' | '.join(l.strip() for l in o.splitlines() if 'backup on the Mac' in l or 'app      ' in l)[:300])
        rep = re.search(r'Report: (\S+)', o); rep = open(os.path.join(paths.ROOT, rep.group(1))).read() if rep else ''
        r.C('the report holds the entry for CIC-CHANGES.md, dated', re.search(r'==== entry for CIC-CHANGES.md ====\n## \d{4}-\d\d-\d\d \d\d:\d\d - ', rep) and '- Rollback:' in rep, rep[-160:].replace('\n', ' | '))
        rc, o = r.car('install-again', 'install', '--yes')
        o2 = r.telnet(['ksh %s/install.sh -y' % STAGE])[0]; r.save('install-twice', o2)
        r.C('install twice: `cic car install` finds nothing to do; install.sh itself writes no flash the second time',
            rc == 0 and 'nothing to do' in o and 'no flash write needed' in o2 and 'ABORT' not in o2, 'rc %d' % rc)
        rc, o = r.car('install-app-unbooted', 'install', 'status', 'example')
        r.C('an app before the restart: refused (no sshd yet), nothing written', rc == 1 and ('no sshd answers' in o or 'cannot be installed' in o), o.strip()[-160:])
        r.C('reboot (cic ctl reset = IOC reset): HMI menu back', r.ctl('reset', 900).strip() == 'ok')
        r.C('supervisor started by the shim boot hook, sshd started', r.wait_sup('sshd: started', 500))
        r.wait_sup('app status: settings', 120)
        pr = r.sh('/mnt/hbuser/cicapps/bin/cicprobe apps; /bin/cat /mnt/hbuser/cicapps/etc/version'); r.save('status-1', pr)
        r.C('after the reboot: the status app declared ("Status"), its settings published by the supervisor (1 row: the kill switch), not started; '
            'etc/version holds this installer id', re.search(r'slot \d name="status" title="Status" state=0 [^\n]* settings=1 cur=0 ', pr)
            and 'installer_id=%s' % r.iid in pr, ' | '.join(l for l in pr.splitlines() if 'status' in l or 'installer_id' in l)[:200])
        rc, so = r.ssh('/bin/echo SSH_OK; /mnt/EFS_RO/opt/bin/uname -a'); r.save('ssh-1', so)
        r.C('ssh from the Mac (publickey, pinned host key) on the forwarded port', rc == 0 and 'SSH_OK' in so, so.strip()[:160])
        rt = r.sh('ksh %s/verify.sh' % STAGE); r.save('verify-runtime', rt)
        r.C('verify.sh (static + runtime) after the reboot', 'VERIFY PASS' in rt)
        # ---- session 2: the install persists; apps over ssh, no flash ----
        r.power_off(); g1, gp = r.guard()
        r.C('guard report, install session: no FORBIDDEN write; two EFS_RO windows (the dropped one, closed by the trap, and the install), both ALLOWED', g1['FORBIDDEN_TOTAL'] == 0 and len(g1['efs_ro_windows']) == 2
            and all(w['verdict'] == 'ALLOWED' for w in g1['efs_ro_windows']), '%s windows %s' % (gp, [(w['verdict'], w['duration_ms'], w['detail']) for w in g1['efs_ro_windows']]))
        r.C('second session: cic run %s again, HMI menu' % r.unit, r.power_on())
        r.C('second session: sshd up again (installed state persisted on the unit\'s flash + HDD)', r.wait_sup('sshd: started', 500))
        rc, so = r.ssh('/mnt/EFS_RO/opt/bin/uname -a; /usr/bin/pidin | /mnt/EFS_RO/opt/bin/grep -E "sshd|HmiMain|cicsup"'); r.save('ssh-2', so)
        r.C('second session: ssh from the Mac, uname -a + pidin', rc == 0 and 'QNX' in so and 'sshd' in so and 'HmiMain' in so, so.strip().replace('\n', ' | ')[:200])
        # ---- another version of the platform's files on the hard disk: put back without a flash write (also the program that runs) ----
        # (a running program cannot be written to: the changed cicsup is made beside it and renamed)
        r.sh('cd /mnt/hbuser/cicapps; echo "# changed" >> boot.sh; /bin/cp bin/cicsup bin/t; echo x >> bin/t; /mnt/EFS_RO/opt/bin/chmod 755 bin/t; /bin/mv bin/t bin/cicsup; cd /')
        rc, o = r.car('update', 'install', '--yes'); rc2, o2 = r.car('update-again', 'install', '--yes')
        r.C('changed boot.sh and cicsup on the hard disk: `cic car install` puts them back without a flash write; then nothing to do; the supervisor still runs',
            rc == 0 and rc2 == 0 and re.search(r'differs +/mnt/hbuser/cicapps/bin/cicsup', o) and 'window opens' not in o and 'nothing to do' in o2
            and re.search(r' sup=[1-9]', r.ssh('/mnt/hbuser/cicapps/bin/cicprobe apps')[1]), 'rc %d %d, %s' % (rc, rc2, ' | '.join(l.strip() for l in o.splitlines() if l.startswith('RUN'))[:300]))
        rc, o = r.car('layout', 'install', 'example', code='from cic import car; car.layout_version = lambda: 99')
        r.C('an app built for another shared-memory layout: refused, not uploaded', rc == 1 and ('built for layout 99' in o or 'cannot be installed' in o)
            and 'No such file' in r.sh('/mnt/EFS_RO/bin/ls /mnt/hbuser/cicapps/apps/example 2>&1'), next((l.strip() for l in o.splitlines() if 'layout' in l), o.strip()[-120:])[:200])
        why = apppkg.why_left_out('aa', 'unit')          # no AA app: nothing to install over ssh (the same rule as `cic car install`)
        if why: r.P('SKIP cic car install aa, Open, settings, kill -9, cic car uninstall aa: skipped: app aa left out (%s)' % why)
        else:
            D = '/mnt/hbuser/cicapps/apps/aa'; PROBE = '/mnt/hbuser/cicapps/bin/cicprobe apps'
            rc, io = r.car('install-app-aa', 'install', 'aa')
            r.C('cic car install aa over ssh: tar upload, app.sh install, declared by the supervisor (no mount, no flash)',
                rc == 0 and re.search(r'declared aa: slot \d', io) and 'mount' not in io.replace('no mount', ''), ' | '.join(l for l in io.splitlines() if l.startswith(('app aa', 'declared', 'ABORT', '==')))[:300])
            r.wait_sup('apps: scan complete: 2 declared', 60)          # aa declared and the status app's rows published again
            _, pr = r.ssh(PROBE); r.save('apps-1', pr)
            al = next((l for l in pr.splitlines() if 'name="aa"' in l), '')
            r.C('the supervisor\'s slot of aa: "Android Auto", idle', 'name="aa" title="Android Auto" state=0 ' in al, al[:100])
            r.C('the status app\'s rows follow (refresh=apps): aa on/off, uninstall, confirm, kill switch = 4 rows, published without starting it',
                re.search(r'name="status" title="Status" state=0 [^\n]* settings=4 ', pr), next((l for l in pr.splitlines() if 'name="status"' in l), '')[-80:])
            rows = re.findall(r'^slot \d name="([^"]+)"', pr, re.M)
            _, conf0 = r.ssh('/bin/cat %s/naa.conf' % D)
            _, route0 = r.ssh('%s/naaroute status' % D)
            # the HMI: CD/Multimedia -> Apps (the platform's one entry; one app installed -> its page) -> Open
            # two apps (status, aa): the entry is the list; aa's row -> its page -> Open (the page's first row)
            r.idrive('enter w20 left w8 rot+2 w3 enter w12'); r.ctl('shot apps-entry', 60)
            k = rows.index('aa') if 'aa' in rows else 1
            r.idrive(('rot-4 rot+%d enter w12' % k) if k else 'enter w12'); r.ctl('shot apps-aa-page', 60)
            r.idrive('rot-4 enter w20')
            _, pr = r.ssh(PROBE); r.save('apps-2-open', pr)
            sl = r.sup_log().split(' START pid ')[-1]
            al = next((l for l in pr.splitlines() if 'name="aa"' in l), '')
            r.C('Open from the HMI: the shim counts the Open, the supervisor starts naad (state running)', re.search(r'name="aa" title="Android Auto" state=1 pid=\d+ opens=1/1 ', al)
                and 'app aa: started pid' in sl, al[:120])
            r.C('naad declared its settings (5) in its slot', 'settings=5' in al, al[-80:])
            # its settings page: MENU, then CD/Multimedia reopens the plugin's last page (the app's page); press the setting rows until
            # naa.conf changes (focus walks Open -> Status -> the first setting)
            r.idrive('MENU w6 enter w20'); r.ctl('shot apps-page', 60)
            conf1 = conf0
            for _ in range(3):
                r.idrive('rot+1 w1 enter w4')
                _, conf1 = r.ssh('/bin/cat %s/naa.conf' % D)
                if conf1 != conf0: break
            diff = [(x, y) for x, y in zip(conf0.splitlines(), conf1.splitlines()) if x != y]
            r.save('apps-aa-conf', conf1)
            r.C('settings page: one press changes exactly one naa.conf line (naad writes it; comments and the rest kept)',
                len(conf0.splitlines()) == len(conf1.splitlines()) and len(diff) == 1, str(diff))
            # the app dies: the supervisor runs its restore hooks
            pid = (re.search(r'name="aa" [^\n]*? pid=(\d+)', r.ssh(PROBE)[1]) or [None, None])[1]
            r.idrive('MENU w4')
            r.sh('kill -9 %s; /mnt/EFS_RO/bin/sleep 4' % pid)
            sl = r.sup_log().split(' START pid ')[-1]; _, route1 = r.ssh('%s/naaroute status' % D); _, pr = r.ssh(PROBE)
            r.C('kill -9 naad: supervisor reports DIED, runs naaroute restore + naad --restore (2/2 ok), capture state as before Open',
                pid and 'app aa: DIED' in sl and '2/2 restore hooks ok' in sl and route1 == route0 and ' state=3 ' in pr,
                ' | '.join(l for l in sl.splitlines() if 'app aa' in l)[-300:])
            r.C('HmiMain alive after the app\'s death', 'HmiMain' in r.sh('/usr/bin/pidin -p HmiMain'))
            rc, uo = r.car('uninstall-app-aa', 'uninstall', 'aa')
            _, pr = r.ssh(PROBE); _, ls = r.ssh('/mnt/EFS_RO/bin/ls -a /mnt/hbuser/cicapps/apps /mnt/hbuser/cicapps-stage/apps')
            r.C('cic car uninstall aa over ssh: apps/aa removed, slot freed, upload dir empty', rc == 0 and 'name="aa"' not in pr and not re.search(r'\baa\b', ls),
                ls.strip().replace('\n', ' ')[:160])
        r.power_off(); g2, gp = r.guard()
        r.C('guard report, apps session: no FORBIDDEN write and NO EFS_RO window (app install/uninstall never touches the flash)',
            g2['FORBIDDEN_TOTAL'] == 0 and not g2['efs_ro_windows'], '%s windows %s' % (gp, g2['efs_ro_windows']))
        # ---- session 3: base uninstall over ssh, reboot, clean ----
        r.C('third session: cic run %s again, sshd up' % r.unit, r.power_on() and r.wait_sup('sshd: started', 500))
        R = STAGE + '/plugins-backup.txt'          # the receipt as it was before the install: without the APP lines
        rc, uo = r.ssh('/mnt/EFS_RO/opt/bin/grep -v " APP/" %s > %s.old; /bin/mv %s.old %s; ksh %s/uninstall.sh -y' % (R, R, R, R, STAGE), timeout=600); r.save('uninstall-oldbackup', uo)
        r.C('fault run: uninstall with the Mac\'s backup from before the install (the live tree now holds APP) -> refused before any change',
            'ABORT: no verified backup' in uo and 'window opens' not in uo and 'kill switch' not in uo,
            ' | '.join(l.strip() for l in uo.splitlines() if 'backup check' in l or 'ABORT' in l)[:200])
        rc, uo = r.car('uninstall-plan', 'uninstall', '--dry-run')
        r.C('cic car uninstall --dry-run: the plan, nothing removed', rc == 0 and 'Dry run: nothing was written' in uo and 'CicApps.so' in r.sh('/mnt/EFS_RO/bin/ls %s' % T), 'rc %d' % rc)
        rc, uo = r.car('uninstall', 'uninstall', answers='REMOVE\nPOWER\n')
        r.C('cic car uninstall, REMOVE and POWER typed: a fresh backup, G2 removal of APP, HDD tree removed', rc == 0 and 'flash: /mnt/EFS_RO/Hmi/data/ro/Plugins/APP removed' in uo and 'ABORT' not in uo, 'rc %d, %s' % (rc, uo.strip()[-120:]))
        r.C('reboot after uninstall: HMI menu back', r.ctl('reset', 900).strip() == 'ok')
        ul = r.plugins(); r.save('uninstalled-plugins', ul)
        norm = lambda t: [l.split()[0] + ' ' + l.split()[-1] for l in t.splitlines() if l.strip() and not l.startswith('total')]
        r.C('after uninstall: Plugins tree = never-installed tree (names, modes)', norm(ul) == norm(base), '%d entries' % len(norm(ul)))
        gone = r.sh('/mnt/EFS_RO/bin/ls /mnt/hbuser/cicapps 2>&1')
        r.C('after uninstall: /mnt/hbuser/cicapps (platform + apps) gone', 'No such file' in gone, ' '.join(gone.split())[:200])
        p = r.sh('/usr/bin/pidin | /mnt/EFS_RO/opt/bin/grep -c -E "cicsup|sshd|entropy-pool|naad|status"')
        r.C('after uninstall: no supervisor, sshd, entropy helper or app (status, naad)', p.strip().splitlines()[-1].strip() == '0' if p.strip() else False, p.strip()[-20:])
        r.wait_telnet(); t = r.telnet(['/bin/echo TELNET_$((6*7))'])[0]
        r.C('after uninstall: telnet still works (the fallback)', 'TELNET_42' in t)
        r.power_off(); g3, gp = r.guard()
        r.C('guard report, uninstall session: no FORBIDDEN write; one EFS_RO window (the G2 undo), ALLOWED', g3['FORBIDDEN_TOTAL'] == 0 and len(g3['efs_ro_windows']) == 1
            and all(w['verdict'] == 'ALLOWED' for w in g3['efs_ro_windows']), '%s windows %s' % (gp, [(w['verdict'], w['detail']) for w in g3['efs_ro_windows']]))
    finally:
        r.power_off()
        try: cicunit.delete(r.unit)
        except SystemExit: pass
    return r.finish()

def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['full']); ap.add_argument('--tag', default='R1'); ap.add_argument('--out', default='')
    sys.exit(run_full(ap.parse_args()))

if __name__ == '__main__':
    main()
