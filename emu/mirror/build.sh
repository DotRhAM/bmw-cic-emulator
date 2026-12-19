#!/bin/sh
# emu/mirror/build.sh -- build the mirror's SH4 binaries with the SDK container (as emu/fakes/ch4/build.sh):
#   build/p_mirror   CAR-SIDE read-only tap (review: emu/mirror-notes/live-runbook.md s.R; audit: python3 emu/mirror/audit_p_mirror.py)
#   build/mirror-rx  EMULATOR-ONLY guest end of the host pipe
# Also writes build/p_mirror.imports (dynamic symbols) and build/p_mirror.dis (disassembly) for the audit.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o p_mirror ../p_mirror.c -lsocket
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o mirror-rx ../mirror-rx.c
for p in p_mirror mirror-rx; do sh-unknown-nto-qnx6.3.0-readelf -d $p | grep NEEDED; ls -l $p; done
sh-unknown-nto-qnx6.3.0-readelf -W -s p_mirror | awk "\$7==\"UND\" && \$8!=\"\" {print \$8}" | sort -u > p_mirror.imports
sh-unknown-nto-qnx6.3.0-objdump -d p_mirror > p_mirror.dis
sh-unknown-nto-qnx6.3.0-strings -a p_mirror > p_mirror.strings
wc -l p_mirror.imports p_mirror.dis p_mirror.strings
'
