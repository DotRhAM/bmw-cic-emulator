#!/usr/bin/env python3
"""car/tools/mirror/audit_p_mirror.py -- machine check that the BUILT car-side binary car/tools/mirror/build/p_mirror is read-only (CLAUDE.md H7 spirit).
Inputs are written by car/tools/mirror/build.sh: build/p_mirror.imports (undefined dynamic symbols), build/p_mirror.dis (objdump -d),
build/p_mirror.strings, plus build/p_mirror.relplt (readelf -r) which this script asks the SDK container for if missing.
Checks:
  1. imports are a subset of an explicit allow-list; none of the state-changing calls (write, devctl, ioctl, mmap*, send*, unlink,
     rename, mkdir, chmod, fopen, kill, spawn/exec, ThreadCtl, MsgSend*, ...) is imported at all
  2. open() is referenced from exactly one function (ro_open) and every open() call there passes flags 0x80 (O_NONBLOCK) or 0
     (O_RDONLY == 0 on QNX; access-mode bits 0..1 are zero in both)
  3. the binary's strings name no flash / persistence / boot path (/dev/fs0, /mnt, HBpersistence, EFS_RO, starter, NO_HMI_WATCHDOG)
     and the only device path pattern is /dev/ipc/ioc/ch%d
  4. source: the only open() call sites are inside ro_open(); no write()/devctl() call appears in p_mirror.c
Exit 0 = all checks pass.  Read-only: it only reads files."""
import os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, 'build')
_d = HERE
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
ALLOW = {'__get_errno_ptr', '_init_libc', 'atexit', 'atoi', 'clock_gettime', 'close', 'connect', 'exit', 'fflush', 'fprintf', 'fwrite',
         'getopt', 'getpid', 'htonl', 'htons', 'memmove', 'open', 'printf', 'read', 'recv', 'select', 'signal', 'snprintf', 'socket',
         'strchr', 'strlen', 'strtol'}
FORBID = re.compile(r'^(write|pwrite|writev|devctl|ioctl|fcntl|mmap|mmap64|mmap_device_memory|mmap_device_io|munmap|send|sendto|sendmsg|'
                    r'unlink|remove|rename|mkdir|rmdir|chmod|fchmod|chown|truncate|ftruncate|creat|fopen|freopen|kill|raise|sigqueue|'
                    r'spawn.*|exec.*|system|popen|fork|vfork|ThreadCtl|MsgSend.*|MsgReply.*|ConnectAttach|InterruptAttach|mount|umount|'
                    r'sysmgr_reboot|shutdown_system|setprio|sched_setparam|pthread_setschedparam|setsockopt|bind|listen|accept)$')
ok = True
def C(name, cond, extra=''):
    global ok; ok &= bool(cond); print('%s %s%s' % ('PASS' if cond else 'FAIL', name, (' -- ' + extra) if extra else ''))

imps = {l.strip().split('@')[0] for l in open(os.path.join(B, 'p_mirror.imports')) if l.strip()}
C('imports within the allow-list', imps <= ALLOW, 'extra: %s' % sorted(imps - ALLOW) if imps - ALLOW else '%d imports' % len(imps))
bad = sorted(i for i in imps if FORBID.match(i))
C('no state-changing call imported (write/devctl/ioctl/mmap/send/unlink/kill/spawn/...)', not bad, ', '.join(bad))

rel = os.path.join(B, 'p_mirror.relplt')
if not os.path.exists(rel):
    r = subprocess.run(['docker', 'run', '--rm', '--platform', 'linux/386', '--entrypoint', 'sh', '-v', B + ':/w',
                        '-v', paths.SDK + ':/sdk:ro', 'bmw-cic-sh4-sdk:qnx632', '-c',
                        'sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; export PATH="$QNX_HOST/usr/bin:$PATH"; sh-unknown-nto-qnx6.3.0-readelf -r /w/p_mirror'],
                       capture_output=True, text=True)
    open(rel, 'w').write(r.stdout)
plt = {m.group(2): int(m.group(1), 16) for m in re.finditer(r'R_SH_JMP_SLOT\s+([0-9a-f]+)\s+(\w+)', open(rel).read())}
C('open() PLT stub located', 'open' in plt, '0x%x' % plt.get('open', 0))
dis = open(os.path.join(B, 'p_mirror.dis')).read().splitlines()
func = None; refs = []; fl = {}
for l in dis:
    m = re.match(r'^([0-9a-f]+) <(\w+)>:', l)
    if m: func = m.group(2); fl[func] = []; continue
    if func: fl[func].append(l)
    if 'open' in plt and re.search(r'! 0x0*%x\b' % plt['open'], l): refs.append(func)
C('open() referenced from exactly one function, ro_open', set(refs) == {'ro_open'}, 'referenced from %s' % sorted(set(refs)))
body = fl.get('ro_open', [])
reg = None
for l in body:
    m = re.search(r'mov\.l\s+\S+ <\S+>,(r\d+)\s+! 0x0*%x\b' % plt.get('open', -1), l)
    if m: reg = m.group(1)
calls = []; r5 = None
for l in body:
    m = re.search(r'mov\.w\s+\S+ <\S+>,r5\s+! 0x([0-9a-f]+)', l) or re.search(r'mov\s+#(-?\d+),r5\b', l)
    if m: r5 = int(m.group(1), 16) if 'mov.w' in l else int(m.group(1))
    if reg and re.search(r'jsr\s+@%s\b' % reg, l): calls.append(r5)
C('every open() call passes O_RDONLY|O_NONBLOCK (0x80) or O_RDONLY (0)', calls and all(c in (0x80, 0) for c in calls) and all((c & 3) == 0 for c in calls),
  'flags per call site: %s (QNX: O_RDONLY 0, O_WRONLY 1, O_RDWR 2, O_NONBLOCK 0x80)' % ['0x%x' % c for c in calls])

strs = open(os.path.join(B, 'p_mirror.strings')).read()
hits = [w for w in ('/dev/fs0', '/mnt', 'HBpersistence', 'EFS_RO', 'starter', 'NO_HMI_WATCHDOG', 'fs0p', 'eeprom', 'nvram', 'sysregs') if w in strs]
C('no flash/persistence/boot path string in the binary', not hits, ', '.join(hits))
devs = sorted(set(re.findall(r'/dev/\S+', strs)))
C('only device path pattern is /dev/ipc/ioc/ch%d', devs == ['/dev/ipc/ioc/ch%d'], str(devs))

src = open(os.path.join(HERE, 'p_mirror.c')).read()
code = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
opens = [m.start() for m in re.finditer(r'\bopen\s*\(', code)]
ro = code.find('static int ro_open'); ro_end = code.find('\n}\n', ro)
C('source: open() only inside ro_open()', opens and all(ro < o < ro_end for o in opens), '%d call(s)' % len(opens))
C('source: no write()/devctl()/ioctl()/send() call', not re.search(r'\b(write|devctl|ioctl|send|sendto)\s*\(', code))
print('AUDIT %s' % ('PASS' if ok else 'FAIL')); sys.exit(0 if ok else 1)
