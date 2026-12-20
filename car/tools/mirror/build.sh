#!/bin/sh
# car/tools/mirror/build.sh -- build the CAR-SIDE read-only tap p_mirror with the SDK container (as emulator/guest/fakes/ch4/build.sh):
#   build/p_mirror   review: notes/live-runbook.md s.R; audit: python3 car/tools/mirror/audit_p_mirror.py
# Also writes build/p_mirror.imports (dynamic symbols) and build/p_mirror.dis (disassembly) for the audit.
# (mirror-rx, the emulator-only guest end of the host pipe, is built by emulator/guest/tools/mirror-rx/build.sh.)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o p_mirror ../p_mirror.c -lsocket
sh-unknown-nto-qnx6.3.0-readelf -d p_mirror | grep NEEDED; ls -l p_mirror
sh-unknown-nto-qnx6.3.0-readelf -W -s p_mirror | awk "\$7==\"UND\" && \$8!=\"\" {print \$8}" | sort -u > p_mirror.imports
sh-unknown-nto-qnx6.3.0-objdump -d p_mirror > p_mirror.dis
sh-unknown-nto-qnx6.3.0-strings -a p_mirror > p_mirror.strings
wc -l p_mirror.imports p_mirror.dis p_mirror.strings
'
