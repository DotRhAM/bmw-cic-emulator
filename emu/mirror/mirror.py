#!/usr/bin/env python3
"""emu/mirror/mirror.py -- shadow-mode mirror: real CIC data (live from the car, or recorded) -> the QEMU emulator, READ-ONLY toward the car.

Notes: emu/mirror-notes/mirror.md (architecture, evidence labels), emu/mirror-notes/live-runbook.md (the live session, user present).

  mirror.py replay SRC.. [--speed X] [--out SESSION] [--port P]     feed recorded files into an emulator listening on the host pipe
  mirror.py car [--seconds N] [--trace car|mac|off] [--out SESSION]   live: run the READ-ONLY tap p_mirror on the car over ssh, record
  mirror.py report SESSION [--json OUT]                               decode a recorded session: state, ch2, ch4, replaced fake values
  mirror.py selftest                                                  offline checks (no emulator, no car)

SRC (replay): a session file (*.mirror, written by this tool), a :7331 trace log (private/captures/cic7331-*.log, knob-rot.log ...), or a p_ch4
--hexall dump; prefix 'ch2:' / 'ch4:' / 'most:' / 'session:' to force the kind; suffix '@H:MM:SS.mmm-H:MM:SS.mmm' cuts a 7331 log to a
time window.  All sources start together; each keeps its own original timing (x --speed).

Toward the car this program only ever (a) RECEIVES: the stdout of `ssh ... p_mirror` (ssh started with stdin=/dev/null, -n -T) and/or
a TCP connection to :7331 that is never written to (RxSocket has no send method), and (b) runs ONE fixed remote command, built here from
integers and checked by probes/connect.py's guard.  Nothing the emulated HMI sends is forwarded anywhere: the host pipe toward the
emulator is write-only from this side and the guest end (mirror-rx) never transmits.
"""
import argparse, json, os, re, socket, subprocess, sys, threading, time, collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '../../emulator')); import paths
ROOT = paths.ROOT
HOSTPIPE_ADDR = 0x06400000          # cic-hostpipe of the mirror (AA uses 0x06000000 / 0x06100000 / 0x06200000)
DEFAULT_PORT = 15302
CAR_HOST = '169.254.199.99'
TRACE_PORT = 7331
P_MIRROR_REMOTE = '/tmp/p_mirror'   # EPHEMERAL location on the car (RAM, /dev/shmem)
MAX_MST = 240                       # payload bytes per mirror state entry (fake-mtp MST_PL 256, inject line 2048)
MAX_HEX = 600                       # payload bytes forwarded with 'hex' when too long for 'mst'

# ------------------------------------------------------------------------------------------------------------------------------
# MOST trace lines (:7331): '[05:00=>HMI 0:57:26.327] 0x220 0xC - (0008) 00 00 01 01 00 00 01 00 ........'
MOST_RE = re.compile(r'\[([0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}|HMI)=>([0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}|HMI) (\d+):(\d+):(\d+)\.(\d+)\] '
                     r'0x([0-9A-Fa-f]+) 0x([0-9A-Fa-f]+) - \((\d+)\)((?: [0-9A-Fa-f]{2})*)')

class Most:
    __slots__ = ('src', 'dst', 'ts', 'fkt', 'op', 'pl', 'line')
    def __init__(s, src, dst, ts, fkt, op, pl, line):
        s.src, s.dst, s.ts, s.fkt, s.op, s.pl, s.line = src, dst, ts, fkt, op, pl, line
    @staticmethod
    def parse(line):
        m = MOST_RE.match(line.strip())
        if not m: return None
        def fbi(x): return None if x == 'HMI' else tuple(int(v, 16) for v in x.split(':'))
        ts = int(m.group(3)) * 3600 + int(m.group(4)) * 60 + int(m.group(5)) + int(m.group(6)) / 1000.0
        pl = bytes(int(x, 16) for x in m.group(10).split())
        n = int(m.group(9))
        return Most(fbi(m.group(1)), fbi(m.group(2)), ts, int(m.group(7), 16), int(m.group(8), 16), pl[:n], line.rstrip('\n'))
    @property
    def to_hmi(s): return s.dst is None and s.src is not None
    @property
    def from_hmi(s): return s.src is None and s.dst is not None

def telegram(fb, inst, fkt, op, pl):
    """fake-mtp downstream MOST telegram (type 2, devid 0100, as send_tel())"""
    n = 12 + len(pl)
    return bytes([n >> 8, n & 255, 2, 0, 1, 0, fb, inst, fkt >> 8, fkt & 255, op & 15, 0]) + bytes(pl)

# ------------------------------------------------------------------------------------------------------------------------------
# ch4 frames (docs/CH4-WIRE-FORMAT.md, out/gfx/p_ch4_main.c): [seq][cnt] L b1 b2 src inst FktID16 FBlock b8 plen b10 b11 payload FA DE
def ch4_frames(b):
    """yield (src_fb, src_inst, fkt, fblock, payload) for every well-framed message in one read(); same predicate as p_ch4"""
    i = 0; out = []
    while i + 14 <= len(b):
        for base in (2, 0):
            j = i + base
            if j + 12 > len(b): continue
            plen = b[j + 9]
            if plen > 244 or b[j] != plen + 11 or (b[j + 5] >> 4) != 0: continue
            e = j + 12 + plen
            if e + 2 > len(b) or b[e] != 0xFA or b[e + 1] != 0xDE: continue
            out.append((b[j + 3], b[j + 4], (b[j + 5] << 8) | b[j + 6], b[j + 7], bytes(b[j + 12:e])))
            i = e + 2; break
        else:
            i += 1
    return out

