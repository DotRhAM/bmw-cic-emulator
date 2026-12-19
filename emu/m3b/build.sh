#!/bin/sh
# emu/m3b/build.sh -- build m3bc (layermanager client) with the SDK toolchain. Link-only stubs for libgf.so.1 and the
# car's layermanager client lib (same trick as out/build-gfx.sh); the real libs come from the IFS at runtime.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$ROOT/out/gfx:/g:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
SYMS=$(cat /g/qnx_backend.c ../m3bc.c ../m3bd.c | grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" | sort -u)
mk() { { echo ".text"; echo ".align 2"; for s in $2; do echo ".global $s"; echo ".type $s,@function"; echo "$s:"; echo "  .long 0"; done; } > $1.s
       $X-as -little -o $1.o $1.s; }
mk gf "$(echo "$SYMS" | grep ^gf_)"; $X-ld -EL -shared -soname libgf.so.1 -o libgf.so.1 gf.o
mk lm "$(echo "$SYMS" | grep ^lmgr)"; $X-ld -EL -shared -soname libproject_qnxapp_collect_srvlayermanager_client.so -o libproject_qnxapp_collect_srvlayermanager_client.so lm.o
$X-gcc -m4 -O2 -Wall -I/g -o m3bc ../m3bc.c /g/lmgr.c /g/qnx_backend.c /g/pixels.c ./libproject_qnxapp_collect_srvlayermanager_client.so ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib
$X-gcc -m4 -O2 -Wall -I/g -o m3bd ../m3bd.c /g/lmgr.c /g/qnx_backend.c /g/pixels.c ./libproject_qnxapp_collect_srvlayermanager_client.so ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib
$X-readelf -d m3bc | grep NEEDED; ls -l m3bc m3bd
'
