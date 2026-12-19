#!/bin/sh
# emu/m2/build.sh -- build hello for M2 and stage the SDK shared libs the project's
# p_ch4 probe needs (libsocket.so.2, libm.so.2; the car IFS has only libc.so.2).
# Same recipe as out/build-gfx.sh (plain gcc driver, SDK mounted read-only, no licence).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o hello ../hello.c
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o ch4rd ../ch4rd.c
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o memtest ../memtest.c
sh-unknown-nto-qnx6.3.0-readelf -d hello | grep NEEDED
cp -L $QNX_TARGET/shle/lib/libsocket.so.2 $QNX_TARGET/shle/lib/libm.so.2 .
for f in libsocket.so.2 libm.so.2; do echo $f; sh-unknown-nto-qnx6.3.0-readelf -d $f | grep NEEDED; done
ls -l
'