# ch2 (docs/CH5-CH2-PROTOCOL-ANALYSIS.md s.4): 9-byte frames 'id:u8 sub:u8 payload[7]' (INFERRED layout; meaning UNKNOWN)
def ch2_decode(b):
    if len(b) != 9: return {'len': len(b), 'note': 'not the 9-byte shape seen so far'}
    return {'id': b[0], 'sub': b[1], 'w23': (b[2] << 8) | b[3], 'w45': (b[4] << 8) | b[5], 'w67': (b[6] << 8) | b[7], 'tail': b[8]}

# ------------------------------------------------------------------------------------------------------------------------------
# The fakes the emulator answers with today (what real data can replace): startup queue, -R rules, nm_bootstrap, controller model.
def baseline():
    """{(fb, inst, fkt): (payload bytes, origin)}"""
    base = {}
    q = os.path.join(paths.CARFS, 'hmi/mtp-queue.txt'); probed = False
    try:
        for l in open(q):
            if l.startswith('#'):
                if 'probed' in l: probed = True
                continue
            b = bytes(int(x, 16) for x in l.split())
            if len(b) >= 12 and b[2] == 2 and (b[10] & 15) == 0xC:
                base[(b[6], b[7], (b[8] << 8) | b[9])] = (b[12:], 'startup queue, PROBED (mkmtpqueue.py extra)' if probed else 'startup queue (first value in private/captures/)')
    except OSError: pass
    try:
        for l in open(os.path.join(paths.GUEST_FAKES, 'mtp/rules/cic-most.txt')):
            w = l.split('#')[0].split()
            if len(w) >= 4 and w[0] == 'stat':
                base[(int(w[1], 16), int(w[2], 16), int(w[3], 16))] = (bytes(int(x, 16) for x in w[4:]), "cic-most.txt 'stat' rule (default)")
    except OSError: pass
    base[(0x6F, 1, 0x400)] = (b'\x01', 'cic-play nm_bootstrap, PROBED (Monitor status)')
    base[(0xD1, 2, 0x432)] = (b'\x01', 'cic-play nm_bootstrap, PROBED (UserMonitorControl)')
    base[(0x02, 0, 0xA00)] = (b'\x02', 'cic-play nm_bootstrap (NetworkMaster Configuration OK)')
    base[(0xE5, 1, 0xC10)] = (b'\x01\x1d\x00\x80\x00\x1e\x00', 'fake-mtp -i controller model (neutral position)')
    base[(0xE5, 0x0F, 0xC06)] = (b'\x01\x0a\x00\x01', 'fake-mtp -i controller model (alive, every 2 s)')
    return base

def hx(b): return ''.join('%02X' % x for x in b)

