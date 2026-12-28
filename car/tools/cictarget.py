"""Which CIC the car tools talk to: the car, or an emulated unit (docs/research/emulator/unit-notes/unit.md, "Target switch").

  CIC_TARGET unset or 'car'   the car: car/tools/cic.env (+ car/tools/cic.local.env), 169.254.199.99, ports 21/22/23/7331
  CIC_TARGET=emu              the emulated unit 'car' (cic run), through its 127.0.0.1 forwards
  CIC_TARGET=emu:NAME         the emulated unit NAME (cic run --unit NAME)

An emulated unit writes var/units/<NAME>/target.env while it runs (host, forwarded ports, the address active-mode FTP
must advertise, EMULATOR-ONLY credentials).  Nothing else changes: every tool keeps its guards, and the values are never printed.
Environment variables CIC_HOST/CIC_USER/CIC_PASS/CIC_SSH_KEY/CIC_SSH_USER/CIC_IFACE still win over the file (as before).
"""
import os, sys
_d = os.path.dirname(os.path.abspath(__file__))
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
CAR_FILES = [paths.CAR_ENV_FILE, os.path.join(paths.CAR_TOOLS, 'cic.local.env')]
CAR_DEFAULTS = {'CIC_HOST': '169.254.199.99', 'CIC_FTP_PORT': '21', 'CIC_SSH_PORT': '22', 'CIC_TELNET_PORT': '23', 'CIC_TRACE_PORT': '7331'}
OVERRIDES = ('CIC_HOST', 'CIC_USER', 'CIC_PASS', 'CIC_SSH_KEY', 'CIC_SSH_USER', 'CIC_IFACE')

def read_env(path):
    out = {}
    try:
        with open(path, errors='replace') as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln or ln.startswith('#') or '=' not in ln: continue
                k, v = ln.split('=', 1); out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        return {}
    return out

def spec():
    return (os.environ.get('CIC_TARGET') or 'car').strip()

def is_emu():
    return spec().startswith('emu')

def files():
    """the env file(s) the current target reads"""
    s = spec()
    if s == 'car': return CAR_FILES
    if not s.startswith('emu'): raise SystemExit('CIC_TARGET=%s: expected car, emu or emu:NAME' % s)
    name = s.split(':', 1)[1] if ':' in s else 'car'
    p = os.path.join(paths.UNITS, name, 'target.env')
    if not os.path.exists(p):           # an ephemeral unit (cic --ephemeral / --test): the newest one of that name
        import glob
        eph = sorted(glob.glob(os.path.join(paths.EPHEMERAL, glob.escape(name) + '-*-*', 'target.env')), key=os.path.getmtime)
        if eph: p = eph[-1]
    if not os.path.exists(p):
        raise SystemExit('CIC_TARGET=%s: emulated unit %r is not running (start it: cic run --unit %s)' % (s, name, name))
    return [p]

def config():
    """merged settings of the current target; environment wins for the classic keys"""
    cfg = dict(CAR_DEFAULTS)
    for p in files(): cfg.update(read_env(p))
    for k in OVERRIDES:
        if os.environ.get(k): cfg[k] = os.environ[k]
    cfg['CIC_TARGET'] = spec()
    return cfg

def describe(cfg=None):
    """one line for stderr: which target, never a credential"""
    cfg = cfg or config()
    if not is_emu(): return '[*] target: car %s' % cfg['CIC_HOST']
    return '[*] target: EMULATED unit (%s) via %s ftp:%s ssh:%s telnet:%s' % (cfg['CIC_TARGET'], cfg['CIC_HOST'], cfg['CIC_FTP_PORT'], cfg['CIC_SSH_PORT'], cfg['CIC_TELNET_PORT'])
