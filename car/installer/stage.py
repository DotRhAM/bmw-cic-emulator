#!/usr/bin/env python3
"""stage.py -- Mac side of the cicapps installer (car/installer/README.md).  Builds the stage directory and uploads it over FTP
exactly the car-verified way (car/tools/SSH-HANDOFF.md): active mode, MKD per level, STOR to final paths, SITE CHMOD, size check by
LIST.  Credentials are parsed from an env file at run time (CIC_USER / CIC_PASS) and never printed.  The unit runs nothing
until the user types  ksh /mnt/hbuser/cicapps-stage/install.sh  in a telnet/ssh shell.

  stage.py upload  --pubkey ~/.ssh/id_ed25519.pub [--host-key KEYFILE | --gen-host-key DIR] [--pools 200 --pool-size 65536]
  stage.py refill  --pools 100           new one-use entropy pools straight into /mnt/hbuser/cicapps/entropy (FTP, *.tmp + rename)
  stage.py build   ...                   only build the local stage directory (no network)

Target: CIC_TARGET (car/tools/cictarget.py): unset/car = the car (169.254.199.99:21, car/tools/cic.env, PORT advertises the Mac's own
address); CIC_TARGET=emu[:NAME] = a running emulated unit (cic run) through its forwarded FTP port, emulator-only credentials.
Nothing secret is printed: keys are referred to by path, pools by count.  Local pool files are deleted after a verified upload
(one-use: no second copy may exist).  The private host key is never kept in the local stage after the upload either.
"""
import argparse, ftplib, os, shutil, socket, stat, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
_d = HERE
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
ROOT = paths.ROOT
sys.path.insert(0, paths.CAR_TOOLS); import cictarget
STAGE = '/mnt/hbuser/cicapps-stage'
SSHD_BINS = ['sbin/sshd', 'libexec/sshd-session', 'libexec/sshd-auth', 'bin/entropy-pool']
EXEC = {'bin/cicprobe', 'cicapps/bin/cicsup', 'cicapps/bin/appd', 'plugin/AppShim.so'} | {'openssh/' + b for b in SSHD_BINS}

def env_creds(path):
    if path is None: c = cictarget.config(); return c['CIC_USER'], c['CIC_PASS']
    env = {}
    for line in open(path):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1); env[k.strip()] = v.strip().strip('"').strip("'")
    if 'CIC_USER' not in env or 'CIC_PASS' not in env: raise SystemExit('%s: CIC_USER / CIC_PASS missing' % path)
    return env['CIC_USER'], env['CIC_PASS']

class FTP(ftplib.FTP):
    advertise = None
    def makeport(self):
        sock = socket.create_server(('', 0), family=self.af, backlog=1)
        port = sock.getsockname()[1]; host = self.advertise or self.sock.getsockname()[0]
        self.sendport(host, port)
        if self.timeout is not None: sock.settimeout(self.timeout)
        return sock

def connect(a, attempts=6):
    user, pw = env_creds(a.env)
    for i in range(attempts):
        try:
            f = FTP(); f.advertise = a.advertise; f.connect(a.host, a.ftp_port, timeout=30); f.login(user, pw)
            f.set_pasv(False); f.voidcmd('TYPE I'); return f          # ACTIVE: the unit's PASV address is unroutable
        except (OSError, EOFError, ftplib.Error) as e:
            print('ftp connect attempt %d: %s' % (i + 1, type(e).__name__)); time.sleep(4)
    raise SystemExit('no ftp')