# ------------------------------------------------------------------------------------------------------------------------------
class Model:
    """latest-status-wins state + translation of car records into emulator commands"""
    E5_DROP = {(0xE5, 1, 0xC30), (0xE5, 1, 0xC31), (0xE5, 0x0F, 0xC06), (0xE5, 0x0F, 0xC05)}   # acks/keep-alive the fake answers itself
    def __init__(s, knob_src='most'):
        s.state = {}                                   # (fb, inst, fkt) -> {'pl', 'n', 'first', 'last', 'first_pl'}
        s.cnt = collections.Counter(); s.hmi_req = collections.Counter(); s.skipped = collections.Counter()
        s.knob_src = knob_src; s.prev_pos = None; s.rot_events = []; s.ctrl_events = []
        s.ch2 = []; s.ch2_last = None; s.ch2_changes = []; s.ch4_fam = collections.Counter(); s.ch4_reads = 0
        s.e0 = []                                      # (t, fkt, payload) of E0:00 statuses, for the ch2 correlation
    # -- MOST --
    def most(s, m, t):
        """-> list of (kind, cmd): kind 'state' (store-only form available) or 'fwd' (forward-only)"""
        out = []
        if m.from_hmi:
            s.cnt['hmi_sent'] += 1; s.hmi_req[(m.dst, m.fkt, m.op)] += 1
            if m.dst == (0xE5, 1) and m.fkt == 0xC30 and m.op == 0 and len(m.pl) >= 8:
                s.prev_pos = (m.pl[6] << 8) | m.pl[7]           # the controller restarts counting from the config's start position
            return out
        if not m.to_hmi: s.cnt['other'] += 1; return out
        fb, inst = m.src; key = (fb, inst, m.fkt)
        if fb == 0xE5:
            s.cnt['controller'] += 1
            if s.knob_src != 'most' or key in s.E5_DROP: return out
            return s._ctrl(key, m.op, m.pl, t)
        if m.op != 0xC:
            s.cnt['not_status'] += 1; s.skipped['op %X (answer to the real HMI, not forwarded)' % m.op] += 1; return out
        s.cnt['status'] += 1
        if fb == 0xE0: s.e0.append((t, m.fkt, m.pl))
        st = s.state.get(key)
        if st is None: st = s.state[key] = {'pl': m.pl, 'n': 0, 'first': t, 'last': t, 'first_pl': m.pl, 'changes': 0}
        elif st['pl'] != m.pl: st['changes'] += 1
        st['pl'] = m.pl; st['n'] += 1; st['last'] = t
        if len(m.pl) <= MAX_MST: out.append(('state', key))
        elif len(m.pl) <= MAX_HEX: out.append(('fwd', 'hex ' + ' '.join('%02X' % x for x in telegram(fb, inst, m.fkt, 0xC, m.pl))))
        else: s.skipped['status payload > %d bytes (not forwarded)' % MAX_HEX] += 1
        return out
    def _ctrl(s, key, op, pl, t):
        fb, inst, fkt = key
        if key == (0xE5, 1, 0xC10) and len(pl) >= 5:
            pos = (pl[3] << 8) | pl[4]
            if s.prev_pos is None: d = pos - 0x7FFF if abs(pos - 0x7FFF) <= 4 else 0     # first detent after a config (INFERRED)
            else: d = ((pos - s.prev_pos + 0x8000) & 0xFFFF) - 0x8000
            s.prev_pos = pos
            if d == 0 or abs(d) > 16: return []
            s.rot_events.append((t, d)); s.ctrl_events.append((t, 'rot %d' % d))
            return [('fwd', 'rot %d' % d)]
        s.ctrl_events.append((t, 'C20 %s' % hx(pl) if fkt == 0xC20 else 'E5 %03X' % fkt))
        return [('fwd', 'hex ' + ' '.join('%02X' % x for x in telegram(fb, inst, fkt, op, pl)))]
    # -- raw channels --
    def ch(s, ch, data, t):
        if ch == 4:
            s.ch4_reads += 1
            fr = ch4_frames(data)
            for sf, si, fkt, fbk, pl in fr:
                s.ch4_fam[(sf, si, fkt, len(pl))] += 1
            if s.knob_src == 'ch4':
                out = []
                for sf, si, fkt, fbk, pl in fr:
                    if (sf, si) == (0xE5, 1) and (0xE5, 1, fkt) not in s.E5_DROP: out += s._ctrl((0xE5, 1, fkt), 0xC, pl, t)
                return out
        elif ch == 2:
            s.ch2.append((t, data))
            if s.ch2_last is not None and data != s.ch2_last: s.ch2_changes.append((t, s.ch2_last, data))
            s.ch2_last = data
        return []

# ------------------------------------------------------------------------------------------------------------------------------
class Feeder:
    """host end of the mirror's cic-hostpipe: QEMU connects here (chardev socket, reconnect); we only ever WRITE lines to it"""
    def __init__(s, port):
        s.port = port; s.conn = None; s.lk = threading.Lock(); s.sent = 0; s.lines = []; s.connected_ev = threading.Event()
        s.srv = socket.socket(); s.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.srv.bind(('127.0.0.1', port)); s.srv.listen(2)
        threading.Thread(target=s._acc, daemon=True).start()
    def _acc(s):
        while True:
            try: c, _ = s.srv.accept()
            except OSError: return
            with s.lk:
                if s.conn:
                    try: s.conn.close()
                    except OSError: pass
                s.conn = c; s.connected_ev.set()
                if getattr(s, 'skip_backlog_once', False): s.skip_backlog_once = False      # restored from a boot snapshot: the guest has it
                else:
                    for l in s.lines: s._w(l)          # replay the backlog to the new connection (the guest's files start empty)
    def _w(s, l):
        try: s.conn.sendall(l.encode() + b'\n'); s.sent += 1
        except OSError: s.conn = None
    def line(s, l, keep=True):
        with s.lk:
            if keep: s.lines.append(l)
            if s.conn: s._w(l)
    def reset_backlog(s):
        with s.lk: s.lines = []
    def close(s):
        try: s.srv.close()
        except OSError: pass
        with s.lk:
            if s.conn:
                try: s.conn.close()
                except OSError: pass

# ------------------------------------------------------------------------------------------------------------------------------
# Car-facing transports.  RECEIVE ONLY.
class RxSocket:
    """a TCP connection that can only receive: there is no send/sendall/write here, and the socket object is private"""
    def __init__(s, host, port, timeout=6.0):
        s.__s = socket.create_connection((host, port), timeout=timeout); s.__s.settimeout(1.0)
    def recv(s, n=4096):
        try: return s.__s.recv(n)
        except socket.timeout: return None
    def close(s):
        try: s.__s.close()
        except OSError: pass

def read_cfg():
    """config/cic.env (parsed, never sourced; environment wins) -- same keys as bench/cic-capture.sh; values are never printed"""
    cfg = {}
    p = os.path.join(paths.CONFIG, 'cic.env')
    try:
        for l in open(p):
            m = re.match(r'^([A-Z_]+)=(.*)$', l.strip())
            if m: cfg[m.group(1)] = m.group(2).strip('"\'')
    except OSError: pass
    for k in ('CIC_HOST', 'CIC_SSH_USER', 'CIC_USER', 'CIC_SSH_KEY'):
        if os.environ.get(k): cfg[k] = os.environ[k]
    return cfg

