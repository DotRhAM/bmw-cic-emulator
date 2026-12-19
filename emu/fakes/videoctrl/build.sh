#!/bin/sh
# emu/fakes/videoctrl/build.sh -- fake dev-videoctrl (+ vctl test tool) for QNX 6.3.2 SH4 (SDK container, as fakes/mtp/build.sh).
# Also writes build/vcsig.txt: vaddr/len/FNV-1a-64 of vc_devctl and the vaddr of vc_state, read from the built ELF, for the route
# module's emulator signature entry (emu/naa/build.sh turns it into a header).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
$X-gcc -m4 -O2 -std=gnu99 -Wall -o fake-videoctrl ../fake-videoctrl.c
$X-gcc -m4 -O2 -std=gnu99 -Wall -o vctl ../vctl.c
$X-readelf -s fake-videoctrl | grep -E " (vc_devctl|vc_state)$" > nm.txt
$X-readelf -l fake-videoctrl | grep LOAD > load.txt
$X-strip fake-videoctrl vctl
ls -l fake-videoctrl vctl
'
python3 -I - "$HERE/build" <<'PY'
import sys, struct
b = sys.argv[1]; nm = {l.split()[7]: (int(l.split()[1], 16), int(l.split()[2])) for l in open(b + '/nm.txt')}
loads = [l.split() for l in open(b + '/load.txt')]
d = open(b + '/fake-videoctrl', 'rb').read()
def off(va):
    for L in loads:
        o, v, fs = int(L[1], 16), int(L[2], 16), int(L[4], 16)
        if v <= va < v + fs: return va - v + o
    raise SystemExit('vaddr not in a LOAD segment')
a, n = nm['vc_devctl']; h = 0xcbf29ce484222325
for c in d[off(a):off(a) + n]: h = ((h ^ c) * 0x100000001b3) & 0xffffffffffffffff
open(b + '/vcsig.txt', 'w').write('0x%x 0x%x 0x%016x 0x%x\n' % (a, n, h, nm['vc_state'][0]))
print('vcsig', open(b + '/vcsig.txt').read().strip())
PY
