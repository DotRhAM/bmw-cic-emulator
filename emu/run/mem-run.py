#!/usr/bin/env python3
"""Boot m2.ifs and run memtest (default 200 MiB): proves RAM beyond the first bank works."""
import subprocess, sys, time, threading
from ifsentry import ifs_entry
mib = sys.argv[1] if len(sys.argv) > 1 else '200'
q = subprocess.Popen(['../qemu-build/qemu-system-sh4', '-M', 'r2d', '-cpu', 'sh7785', '-display', 'none',
    '-monitor', 'none', '-serial', 'null', '-serial', 'stdio',
    '-device', 'loader,file=../ifs/out/m2.ifs,addr=0x08010000,force-raw=on',
    '-device', 'loader,addr=%s,cpu-num=0' % ifs_entry('../ifs/out/m2.ifs')],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = bytearray()
threading.Thread(target=lambda: [out.extend(b) for b in iter(lambda: q.stdout.read1(4096), b'')], daemon=True).start()
def wait(s, t):
    end = time.time() + t
    while time.time() < end:
        if s in out: return True
        time.sleep(0.2)
    return False
ok = wait(b'starting ksh', 40); time.sleep(3)
for cmd in ('/usr/bin/memtest %s' % mib, '/usr/bin/pidin info'):
    for ch in cmd.encode() + b'\r':
        q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
    wait(b'MEMTEST', 120) if 'memtest' in cmd else time.sleep(8)
q.terminate(); q.wait(5)
log = out.decode('latin-1').replace('\r', '')
open('mem-run.log', 'w').write(log)
line = [l for l in log.split('\n') if l.startswith('MEMTEST')]
print(line[0] if line else 'MEMTEST no output'); print([l for l in log.split('\n') if 'FreeMem' in l][-1:])
sys.exit(0 if line and 'result=PASS' in line[0] else 1)