def car_remote_cmd(seconds, trace):
    """the ONE remote command this tool runs on the car; built from integers only"""
    seconds = int(seconds)
    if not 1 <= seconds <= 3600: raise ValueError('seconds 1..3600')
    return 'export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib; %s -s %d -c 4,2%s' % (P_MIRROR_REMOTE, seconds, ' -t' if trace else '')

def guard_check(cmd):
    """probes/connect.py guard() (CLAUDE.md s.5 halt triggers, read-only classification); refuse if it refuses"""
    import importlib.util
    try:
        sp = importlib.util.spec_from_file_location('cicconnect', os.path.join(paths.PROBES, 'connect.py'))
        m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
        r = m.guard(cmd)
        ok = r[0] if isinstance(r, tuple) else bool(r)
        why = r[1] if isinstance(r, tuple) and len(r) > 1 else ''
    except SystemExit as e:
        ok, why = False, 'guard exited %s' % e
    except Exception as e:
        ok, why = None, 'guard unavailable (%s); own check used' % type(e).__name__
    bad = re.search(r'/dev/fs0|fs0p|flashit|devf-generic|mount\s+-u|mkqnx6fs|chkfsys|chkqnx6fs|rm\s+-rf|\bslay\b|\bkill\b|reboot|shutdown|'
                    r'poweroff|\bdd\s|HBpersistence|EFS_RO|NO_HMI_WATCHDOG|procnto|>', cmd)
    if bad: return False, 'halt trigger %r' % bad.group(0)
    return (True if ok is None else ok), why

def ssh_argv(cfg, remote):
    host = cfg.get('CIC_HOST') or CAR_HOST
    user = cfg.get('CIC_SSH_USER') or cfg.get('CIC_USER') or 'root'
    key = cfg.get('CIC_SSH_KEY') or os.path.join(paths.CONFIG, 'cic_client_ed25519')
    return ['/usr/bin/ssh', '-n', '-T', '-i', key, '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', '-o', 'BatchMode=yes',
            '-o', 'ConnectTimeout=10', '-o', 'LogLevel=ERROR', '-o', 'IdentitiesOnly=yes', '-o', 'ServerAliveInterval=5',
            '-o', 'ServerAliveCountMax=6', '%s@%s' % (user, host), remote]

class CarPipe:
    """runs a command whose stdout is p_mirror's record stream (ssh to the car, or any stand-in); stdin is /dev/null"""
    def __init__(s, argv, sink):
        s.p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        s.sink = sink; s.lines = 0; s.info = []
        threading.Thread(target=s._rd, daemon=True).start()
        threading.Thread(target=s._err, daemon=True).start()
    def _rd(s):
        for raw in iter(s.p.stdout.readline, b''):
            l = raw.decode('latin1').rstrip('\r\n'); s.lines += 1
            w = l.split(' ', 5)
            if l.startswith('PMIR R ') and len(w) >= 6:
                try: s.sink.ch(int(w[2]), bytes.fromhex(w[5]), car_ts=w[3])
                except ValueError: s.sink.info('bad record: ' + l[:80])
            elif l.startswith('PMIR T ') and len(w) >= 4:
                s.sink.most_line(l.split(' ', 3)[3], car_ts=w[2])
            elif l.startswith('PMIR I '):
                s.info.append(l[7:]); s.sink.info('car: ' + l[7:])
            elif l.strip():
                s.sink.info('car(other): ' + l[:120])
        s.sink.info('car stream ended rc=%s' % s.p.wait())
    def _err(s):
        for raw in iter(s.p.stderr.readline, b''): s.sink.info('car stderr: ' + raw.decode('latin1').rstrip()[:200])
    def stop(s):
        if s.p.poll() is None:
            s.p.terminate()
            try: s.p.wait(5)
            except subprocess.TimeoutExpired: s.p.kill()

class TraceTcp:
    """the :7331 trace read from the Mac: a receive-only TCP connection"""
    def __init__(s, host, port, sink):
        s.sink = sink; s.stop_ev = threading.Event(); s.sock = RxSocket(host, port); s.lines = 0
        threading.Thread(target=s._rd, daemon=True).start()
    def _rd(s):
        buf = b''
        while not s.stop_ev.is_set():
            d = s.sock.recv(4096)
            if d is None: continue
            if not d: s.sink.info('trace port closed'); break
            buf += d
            while b'\n' in buf:
                l, buf = buf.split(b'\n', 1); s.lines += 1; s.sink.most_line(l.decode('latin1').rstrip('\r'))
        s.sock.close()
    def stop(s): s.stop_ev.set()

# ------------------------------------------------------------------------------------------------------------------------------
# Replay sources
def _tparse(x):
    h, m, r = x.split(':'); return int(h) * 3600 + int(m) * 60 + float(r)

