#!/bin/sh
# emu/m4/build.sh -- build thrstat with the SDK container (same recipe as emu/m2/build.sh)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -std=gnu99 -Wall -o thrstat ../thrstat.c
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -std=gnu99 -Wall -o memdump ../memdump.c
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -std=gnu99 -Wall -o walklist ../walklist.c
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -std=gnu99 -Wall -o memscan ../memscan.c
ls -l
'
