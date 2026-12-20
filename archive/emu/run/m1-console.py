#!/usr/bin/env python3
"""Boot m1.ifs under QEMU, feed shell commands to SCIF1 slowly (char by char), log the console to m1-console.log."""
import subprocess, sys, time, os, threading
from ifsentry import ifs_entry
entry = sys.argv[1] if len(sys.argv) > 1 else ifs_entry('../ifs/out/m1.ifs')
cmds = ['uname -a', '/usr/bin/pidin info', '/usr/bin/pidin -F "%a %b %N %J"']
q = subprocess.Popen(['../qemu-build/qemu-system-sh4','-M','r2d','-cpu','sh7785','-display','none','-monitor','none',
    '-serial','null','-serial','stdio','-device','loader,file=../ifs/out/m1.ifs,addr=0x08010000,force-raw=on',
    '-device','loader,addr=%s,cpu-num=0'%entry,'-d','guest_errors,unimp','-D','qemu.log'],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
out = bytearray()
def rd():
    while True:
        b = q.stdout.read1(4096)
        if not b: break
        out.extend(b)
threading.Thread(target=rd, daemon=True).start()
def wait_for(s, t):
    end = time.time() + t
    while time.time() < end:
        if s in bytes(out[mark:]): return True
        time.sleep(0.1)
    return False
mark = 0
wait_for(b'starting ksh', 30); time.sleep(3)
for c in cmds:
    mark = len(out)
    for ch in c.encode() + b'\r':
        q.stdin.write(bytes([ch])); q.stdin.flush(); time.sleep(0.05)
    time.sleep(1)
    wait_for(b'# ', 40) if False else time.sleep(12)
q.terminate()
try: q.wait(5)
except Exception: q.kill()
open('m1-console.log','wb').write(out.replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