def load_source(spec, ch4_interval=0.065):
    """-> list of (t_rel_s, kind, payload): kind 'most' (line), 'ch' ((ch, bytes)), 'info'"""
    kind = None
    m = re.match(r'^(ch2|ch4|most|session):(.*)$', spec)
    if m: kind, spec = m.group(1), m.group(2)
    win = None
    m = re.match(r'^(.*)@(\d+:\d+:[\d.]+)-(\d+:\d+:[\d.]+)$', spec)
    if m: spec, win = m.group(1), (_tparse(m.group(2)), _tparse(m.group(3)))
    txt = open(spec, errors='replace').read().splitlines()
    if kind is None:
        if txt and txt[0].startswith('# cic-mirror session'): kind = 'session'
        elif any(l.startswith('PCH4 hex') for l in txt[:20]): kind = 'ch4'
        else: kind = 'most'
    recs = []
    if kind == 'session':
        for l in txt:
            if l.startswith('#') or not l.strip(): continue
            t, k, rest = l.split(' ', 2)
            if k == 'M': recs.append((float(t), 'most', rest))
            elif k.startswith('C'):
                _cts, h = rest.split(' ', 1); recs.append((float(t), 'ch', (int(k[1:]), bytes.fromhex(h))))
    elif kind == 'most':
        t0 = None
        for l in txt:
            mm = Most.parse(l)
            if not mm: continue
            if win and not (win[0] <= mm.ts <= win[1]): continue
            if t0 is None: t0 = mm.ts
            recs.append((mm.ts - t0, 'most', l))
    else:                                              # p_ch4 --hexall dump: one group per 'PCH4 hexread' (t= ms if present)
        ch = 2 if kind == 'ch2' else 4; cur = None; i = 0
        for l in txt:
            if l.startswith('PCH4 hexread'):
                mt = re.search(r' t=(\d+)', l)
                cur = [float(mt.group(1)) / 1000 if mt else i * ch4_interval, bytearray()]; recs.append(cur); i += 1
            elif l.startswith('PCH4 hex ') and cur is not None:
                cur[1] += bytes(int(x, 16) for x in l[9:].split())
        recs = [(t, 'ch', (ch, bytes(b))) for t, b in recs]
    return recs

class Replay:
    def __init__(s, specs, sink, speed=1.0, ch4_interval=0.065):
        s.sink = sink; s.speed = speed; s.srcs = [(sp, load_source(sp, ch4_interval)) for sp in specs]
        s.done = threading.Event(); s.stop_ev = threading.Event(); s.progress = 0
    def initial_most(s):
        """the first status of every function in the recordings = the state the car had when the recording started"""
        out = []; seen = set()
        for _sp, recs in s.srcs:
            for t, k, p in recs:
                if k != 'most': continue
                m = Most.parse(p)
                if m and m.to_hmi and m.op == 0xC and m.src[0] != 0xE5 and (m.src, m.fkt) not in seen:
                    seen.add((m.src, m.fkt)); out.append(p)
        return out
    def start(s):
        allr = sorted(((t, i, k, p) for i, (_sp, recs) in enumerate(s.srcs) for t, k, p in recs), key=lambda x: (x[0], x[1]))
        def run():
            t0 = time.time()
            for t, _i, k, p in allr:
                d = t0 + t / s.speed - time.time()
                if d > 0 and s.stop_ev.wait(d): break
                if k == 'most': s.sink.most_line(p)
                elif k == 'ch': s.sink.ch(p[0], p[1])
                s.progress += 1
            s.done.set(); s.sink.info('replay finished (%d records)' % s.progress)
        threading.Thread(target=run, daemon=True).start()
    def stop(s): s.stop_ev.set()

