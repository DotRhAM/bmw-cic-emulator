#!/usr/bin/env python3
"""Boot m2.ifs under QEMU, type shell commands slowly (50 ms/char, LEDGER B32), log the console.
Writes m2-console.log (CR-normalised). Usage: m2-console.py [out.log]"""
import subprocess, sys, time, threading
logname = sys.argv[1] if len(sys.argv) > 1 else 'm2-console.log'
from ifsentry import ifs_entry
entry = ifs_entry('../ifs/out/m2.ifs')
# (command, marker-number): the marker is `echo DONE-$((1+N))`, so the typed text never matches the output.
CMDS = [
  '/usr/bin/hello one two',
  '/usr/bin/p_ch4 --replay /etc/ch4.replay',                      # in-emulator offline reference (no device)
  '/usr/bin/fake-ch4 -i 20 &',
  '/usr/bin/waitfor /dev/ipc/ioc/ch4 10',
  'echo BEGIN-LIVE',
  '/usr/bin/p_ch4 --seconds 20',                                  # the shipped probe, unmodified, against the fake
  'echo END-LIVE',
]
import os
if os.environ.get('M2_CMDS'): CMDS = os.environ['M2_CMDS'].split('|')
q = subprocess.Popen(['../qemu-build/qemu-system-sh4','-M','r2d','-cpu','sh7785','-display','none','-monitor','none',
    '-serial','null','-serial','stdio','-device','loader,file=../ifs/out/m2.ifs,addr=0x08010000,force-raw=on',
    '-device','loader,addr=%s,cpu-num=0'%entry,'-d','guest_errors,unimp','-D','qemu-m2.log'],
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
assert wait_for(b'starting ksh', 60), 'no ksh'
time.sleep(3)
def typ(c):
    for ch in c.encode() + b'\r':
        q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
for i, c in enumerate(CMDS):
    mark = len(out)
    typ(c)
    n = i + 10
    time.sleep(0.5)
    typ('echo DONE-$((%d+1))' % (n - 1))
    ok = wait_for(b'\nDONE-%d' % n, 240, mark) or wait_for(b'\rDONE-%d' % n, 1, mark)
    print('cmd %d %r done=%s' % (i, c, ok), flush=True)
    if not ok: break
time.sleep(2)
q.terminate()
try: q.wait(5)
except Exception: q.kill()
open(logname, 'wb').write(out.replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
