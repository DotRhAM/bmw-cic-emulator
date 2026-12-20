#!/usr/bin/env python3
"""Installer rehearsal on an emulated car unit, exactly as on the car (car/installer/README.md, emu/unit-notes/unit.md).
EMULATOR ONLY: every connection goes to 127.0.0.1 forwards of the unit; the car is never on 127.0.0.1.

  rehearse.py full [--tag R1] [--out DIR]    fresh unit (`cic run --headless rehearse-R1 --fresh`) -> stage.py over FTP (CIC_TARGET) ->
                                  install over telnet -> reboot (`cic ctl reset`) -> sshd -> ssh from the Mac -> QUIT the emulator,
                                  start the same unit again -> ssh still works -> uninstall over ssh -> reboot -> clean -> guard report
Drives the emulator only through its public interfaces: the `cic run` process, the control socket (cic.control.Client), the forwarded
ftp/telnet/ssh ports from the unit's target.env, stage.py with CIC_TARGET=emu:<unit>.  The unit is deleted at the end.
Results: <out>/<tag>.json + <tag>-*.txt (default out: var/runs/installer).
"""
import os, sys, time, json, socket, subprocess, argparse, signal
HERE = os.path.dirname(os.path.abspath(__file__))
_d = HERE
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
sys.path.insert(0, paths.CAR_TOOLS)
import cictarget
from cic import control, unit as cicunit
from cic.qemu import wait_for_slot
PY = sys.executable
SSH_BUNDLE = paths.SSHD_BUNDLE
STAGE = '/mnt/hbuser/cicapps-stage'