# ------------------------------------------------------------------------------------------------------------------------------
class Bridge:
    """sink of every source: records the session, keeps the model, feeds the emulator (prime = store only; live = forward)"""
    def __init__(s, out=None, port=None, knob_src='most', echo=False):
        s.t0 = time.time(); s.model = Model(knob_src); s.lk = threading.Lock(); s.live = False; s.echo = echo
        s.feeder = Feeder(port) if port else None
        s.rec = open(out, 'w') if out else None; s.out = out
        if s.rec: s.rec.write('# cic-mirror session v1 start=%s (emu/mirror/mirror.py; t = host seconds since start)\n' % time.strftime('%Y-%m-%dT%H:%M:%S'))
        s.infos = []; s.fwd = collections.Counter(); s.sources = []
    def _t(s): return time.time() - s.t0
    def _recw(s, l):
        if s.rec: s.rec.write(l + '\n'); s.rec.flush()
    def info(s, txt):
        with s.lk:
            s.infos.append((s._t(), txt)); s._recw('%.3f I %s' % (s._t(), txt))
        if s.echo: print('[mirror] ' + txt, flush=True)
    def _emit(s, outs):
        for kind, x in outs:
            if kind == 'state':
                fb, inst, fkt = x; pl = s.model.state[x]['pl']
                if s.live: s._feed('M mst %02X %02X %03X C %s' % (fb, inst, fkt, hx(pl))); s.fwd['mst (store+forward)'] += 1
                else: s._feed('M mss %02X %02X %03X %s' % (fb, inst, fkt, hx(pl))); s.fwd['mss (store only, before live)'] += 1
            elif kind == 'fwd' and s.live:
                s._feed('M ' + x); s.fwd[x.split()[0]] += 1
    def _feed(s, l):
        if s.feeder: s.feeder.line(l)
    def most_line(s, line, car_ts=None):
        t = s._t(); line = line.replace('\r', '').strip()      # the trace server starts lines with CR ('\r[E5:01=>HMI ...]\n')
        if not line: return
        with s.lk:
            s._recw('%.3f M %s' % (t, line))
            m = Most.parse(line)
            if not m: s.model.cnt['unparsed'] += 1; return
            s._emit(s.model.most(m, t))
    def ch(s, ch, data, car_ts=None):
        t = s._t()
        with s.lk:
            s._recw('%.3f C%d %s %s' % (t, ch, car_ts or '-', data.hex()))
            outs = s.model.ch(ch, data, t)
            if ch == 4 and s.feeder: s._feed('C ' + data.hex()); s.fwd['ch4 raw'] += 1
            s._emit(outs)
    def prime(s, lines):
        """state the car had before we attached (replay: first values of the recording) -> store only"""
        for l in lines: s.most_line(l)
    def go_live(s):
        """the emulated HMI is up: forward the latest value of every function once, then stream"""
        with s.lk:
            s.live = True
            for key, st in s.model.state.items():
                if len(st['pl']) <= MAX_MST:
                    s._feed('M mst %02X %02X %03X C %s' % (key[0], key[1], key[2], hx(st['pl']))); s.fwd['mst snapshot'] += 1
        s.info('live: snapshot of %d functions forwarded' % len(s.model.state))
    def stats_probe(s): s._feed('S')
    def mdump(s): s._feed('M mdump')
    def stop(s):
        for x in s.sources:
            try: x.stop()
            except Exception: pass
        if s.feeder: s.feeder.close()
        if s.rec: s.rec.close(); s.rec = None
    # ---- report ----
    def report(s, mtp_log_text=None):
        md = s.model; base = baseline(); rows = []
        for key, (bpl, origin) in sorted(base.items()):
            st = md.state.get(key)
            if key[0] == 0xE5:
                if key in Model.E5_DROP:
                    rows.append({'fblock': '%02X.%02X' % key[:2], 'fkt': '%03X' % key[2], 'fake': hx(bpl), 'origin': origin, 'car': None,
                                 'verdict': "not replaced: the fake answers the emulated HMI's own handshake / keep-alive"})
                    continue
                tag = 'rot' if key[2] == 0xC10 else 'C20' if key[2] == 0xC20 else 'E5 %03X' % key[2]
                ev = [e for e in md.ctrl_events if e[1].startswith(tag)]
                rows.append({'fblock': '%02X.%02X' % key[:2], 'fkt': '%03X' % key[2], 'fake': hx(bpl), 'origin': origin,
                             'car': '%d car events' % len(ev) if ev else None,
                             'verdict': 'driven by the car events' if ev else 'no car event in this session'})
                continue
            if st is None: v = 'no car value in this session (fake stays)'
            elif st['pl'] == bpl: v = 'confirmed (car value == fake)'
            elif len(st['pl']) > MAX_HEX: v = 'car value differs, NOT forwarded (%d B > %d)' % (len(st['pl']), MAX_HEX)
            elif len(st['pl']) > MAX_MST: v = 'REPLACED by car value (forwarded; too long for the fake-mtp store)'
            else: v = 'REPLACED by car value'
            rows.append({'fblock': '%02X.%02X' % key[:2], 'fkt': '%03X' % key[2], 'fake': hx(bpl) or '(empty)', 'origin': origin,
                         'car': (hx(st['pl']) or '(empty)') if st else None, 'verdict': v})
        extra = [{'fblock': '%02X.%02X' % k[:2], 'fkt': '%03X' % k[2], 'car': hx(v['pl']), 'n': v['n'], 'changes': v['changes']}
                 for k, v in sorted(md.state.items()) if k not in base]
        corr = []
        for t, a, b in md.ch2_changes:
            near = [(round(te - t, 3), '%03X' % f, hx(p)) for te, f, p in md.e0 if abs(te - t) <= 0.3]
            corr.append({'t': round(t, 3), 'from': a.hex(), 'to': b.hex(), 'E0:00 statuses within 300 ms': near})
        r = {'session': s.out, 'duration_s': round(s._t(), 1), 'counts': dict(md.cnt), 'forwarded': dict(s.fwd), 'skipped': dict(md.skipped),
             'state_functions': len(md.state), 'fake_values': rows, 'car_functions_without_a_fake': extra,
             'controller': {'events': len(md.ctrl_events), 'rot_events': len(md.rot_events), 'net_detents': sum(d for _, d in md.rot_events)},
             'ch4': {'reads': md.ch4_reads, 'families': {'%02X:%02X fkt %03X plen %d' % k: n for k, n in md.ch4_fam.most_common(20)}},
             'ch2': {'frames': len(md.ch2), 'distinct': sorted({d.hex() for _, d in md.ch2}),
                     'decoded_first': ch2_decode(md.ch2[0][1]) if md.ch2 else None, 'changes': corr,
                     'can_mapping': 'none: no CAN id is identified in any ch2 frame and the :7331 trace carries no C9.00 traffic; '
                                    'ch2 is recorded and decoded only (emu/mirror-notes/mirror.md s.5)'},
             'real_hmi_requests': {'%s fkt %03X op %X' % ('%02X:%02X' % k[0], k[1], k[2]): n for k, n in md.hmi_req.most_common(25)}}
        if mtp_log_text is not None:
            ans = re.findall(r'MTP info mirror answer (\w+) ([0-9A-F]{2}\.[0-9A-F]{2}) fkt ([0-9A-F]{3})', mtp_log_text)
            ruled = re.findall(r'MTP info mirror: stat rule ([0-9A-F]{2}\.[0-9A-F]{2}) fkt ([0-9A-F]{3}) now carries', mtp_log_text)
            r['emulator'] = {'mirror_answers': ['%s %s fkt %s' % a for a in ans], 'stat_rules_now_car_value': sorted({'%s fkt %s' % x for x in ruled})}
        return r

