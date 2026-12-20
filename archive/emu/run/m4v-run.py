#!/usr/bin/env python3
"""M4 runner: boot m4.ifs (256 MB RAM), type `ksh /etc/m4.sh`, let the car's HmiMain run, take QMP screendumps
at intervals, then dump sloginfo / pidin / fake-mtp log through the guest shell.

  m4-run.py [--secs 70] [--shots 10,30,60] [--hmiargs '...'] [--lmargs '...'] [--tag N] [--post 'cmd;cmd']
Artefacts in --out (default this dir): m4-console<tag>.log, m4-shot<tag>-<t>.png, qemu-m4<tag>.log, m4-screen.png (last shot of the
run if --keep-screen).  Console input is typed at 50 ms/char.  Python stdlib only."""
import argparse, json, os, socket, subprocess, sys, tempfile, threading, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ifsentry import ifs_entry
ap = argparse.ArgumentParser()
ap.add_argument('--ifs', default=os.path.join(HERE, '../ifs/out/m4.ifs'))
ap.add_argument('--qemu', default=os.path.join(HERE, '../qemu-build/qemu-system-sh4'))
ap.add_argument('--secs', type=int, default=70, help='seconds to let the stack run after M4-HMI-LAUNCHED')
ap.add_argument('--shots', default='10,30,60')
ap.add_argument('--hmiargs', default='')
ap.add_argument('--lmargs', default='')
ap.add_argument('--mtpargs', default='')
ap.add_argument('--otf', action='store_true')
ap.add_argument('--eep', action='store_true')
ap.add_argument('--tag', default='')
ap.add_argument('--vram', default='', help='shot times (s) at which to pmemsave the first 16 MiB of SM501 VRAM (phys 0x10000000) to m4v-vram<tag>-<t>.bin')
ap.add_argument('--out', default=HERE)
ap.add_argument('--display', default='none')
ap.add_argument('--qextra', default='', help='extra QEMU arguments, space separated (e.g. -chardev ... -device cic-hostpipe,...)')
ap.add_argument('--post', default='/usr/bin/sloginfo;echo SLOG-END;pidin;echo PIDIN-END;while read -r l; do echo "$l"; done < /dev/shmem/mtp.log;echo MTPLOG-END',
                help='guest commands after the run (separated by ;)')
ap.add_argument('--setup', default='', help='extra guest commands typed before m4.sh (separated by ;)')
ap.add_argument('--dflags', default='guest_errors,unimp')
ap.add_argument('--script', default='ksh /etc/m4.sh')
ap.add_argument('--wait-mark', default='M4-HMI-LAUNCHED')
a = ap.parse_args()

def qmp(sock_path, cmds, timeout=15):
    s = socket.socket(socket.AF_UNIX); s.settimeout(timeout)
    for _ in range(100):
        try: s.connect(sock_path); break
        except OSError: time.sleep(0.1)
    f = s.makefile('rw'); f.readline()
    def call(c):
        f.write(json.dumps(c) + '\n'); f.flush()
        while True:
            r = json.loads(f.readline())
            if 'return' in r or 'error' in r: return r
    call({'execute': 'qmp_capabilities'})
    out = [call(c) for c in cmds]; s.close(); return out

work = tempfile.mkdtemp(prefix='m4run'); sock = os.path.join(work, 'qmp.sock')
entry = ifs_entry(a.ifs)
cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % sock, '-serial', 'null', '-serial', 'stdio',
       '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs, '-device', 'loader,addr=%s,cpu-num=0' % entry,
       '-display', a.display, '-d', a.dflags, '-D', os.path.join(a.out, 'qemu-m4%s.log' % a.tag)]
cmd += a.qextra.split()
q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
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
        if q.poll() is not None: return False
        time.sleep(0.2)
    return False
def typ(c):
    for ch in c.encode() + b'\r':
        try: q.stdin.write(bytes([ch])); q.stdin.flush()
        except Exception: return
        time.sleep(0.05)
res = {}
t0 = time.time()
res['ksh'] = wait_for(b'starting ksh', 60); time.sleep(3)
for c in [x for x in a.setup.split(';') if x]: typ(c); time.sleep(1)
typ('export HMIARGS="%s" LMARGS="%s" MTPARGS="%s" OTF="%s" EEP="%s"' % (a.hmiargs, a.lmargs, a.mtpargs, '1' if a.otf else '', '1' if a.eep else '')); time.sleep(1)
typ(a.script)
res['launched'] = wait_for(a.wait_mark.encode(), 400)
tl = time.time(); res['launch_wall_s'] = round(tl - t0)
shots = [int(x) for x in a.shots.split(',') if x]
for t in shots:
    while time.time() - tl < t and q.poll() is None: time.sleep(0.5)
    if q.poll() is not None: break
    png = os.path.join(a.out, 'm4-shot%s-%d.png' % (a.tag, t))
    if str(t) in a.vram.split(','):
        try: qmp(sock, [{'execute': 'pmemsave', 'arguments': {'val': 0x10000000, 'size': 0x1000000, 'filename': os.path.join(a.out, 'm4v-vram%s-%d.bin' % (a.tag, t))}}], timeout=60)
        except Exception as e: res['vram%d' % t] = repr(e)[:80]
    try:
        r = qmp(sock, [{'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}]); res['shot%d' % t] = 'error' not in r[0]
    except Exception as e: res['shot%d' % t] = repr(e)[:80]
while time.time() - tl < a.secs and q.poll() is None: time.sleep(0.5)
res['qemu_alive'] = q.poll() is None
if res['qemu_alive']:
    import re
    mm = re.search(rb'HMIPID=(\d+)', bytes(out)); hp = mm.group(1).decode() if mm else '0'
    for c in [x for x in a.post.replace('$HMIPID', hp).split(';') if x]: typ(c); time.sleep(0.5)
    wait_for(b'MTPLOG-END', 120, len(out) - 100000 if len(out) > 100000 else 0) if 'MTPLOG-END' in a.post else time.sleep(5)
    time.sleep(2)
q.terminate()
try: q.wait(5)
except Exception: q.kill()
open(os.path.join(a.out, 'm4-console%s.log' % a.tag), 'wb').write(bytes(out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
shutil.rmtree(work, ignore_errors=True)
print(json.dumps(res))
