#!/usr/bin/env python3
"""cic-ctl.py -- drive a running cic-play.py from outside (windowed or headless) through its control socket.

  cic-ctl.py [--unit NAME | --sock PATH] COMMAND [ARGS]
     key enter | key MENU | key BACK left enter ...     tap keys (keybridge names)
     hold BACK 1.0                                       hold a key for N s
     rot +1 | rot -3                                     knob detents
     shot NAME                                           screenshot -> prints the .png path
     wait-quiet [SECS]                                   wait until the screen stops changing -> .png path
     sh 'CMD'                                            guest shell command (serial console) -> output
     mtplog [N]                                          tail of fake-mtp's log
     inj 'LINE'                                          one fake-mtp inject line (raw MOST telegram, e.g. 'hex 00 0D ...')
     replay FILE [--speed X]                             replay controller telegrams from a :7331 capture as inj lines
     doom | status | quit
The socket is emu/run/cic-state/units/<unit>/ctl.sock (default unit: car), or for an ephemeral unit the newest
$TMPDIR/opencode/units/<unit>-<pid>-<ms>/ctl.sock; cic-play prints it at start."""
import os, re, socket, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))

def send(sock, line):
    s = socket.socket(socket.AF_UNIX); s.connect(sock); f = s.makefile('rw')
    f.write(line + '\n'); f.flush(); out = []
    for l in f:
        if l.rstrip('\n') == '.': break
        out.append(l.rstrip('\n'))
    s.close(); return '\n'.join(out)

def replay(sock, path, speed=1.0):
    """capture lines ('[E5:01=>HMI hh:mm:ss.sss] 0xFKT 0xOP - (len) bytes', private/captures/cic7331-*.log) -> fake-mtp hex inject lines
    with the recorded spacing (moved from the retired m5-input.py; untested against a real capture, as before)"""
    last = None; n = 0
    for l in open(path, errors='replace'):
        m = re.match(r'\[E5:0[1F]=>HMI (\d+):(\d+):([\d.]+)\] 0x([0-9A-F]+) 0x([0-9A-F]+) - \((\d+)\)((?: [0-9A-F]{2})*)', l)
        if not m: continue
        t = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        if last is not None and t > last: time.sleep(min((t - last) / speed, 5))
        last = t
        fkt = int(m.group(4), 16); pl = m.group(7).split(); inst = '01' if l.startswith('[E5:01') else '0F'
        n_ = 12 + len(pl)
        b = ['%02X' % (n_ >> 8), '%02X' % (n_ & 255), '02', '00', '01', '00', 'E5', inst, '%02X' % (fkt >> 8), '%02X' % (fkt & 255), '0C', '00'] + pl
        send(sock, 'inj hex ' + ' '.join(b)); n += 1
    return 'replayed %d telegrams' % n

def main():
    a = sys.argv[1:]; sock = None; unit = 'car'
    while a and a[0] in ('--unit', '--sock'):
        if a[0] == '--unit': unit = a[1]
        else: sock = a[1]
        a = a[2:]
    if not a: print(__doc__); return 2
    if not sock:
        sock = os.path.join(HERE, 'cic-state', 'units', unit, 'ctl.sock')
        if not os.path.exists(sock):        # an ephemeral unit (--ephemeral, every --test): $TMPDIR/opencode/units/<unit>-<pid>-<ms>/
            import glob
            eph = sorted(glob.glob(os.path.join(os.environ.get('TMPDIR', '/tmp'), 'opencode', 'units', glob.escape(unit) + '-*-*', 'ctl.sock')), key=os.path.getmtime)
            if eph: sock = eph[-1]
    if not os.path.exists(sock): print('no control socket %s (is cic-play running for unit %s?)' % (sock, unit)); return 1
    if a[0] == 'replay':
        sp = float(a[a.index('--speed') + 1]) if '--speed' in a else 1.0
        print(replay(sock, a[1], sp)); return 0
    r = send(sock, ' '.join(a)); print(r)
    return 1 if r.startswith('ERR') else 0

if __name__ == '__main__':
    sys.exit(main())