def report_text(r):
    L = ['session %s, %.1f s' % (r['session'], r['duration_s']), 'counts %s' % r['counts'], 'forwarded %s' % r['forwarded']]
    if r['skipped']: L.append('skipped %s' % r['skipped'])
    L.append('fake values the emulator uses today vs this session:')
    for x in r['fake_values']:
        L.append('  %-5s %-4s fake=%-20s car=%-20s %s  [%s]' % (x['fblock'], x['fkt'], (x['fake'] or '-')[:20], (x['car'] or '-')[:20], x['verdict'], x['origin']))
    L.append('car functions with no fake at all (now served from the mirror state): %d' % len(r['car_functions_without_a_fake']))
    for x in r['car_functions_without_a_fake'][:40]:
        L.append('  %-5s %-4s %s (n=%d, changes=%d)' % (x['fblock'], x['fkt'], x['car'][:48], x['n'], x['changes']))
    L.append('controller %s' % r['controller']); L.append('ch4 %s' % r['ch4'])
    L.append('ch2 frames=%d distinct=%s changes=%d' % (r['ch2']['frames'], r['ch2']['distinct'], len(r['ch2']['changes'])))
    L.append('ch2 mapping: ' + r['ch2']['can_mapping'])
    if 'emulator' in r: L.append('emulator: %s' % r['emulator'])
    return '\n'.join(L)

def qemu_args(port):
    return ['-chardev', 'socket,id=mirror,host=127.0.0.1,port=%d,reconnect-ms=200' % port, '-device', 'cic-hostpipe,chardev=mirror,addr=0x%08x' % HOSTPIPE_ADDR]

GUEST_CMD = 'CH4OPTS="-I /dev/shmem/ch4inj"; /usr/bin/mirror-rx -a %x &' % HOSTPIPE_ADDR   # typed by cic-play before /etc/cic.sh

class Session:
    """what cic-play --mirror uses: spec 'car' (live, read-only tap over ssh) or comma-separated replay sources"""
    def __init__(s, spec, port=DEFAULT_PORT, out=None, knob='most', speed=1.0, seconds=600, trace='car', echo=True, car_cmd=''):
        s.spec = spec; s.port = port; s.rp = None; s.cp = None; s.started = False
        if not out: out = os.path.join(paths.RUNS, 'mirror-sessions', time.strftime('%Y%m%dT%H%M%S') + '.mirror')
        os.makedirs(os.path.dirname(out), exist_ok=True)
        s.br = Bridge(out=out, port=port, knob_src=knob, echo=echo)
        if spec == 'car':
            if car_cmd: argv = ['/bin/sh', '-c', car_cmd]
            else:
                remote = car_remote_cmd(seconds, trace == 'car'); ok, why = guard_check(remote)
                if not ok: raise SystemExit('mirror: remote command REFUSED by the guard: %s' % why)
                argv = ssh_argv(read_cfg(), remote)
            s.cp = CarPipe(argv, s.br); s.br.sources.append(s.cp)
            if trace == 'mac' and not car_cmd:
                try: s.br.sources.append(TraceTcp(read_cfg().get('CIC_HOST') or CAR_HOST, TRACE_PORT, s.br))
                except OSError as e: s.br.info('trace port: %s' % e)
        else:
            s.rp = Replay([x for x in spec.split(',') if x], s.br, speed=speed); s.br.sources.append(s.rp)
            s.br.prime(s.rp.initial_most())
    def qemu_args(s): return qemu_args(s.port)
    def live(s):
        """call when the emulated HMI is up (after nm_bootstrap); again after an emulated IOC reset (re-sends the snapshot)"""
        s.br.go_live()
        if s.rp and not s.started: s.started = True; s.rp.start()
    def stop(s, mtp_log_text=None):
        s.br.stop(); return s.br.report(mtp_log_text)

