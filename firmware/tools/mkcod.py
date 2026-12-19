#!/usr/bin/env python3
"""mkcod.py NAME ARGSFILE [--queue FILE] [--add 'F=suffix' ...] [--clear F ...]
Coding experiment image builder.  ALL OUTPUT IS SYNTHETIC (not car data).
  - coding files -> var/images/work/coding/synthetic-NAME/  (+ SYNTHETIC.txt marker; APIX_CID is NOT shipped, the car has none, review G4)
  - image        -> var/images/cod-NAME.ifs   (spec var/images/specs/cod-NAME.json)
  - display driver (emulator/guest/drivers/build) / qsm501.conf / m4v.sh are copied into var/images/work/coding/snap/ and refreshed when the source changes;
    the driver md5 is printed for every image.
ARGSFILE: whitespace/newline separated generator args (e.g. '--set COUNTRY=us'); '#' comments allowed."""
import os, sys, json, shutil, subprocess, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '../../emulator')); import paths
name, argsf = sys.argv[1], sys.argv[2]; rest = sys.argv[3:]
queue = None
if '--queue' in rest: i = rest.index('--queue'); queue = os.path.abspath(rest[i + 1]); del rest[i:i + 2]
args = []
for l in open(argsf):
    l = l.split('#')[0].strip()
    if l: args += l.split()
args += rest
CODING = os.path.join(paths.IMAGE_WORK, 'coding'); snap = os.path.join(CODING, 'snap')
for d in (snap, paths.IMAGES, paths.SPECS): os.makedirs(d, exist_ok=True)
# The driver is the single main driver emulator/guest/drivers/build/devg-qsm501.so.
# The snapshot is refreshed whenever the source differs, so an image can never silently carry a superseded driver or conf
# (review 2026-12-18: every cod-* run before this used the 14:18 `argbword=1` driver).
for src, dst in [(os.path.join(paths.GUEST_DRIVERS, 'build/devg-qsm501.so'), 'devg-qsm501.so'), (os.path.join(paths.GUEST_DRIVERS, 'qsm501.conf'), 'qsm501.conf'), (os.path.join(paths.EMU_M4, 'etc/m4v.sh'), 'm4v.sh')]:
    d = os.path.join(snap, dst); sp = src
    if not os.path.exists(d) or open(d, 'rb').read() != open(sp, 'rb').read():
        print('snapshot refreshed: %s <- %s' % (dst, os.path.relpath(src, paths.ROOT))); shutil.copy(sp, d)
cdir = os.path.join(CODING, 'synthetic-' + name)
shutil.rmtree(cdir, ignore_errors=True)
subprocess.check_call([sys.executable, os.path.join(HERE, 'mkcoding_v.py'), cdir] + args, stdout=subprocess.DEVNULL)
os.remove(os.path.join(cdir, 'APIX_CID'))
open(os.path.join(cdir, 'SYNTHETIC.txt'), 'w').write('SYNTHETIC coding for emulator experiments, NOT read from the car.\nargs: ' + ' '.join(args) + '\n')
env = dict(os.environ, M4V_CODING=cdir, M4V_QCONF=os.path.join(snap, 'qsm501.conf'))
spec = json.loads(subprocess.check_output([sys.executable, '-I', os.path.join(paths.IMAGE_BUILDER, 'mk-m4v-spec.py')], env=env))
out = []
for f in spec['files']:
    if f['path'] == 'etc/coding/APIX_CID': continue
    if f['path'] == 'proc/boot/devg-qsm501.so': f['src'] = os.path.join(snap, 'devg-qsm501.so')
    if f['path'] == 'etc/m4v.sh': f['src'] = os.path.join(snap, 'm4v.sh')
    if f['path'] == 'etc/mtp-queue.txt' and queue: f['src'] = queue
    out.append(f)
spec['files'] = out
specf = os.path.join(paths.SPECS, 'cod-%s.json' % name); json.dump(spec, open(specf, 'w'), indent=1)
subprocess.check_call([sys.executable, '-I', os.path.join(paths.IMAGE_BUILDER, 'mkifs.py'), specf, paths.image('cod-%s.ifs' % name)], stdout=subprocess.DEVNULL)
print('image var/images/cod-%s.ifs  coding %s  driver md5 %s' % (name, cdir, hashlib.md5(open(os.path.join(snap, 'devg-qsm501.so'), 'rb').read()).hexdigest()[:8]))
