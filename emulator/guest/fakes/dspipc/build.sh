#!/bin/sh
# emulator/guest/fakes/dspipc/build.sh -- the emulator's video DSP (fake-dspipc) for QNX 6.3.2 SH4 (SDK container, as fakes/root/build.sh).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../paths.sh"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
$X-gcc -m4 -O2 -std=gnu99 -Wall -o fake-dspipc ../fake-dspipc.c
$X-strip fake-dspipc
ls -l fake-dspipc
'
