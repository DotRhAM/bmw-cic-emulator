#!/usr/bin/env python3
"""M4 fake-mtp check: boot m4mtp.ifs, start fake-mtp, run mtp-client ~15 s, verify from the console log.
usage: m4mtp-run.py [-n RUNS] [-o OUTDIR]   (exit 0 iff all runs pass)
Everything is checked against OUR client (mtp-client), not the real HmiMain."""
import subprocess, sys, time, threading, os, re, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ifsentry import ifs_entry
here = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument('-n', type=int, default=1); ap.add_argument('-o', default=here)
a = ap.parse_args()
CMDS = ['/usr/bin/fake-mtp &',
        '/usr/bin/waitfor /dev/name/local/mtp00-out 10',
        '/usr/bin/waitfor /dev/name/local/mtp00-in 10',
        'echo BEGIN-CLIENT',
        '/usr/bin/mtp-client -t 15',
        'echo END-CLIENT',
        'kill -USR1 %1',
        'kill %1']

def run(i):
    log = os.path.join(a.o, 'm4mtp-console%d.log' % i)
    q = subprocess.Popen([os.path.join(here, '../qemu-build/qemu-system-sh4'), '-M', 'r2d', '-cpu', 'sh7785', '-display', 'none',
        '-monitor', 'none', '-serial', 'null', '-serial', 'stdio',
        '-device', 'loader,file=%s/../ifs/out/m4mtp.ifs,addr=0x08010000,force-raw=on' % here,
        '-device', 'loader,addr=%s,cpu-num=0' % ifs_entry(os.path.join(here, '../ifs/out/m4mtp.ifs')), '-d', 'guest_errors,unimp', '-D', os.path.join(a.o, 'qemu-m4mtp%d.log' % i)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = bytearray()
    def rd():
        while True:
            b = q.stdout.read1(65536)
            if not b: break
            out.extend(b)
    threading.Thread(target=rd, daemon=True).start()
    def wait_for(s, t, start=0):
        end = time.time() + t
        while time.time() < end:
            if s in bytes(out[start:]): return True
            time.sleep(0.2)
        return False
    def typ(c):
        for ch in c.encode() + b'\r':
            q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
    ok = wait_for(b'starting ksh', 90)
    if ok:
        time.sleep(3)
        for k, c in enumerate(CMDS):
            mark = len(out); typ(c); time.sleep(0.5)
            if c.startswith('echo') or c.startswith('kill'): wait_for(b'\n', 1); time.sleep(1); continue
            if c.endswith('&'): time.sleep(3); continue
            typ('echo DONE-$((%d+1))' % (k + 20 - 1))
            if not (wait_for(b'\nDONE-%d' % (k + 20), 120, mark) or wait_for(b'\rDONE-%d' % (k + 20), 1, mark)): break
        time.sleep(3)
    q.terminate()
    try: q.wait(5)
    except Exception: q.kill()
    txt = bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n').decode('latin1')
    open(log, 'w').write(txt)
    return check(txt)

def check(t):
    res = []
    def chk(name, c): res.append((name, bool(c)))
    chk('both names attached', 'MTP info attached mtp00-in' in t and 'MTP info attached mtp00-out' in t)
    chk('client connected', 'CLI connected mtp00-out' in t)
    reg = re.search(r'CLI tx REG_PROXY len=8 .*status=0 reply_len=8 OK', t)
    most = re.search(r'CLI tx MOST len=14 .*status=0 reply_len=14 OK', t)
    chk('upstream replies carry right length (REG, MOST)', reg and most)
    chk('fake logged upstream telegrams', 'MTP in len=8 type=1 sub=0 hex=0008010005fb00db' in t and 'MTP in len=14 type=2' in t)
    got = re.findall(r'^CLI rx len=\d+ type=\d+ sub=\d+ hex=([0-9a-f]+)', t, re.M)
    chk('4 queued downstream telegrams in order', got[:4] == ['00060b000100', '000604000100', '00040a01', '000807db00000000'])
    hb_rx = got.count('00040500'); hb_tx = len(re.findall(r'CLI tx heartbeat-rsp .* OK', t))
    chk('>=3 heartbeats exchanged (rx %d, rsp tx %d)' % (hb_rx, hb_tx), hb_rx >= 3 and hb_tx >= 3)
    chk('fake saw heartbeat responses', t.count('MTP in len=4 type=5 sub=1') >= 3)
    chk('no errors', not re.search(r'MTP err|CLI rx ERROR|FAIL|Retrying connect', t) and 'result=PASS' in t)
    chk('stats printed', 'MTP stat (SIGUSR1)' in t and 'MTP stat (exit SIGTERM)' in t)
    for n, c in res: print('  %s %s' % ('PASS' if c else 'FAIL', n))
    return all(c for _, c in res)

passed = 0
for i in range(1, a.n + 1):
    print('run %d' % i, flush=True)
    if run(i): passed += 1
print('%d/%d runs passed' % (passed, a.n))
sys.exit(0 if passed == a.n else 1)