# ------------------------------------------------------------------------------------------------------------------------------
def selftest():
    ok = True
    def C(n, c, x=''):
        nonlocal ok; ok &= bool(c); print('%s %s %s' % ('PASS' if c else 'FAIL', n, x))
    m = Most.parse('[05:00=>HMI 0:57:26.327] 0x220 0xC - (0008) 00 00 01 01 00 00 01 00 ........')
    C('parse 7331 line', m and m.src == (5, 0) and m.fkt == 0x220 and m.pl == bytes([0, 0, 1, 1, 0, 0, 1, 0]))
    m = Most.parse('[HMI=>24:0b 1:20:08.287] 0x120 0x0 - (0004) 01 10 01 01 ....')
    C('parse lowercase FBlock', m and m.dst == (0x24, 0x0B))
    fr = ch4_frames(bytes.fromhex('c80112010 2e5010c100c00070600011d4f80001e00fade'.replace(' ', '')))
    C('ch4 frame (FINDINGS sample)', fr == [(0xE5, 1, 0xC10, 0x0C, bytes.fromhex('011d4f80001e00'))], str(fr))
    md = Model(); md.prev_pos = 0x7FFF
    o = md._ctrl((0xE5, 1, 0xC10), 0xC, bytes.fromhex('011d5480001e00'), 0) + md._ctrl((0xE5, 1, 0xC10), 0xC, bytes.fromhex('011d5580011e00'), 0)
    C('knob position -> rot deltas', [x[1] for x in o] == ['rot 1', 'rot 1'], str(o))
    o = md._ctrl((0xE5, 1, 0xC10), 0xC, bytes.fromhex('011d567fff1e00'), 0)
    C('knob back two detents', [x[1] for x in o] == ['rot -2'], str(o))
    C('remote command is fixed and guarded', guard_check(car_remote_cmd(300, True))[0] is True, car_remote_cmd(300, True))
    C('guard refuses a halt trigger', guard_check('slay HmiMain')[0] is False)
    print('selftest %s' % ('OK' if ok else 'FAILED')); return 0 if ok else 1

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd')
    r = sp.add_parser('replay'); r.add_argument('src', nargs='+'); r.add_argument('--speed', type=float, default=1.0)
    c = sp.add_parser('car'); c.add_argument('--seconds', type=int, default=600); c.add_argument('--trace', choices=['car', 'mac', 'off'], default='car')
    c.add_argument('--car-cmd', default='', help='instead of ssh: a local command producing p_mirror records (tests)')
    for x in (r, c):
        x.add_argument('--out', default=''); x.add_argument('--port', type=int, default=0, help='feed an emulator on this host-pipe port (0 = record only)')
        x.add_argument('--knob-src', choices=['most', 'ch4'], default='most'); x.add_argument('--json', default='')
        x.add_argument('--live-after', type=float, default=0, help='switch from store-only to forwarding after N s (standalone use)')
    rp = sp.add_parser('report'); rp.add_argument('session'); rp.add_argument('--json', default='')
    sp.add_parser('selftest')
    a = ap.parse_args()
    if a.cmd == 'selftest': return selftest()
    if a.cmd == 'report':
        br = Bridge(); rp = Replay(['session:' + a.session], br, speed=1e9); rp.start(); rp.done.wait()
        rr = br.report(); rr['session'] = a.session; print(report_text(rr))
        if a.json: json.dump(rr, open(a.json, 'w'), indent=1)
        return 0
    if a.cmd not in ('replay', 'car'): ap.print_help(); return 2
    out = a.out or os.path.join(paths.RUNS, 'mirror-sessions', time.strftime('%Y%m%dT%H%M%S') + '-%s.mirror' % a.cmd)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    br = Bridge(out=out, port=a.port or None, knob_src=a.knob_src, echo=True)
    if a.cmd == 'replay':
        rp = Replay(a.src, br, speed=a.speed); br.sources.append(rp); br.prime(rp.initial_most())
        if a.port: print('waiting for the emulator on port %d ...' % a.port, flush=True); br.feeder.connected_ev.wait()
        time.sleep(a.live_after); br.go_live(); rp.start()
        try:
            while not rp.done.wait(1): pass
        except KeyboardInterrupt: pass
    else:
        if a.car_cmd: argv = ['/bin/sh', '-c', a.car_cmd]
        else:
            remote = car_remote_cmd(a.seconds, a.trace == 'car'); ok, why = guard_check(remote)
            if not ok: print('REFUSED by the guard: %s' % why); return 3
            argv = ssh_argv(read_cfg(), remote)
            print('car: running the read-only tap for %d s (Ctrl-C ends it; the remote side ends within 5 s)' % a.seconds, flush=True)
        cp = CarPipe(argv, br); br.sources.append(cp)
        if a.trace == 'mac' and not a.car_cmd:
            try: br.sources.append(TraceTcp(read_cfg().get('CIC_HOST') or CAR_HOST, TRACE_PORT, br))
            except OSError as e: br.info('trace port: %s' % e)
        t_live = time.time() + a.live_after
        try:
            while cp.p.poll() is None:
                if not br.live and time.time() >= t_live: br.go_live()
                time.sleep(0.5)
            time.sleep(0.5)
        except KeyboardInterrupt: pass
    br.stop(); rr = br.report(); print(report_text(rr)); print('session: %s' % out)
    if a.json: json.dump(rr, open(a.json, 'w'), indent=1)
    return 0

if __name__ == '__main__':
    sys.exit(main())