def build(a):
    os.makedirs(os.path.join(paths.RUNS, 'installer'), exist_ok=True)
    d = a.out or tempfile.mkdtemp(prefix='cicapps-stage-', dir=os.path.join(paths.RUNS, 'installer'))
    if os.path.exists(d): shutil.rmtree(d)
    os.makedirs(d); os.chmod(d, 0o700)
    P, B = os.path.join(HERE, 'payload'), os.path.join(HERE, 'build')
    def put(src, rel, mode=0o644):
        dst = os.path.join(d, rel); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst); os.chmod(dst, mode)
    for s in ('install.sh', 'uninstall.sh', 'verify.sh', 'lib.sh'): put(os.path.join(P, s), s)
    put(os.path.join(B, 'cicprobe'), 'bin/cicprobe', 0o755)
    for s in ('AppShim.manifest', 'AppShim.xml'): put(os.path.join(P, 'plugin', s), 'plugin/' + s)
    put(os.path.join(B, a.shim), 'plugin/AppShim.so', 0o755)
    put(os.path.join(P, 'cicapps/boot.sh'), 'cicapps/boot.sh'); put(os.path.join(P, 'cicapps/etc/cicsup.conf'), 'cicapps/etc/cicsup.conf')
    put(os.path.join(B, 'cicsup'), 'cicapps/bin/cicsup', 0o755); put(os.path.join(B, 'appd'), 'cicapps/bin/appd', 0o755)
    if a.with_napp: put(os.path.join(B, 'napp'), 'cicapps/apps/napp', 0o755)
    if a.sshd_bundle:
        for b in SSHD_BINS: put(os.path.join(a.sshd_bundle, b), 'openssh/' + b, 0o755)
        put(os.path.join(a.sshd_bundle, 'etc/sshd_config'), 'openssh/etc/sshd_config', 0o600)
    if a.pubkey:
        k = open(os.path.expanduser(a.pubkey)).read().strip()
        if '\n' in k or not k.startswith(('ssh-ed25519 ', 'ssh-rsa ', 'ecdsa-')) or 'PRIVATE' in k: raise SystemExit('--pubkey: expected ONE public key line')
        if not k.startswith('ssh-ed25519 '): print('note: this sshd is built --without-openssl: only ssh-ed25519 keys work')
        open(os.path.join(d, 'keys_authorized'), 'w').write(k + '\n'); os.makedirs(os.path.join(d, 'keys'), exist_ok=True)
        os.replace(os.path.join(d, 'keys_authorized'), os.path.join(d, 'keys/authorized_keys')); os.chmod(os.path.join(d, 'keys/authorized_keys'), 0o600)
        print('authorized_keys: 1 public key (%s), from %s' % (k.split()[0], a.pubkey))
    hk = a.host_key
    if a.gen_host_key:
        os.makedirs(a.gen_host_key, exist_ok=True); hk = os.path.join(a.gen_host_key, 'cic_host_ed25519')
        if not os.path.exists(hk):
            subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'cic-host', '-f', hk], check=True)
            print('host key generated: %s (+.pub; pin the .pub in known_hosts)' % hk)
    if hk:
        put(hk, 'keys/ssh_host_ed25519_key', 0o600); put(hk + '.pub', 'keys/ssh_host_ed25519_key.pub')
    if a.pools:
        os.makedirs(os.path.join(d, 'entropy'), exist_ok=True); t = int(time.time())
        for i in range(a.pools):
            p = os.path.join(d, 'entropy', 'pool.%d-%04d' % (t, i))
            with open(p, 'wb') as f: f.write(os.urandom(a.pool_size))
            os.chmod(p, 0o600)
        print('entropy: %d one-use pools x %d B (os.urandom), deleted locally after the upload' % (a.pools, a.pool_size))
    if a.p1_ref:            # P1 reference: FNV-1a 64 of three 1 MiB windows of HmiMain's text segment (start, middle, end), from
        import struct       # the analysed ELF; the unit hashes the same windows of the RUNNING HmiMain via /proc/PID/as (read-only)
        data = open(a.p1_ref, 'rb').read(); phoff, = struct.unpack_from('<I', data, 28); es, n = struct.unpack_from('<HH', data, 42)
        text = [struct.unpack_from('<8I', data, phoff + i * es) for i in range(n)]
        text = [p for p in text if p[0] == 1 and p[6] & 1][0]          # PT_LOAD, executable
        off, va, fsz = text[1], text[2], text[4]; W = 1 << 20
        rows = []
        for o in (0, (fsz // 2) & ~0xfff, fsz - W):
            h = 0xcbf29ce484222325
            for c in data[off + o: off + o + W]: h = ((h ^ c) * 0x100000001b3) & 0xffffffffffffffff
            rows.append('0x%x %d %016x' % (va + o, W, h))
        os.makedirs(os.path.join(d, 'p1'), exist_ok=True)
        open(os.path.join(d, 'p1', 'HmiMain.text'), 'w').write('\n'.join(rows) + '\n')
    rows = []
    for r, _, fs in os.walk(d):
        for fn in fs:
            rel = os.path.relpath(os.path.join(r, fn), d)
            if rel != 'MANIFEST' and not rel.startswith('entropy/'): rows.append('%d %s' % (os.path.getsize(os.path.join(r, fn)), rel))
    open(os.path.join(d, 'MANIFEST'), 'w').write('# SIZE RELPATH (entropy pools are checked on upload, not listed)\n' + '\n'.join(sorted(rows, key=lambda x: x.split()[1])) + '\n')
    print('stage built: %s' % d)
    return d

def ls_sizes(f, path):
    """{name: size} from LIST (this unit's LIST has no group column: size is field 3, as car/tools/SSH-HANDOFF.md 3 notes; the
    emulator's (same car ftpd) too).  Falls back to SIZE per file if the line shape differs."""
    out = []; f.retrlines('LIST %s' % path, out.append); res = {}
    for l in out:
        w = l.split()
        if len(w) >= 8 and w[0][0] in '-l':
            for idx in (3, 4):
                if w[idx].isdigit(): res[w[-1]] = int(w[idx]); break
    return res

def mkd_tree(f, remote_dirs):
    for d in remote_dirs:
        try: f.mkd(d)
        except ftplib.error_perm as e:
            if 'exist' not in str(e).lower(): raise

def upload(a, d=None):
    d = d or build(a)
    files = []
    for r, ds, fs in os.walk(d):
        for fn in fs: files.append(os.path.relpath(os.path.join(r, fn), d))
    dirs = sorted({os.path.dirname(x) for x in files if os.path.dirname(x)}, key=lambda x: x.count('/'))
    alld = []
    for x in dirs:
        parts = x.split('/')
        for i in range(1, len(parts) + 1):
            p = '/'.join(parts[:i])
            if p not in alld: alld.append(p)
    f = connect(a)
    try:
        mkd_tree(f, [STAGE] + [STAGE + '/' + x for x in alld])
        for rel in sorted(files, key=lambda x: (x.startswith('entropy/'), x)):
            with open(os.path.join(d, rel), 'rb') as fh: f.storbinary('STOR %s/%s' % (STAGE, rel), fh)
            mode = '755' if rel in EXEC else ('600' if rel.startswith(('keys/ssh_host_ed25519_key', 'keys/authorized_keys', 'entropy/')) and not rel.endswith('.pub') or rel == 'openssh/etc/sshd_config' else '644')
            f.sendcmd('SITE CHMOD %s %s/%s' % (mode, STAGE, rel))
        bad = 0
        for x in sorted({os.path.dirname(r) for r in files}):
            got = ls_sizes(f, STAGE + ('/' + x if x else ''))
            for rel in [r for r in files if os.path.dirname(r) == x]:
                want = os.path.getsize(os.path.join(d, rel)); g = got.get(os.path.basename(rel))
                if g is None:
                    try: g = f.size('%s/%s' % (STAGE, rel))
                    except ftplib.Error: g = None
                if g != want: bad += 1; print('SIZE MISMATCH %s: %s on the unit, %d local' % (rel, g, want))
        print('uploaded %d files to %s: %s' % (len(files), STAGE, 'all sizes verified' if not bad else '%d MISMATCH(ES)' % bad))
    finally:
        try: f.quit()
        except Exception: pass
    if bad: raise SystemExit(1)
    for rel in files:      # one-use material: no local copy survives a verified upload
        if rel.startswith('entropy/') or rel == 'keys/ssh_host_ed25519_key': os.remove(os.path.join(d, rel))
    print('next (user, in a telnet/ssh shell on the unit):\n  ksh %s/install.sh --dry-run\n  ksh %s/install.sh' % (STAGE, STAGE))
    return 0

def refill(a):
    f = connect(a); t = int(time.time()); dst = '/mnt/hbuser/cicapps/entropy'
    try:
        for i in range(a.pools):
            name = 'pool.%d-%04d' % (t, i); data = os.urandom(a.pool_size)
            f.storbinary('STOR %s/%s.tmp' % (dst, name), __import__('io').BytesIO(data))
            f.sendcmd('SITE CHMOD 600 %s/%s.tmp' % (dst, name)); f.rename('%s/%s.tmp' % (dst, name), '%s/%s' % (dst, name))
            del data
        print('refill: %d one-use pools x %d B uploaded to %s (no local copy)' % (a.pools, a.pool_size, dst))
    finally: f.quit()
    return 0

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['build', 'upload', 'refill'])
    tc = cictarget.config()
    ap.add_argument('--host', default=tc['CIC_HOST']); ap.add_argument('--ftp-port', type=int, default=int(tc['CIC_FTP_PORT']))
    ap.add_argument('--advertise', default=tc.get('CIC_FTP_ADVERTISE'), help='address sent in PORT (default: the target\'s; car: the Mac\'s own)')
    ap.add_argument('--env', default=None, help='credentials file (default: the CIC_TARGET\'s, car/tools/cictarget.py)')
    ap.add_argument('--out', default='', help='local stage dir (default: a new one under var/runs/installer)')
    ap.add_argument('--pubkey', default=''); ap.add_argument('--host-key', default=''); ap.add_argument('--gen-host-key', default='')
    ap.add_argument('--sshd-bundle', default='', help='dir with sbin/sshd libexec/sshd-session libexec/sshd-auth bin/entropy-pool etc/sshd_config '
                    '(binaries + config only; omit when the unit already has /mnt/hbuser/openssh)')
    ap.add_argument('--pools', type=int, default=200); ap.add_argument('--pool-size', type=int, default=65536)
    ap.add_argument('--p1-ref', default=os.path.join(ROOT, 'analysis/hmimain/HmiMain.elf'))
    ap.add_argument('--shim', default='AppShim.so', help='build/ file shipped as plugin/AppShim.so (fault injection: AppShimCrash.so, emulator only)')
    ap.add_argument('--with-napp', action='store_true', help='also stage the test app (emu/app napp) as cicapps/apps/napp')
    a = ap.parse_args()
    print(cictarget.describe(tc))
    if a.pool_size < 256 or a.pool_size > 16 * 1024 * 1024: raise SystemExit('--pool-size: 256 B .. 16 MiB (entropy-pool limits)')
    sys.exit({'build': lambda: (build(a), 0)[1], 'upload': lambda: upload(a), 'refill': lambda: refill(a)}[a.cmd]())

if __name__ == '__main__':
    main()