class Rehearsal:
    def __init__(s, a):
        s.a = a; s.tag = a.tag; s.unit = 'rehearse-' + a.tag; s.chk = []; s.out = os.path.abspath(a.out) if a.out else os.path.join(paths.RUNS, 'installer'); os.makedirs(s.out, exist_ok=True)
        s.p = None; s.log = open(os.path.join(s.out, '%s-log.txt' % s.tag), 'a'); s.udir = os.path.join(cicunit.UNITS, s.unit)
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
    def ssh(s, cmd, timeout=180):
        """ssh as the user would, with the key and pinned host key the unit's target.env names"""
        kh = s.cfg['CIC_KNOWN_HOSTS']
        open(kh, 'w').write('[127.0.0.1]:%s %s\n' % (s.cfg['CIC_SSH_PORT'], ' '.join(open(os.path.join(s.keys, 'host', 'cic_host_ed25519.pub')).read().split()[:2])))
        for n in range(1, 4):        # a user retries a connect that times out (TCG under load: sshd's first kex can exceed 20 s)
            r = subprocess.run(['ssh', '-p', s.cfg['CIC_SSH_PORT'], '-i', s.cfg['CIC_SSH_KEY'], '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes',
                                '-o', 'UserKnownHostsFile=' + kh, '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=60', 'root@127.0.0.1', cmd],
                               capture_output=True, text=True, timeout=timeout)
            if r.returncode != 255 or 'timed out' not in r.stderr: break
            s.P('ssh attempt %d timed out: %s' % (n, r.stderr.strip()[-120:])); time.sleep(10)
        return r.returncode, r.stdout + r.stderr
    def stage(s):
        s.keys = os.path.dirname(s.cfg['CIC_SSH_KEY']); os.makedirs(s.keys, exist_ok=True)
        if not os.path.exists(s.cfg['CIC_SSH_KEY']):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'emu-client', '-f', s.cfg['CIC_SSH_KEY']], check=True)
        cmd = [sys.executable, os.path.join(HERE, 'stage.py'), 'upload', '--out', os.path.join(s.out, 'stage-' + s.tag),
               '--pubkey', s.cfg['CIC_SSH_KEY'] + '.pub', '--gen-host-key', os.path.join(s.keys, 'host'), '--sshd-bundle', SSH_BUNDLE,
               '--pools', '20', '--pool-size', '65536']
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800); s.save('stage', r.stdout + r.stderr)
        s.P(r.stdout.strip().splitlines()[-3:] if r.stdout else r.stderr[-400:]); return r.returncode == 0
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
        json.dump({'tag': s.tag, 'unit': s.unit, 'pass': ok, 'total': n, 'checks': s.chk}, open(os.path.join(s.out, '%s.json' % s.tag), 'w'), indent=1)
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
        r.C('stage.py upload with CIC_TARGET=emu:%s (active FTP, MKD/STOR/SITE CHMOD/LIST)' % r.unit, r.stage())
        o = r.telnet(['ksh %s/install.sh --dry-run -y' % STAGE, 'ksh %s/install.sh -y' % STAGE]); r.save('install-dryrun', o[0]); r.save('install', o[1])
        r.C('install --dry-run: preflight passes, changes nothing', 'DRY-RUN' in o[0] and 'preflight OK' in o[0] and 'ABORT' not in o[0], '%d DRY-RUN lines' % o[0].count('DRY-RUN'))
        r.C('install over telnet: preflight, HDD part, G2 window, verify', 'G2 verified' in o[1] and 'ABORT' not in o[1],
            ' | '.join(l.strip() for l in o[1].splitlines() if 'window' in l or 'P1:' in l or 'REMOTE_HMI' in l)[:400])
        o2 = r.telnet(['ksh %s/install.sh -y' % STAGE])[0]; r.save('install-again', o2)
        r.C('install twice: idempotent (no flash write the second time)', 'no flash write needed' in o2 and 'ABORT' not in o2)
        r.C('reboot (cic ctl reset = IOC reset): HMI menu back', r.ctl('reset', 900).strip() == 'ok')
        r.C('supervisor started by the shim boot hook, sshd started', r.wait_sup('sshd: started', 500))
        rc, so = r.ssh('/bin/echo SSH_OK; /mnt/EFS_RO/opt/bin/uname -a'); r.save('ssh-1', so)
        r.C('ssh from the Mac (publickey, pinned host key) on the forwarded port', rc == 0 and 'SSH_OK' in so, so.strip()[:160])
        rt = r.sh('ksh %s/verify.sh' % STAGE); r.save('verify-runtime', rt)
        r.C('verify.sh (static + runtime) after the reboot', 'VERIFY PASS' in rt)
        # ---- a NEW emulator session of the same unit: the install persists, ssh comes back ----
        r.power_off(); g1, gp = r.guard()
        r.C('guard report, install session: no FORBIDDEN write; EFS_RO windows ALLOWED', g1['FORBIDDEN_TOTAL'] == 0 and g1['efs_ro_windows'] and all(w['verdict'] == 'ALLOWED' for w in g1['efs_ro_windows']),
            '%s windows %s' % (gp, [(w['verdict'], w['duration_ms'], w['detail']) for w in g1['efs_ro_windows']]))
        r.C('second session: cic run %s again, HMI menu' % r.unit, r.power_on())
        r.C('second session: sshd up again (installed state persisted on the unit\'s flash + HDD)', r.wait_sup('sshd: started', 500))
        rc, so = r.ssh('/mnt/EFS_RO/opt/bin/uname -a; /usr/bin/pidin | /mnt/EFS_RO/opt/bin/grep -E "sshd|HmiMain|cicsup"'); r.save('ssh-2', so)
        r.C('second session: ssh from the Mac, uname -a + pidin', rc == 0 and 'QNX' in so and 'sshd' in so and 'HmiMain' in so, so.strip().replace('\n', ' | ')[:200])
        # ---- uninstall over ssh, reboot, clean ----
        rc, uo = r.ssh('ksh %s/uninstall.sh -y' % STAGE, timeout=600); r.save('uninstall', uo)
        r.C('uninstall over ssh: G2 removal of NAP, HDD tree removed', 'G2: /mnt/EFS_RO/Hmi/data/ro/Plugins/NAP removed' in uo and 'ABORT' not in uo, uo.strip().splitlines()[-1][:120] if uo.strip() else '')
        r.C('reboot after uninstall: HMI menu back', r.ctl('reset', 900).strip() == 'ok')
        ul = r.plugins(); r.save('uninstalled-plugins', ul)
        norm = lambda t: [l.split()[0] + ' ' + l.split()[-1] for l in t.splitlines() if l.strip() and not l.startswith('total')]
        r.C('after uninstall: Plugins tree = never-installed tree (names, modes)', norm(ul) == norm(base), '%d entries' % len(norm(ul)))
        p = r.sh('/usr/bin/pidin | /mnt/EFS_RO/opt/bin/grep -c -E "cicsup|sshd|entropy-pool"')
        r.C('after uninstall: no supervisor, sshd or entropy helper', p.strip().splitlines()[-1].strip() == '0' if p.strip() else False, p.strip()[-20:])
        r.wait_telnet(); t = r.telnet(['/bin/echo TELNET_$((6*7))'])[0]
        r.C('after uninstall: telnet still works (the fallback)', 'TELNET_42' in t)
        r.power_off(); g2, gp = r.guard()
        r.C('guard report, uninstall session: no FORBIDDEN write; the G2 undo window ALLOWED', g2['FORBIDDEN_TOTAL'] == 0 and g2['efs_ro_windows'] and all(w['verdict'] == 'ALLOWED' for w in g2['efs_ro_windows']),
            '%s windows %s' % (gp, [(w['verdict'], w['detail']) for w in g2['efs_ro_windows']]))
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
