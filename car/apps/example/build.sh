#!/bin/sh
# car/apps/example/build.sh -- the minimal platform app (example.c), SH-4 QNX 6.3.2 SDK container: build/example.
# The screen is the status app's and Doom's display path (car/apps/doom lmgr.c, qnx_backend.c, pixels.c; car/apps/status/font8x8.h), compiled from there;
# link-only stubs for the car's libgf and layermanager client (as car/apps/status/build.sh).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
rm -f "$HERE/build/.ok"      # written again at the end: a successful build (car/platform/apppkg.py)
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$CAR_PLATFORM:/plat:ro" -v "$CAR_APPS/doom:/doom:ro" -v "$CAR_APPS/status:/status:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
SYMS=$(grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" /doom/qnx_backend.c /doom/lmgr.c | sort -u)
mk libgf.so.1 "$(echo "$SYMS" | grep "^gf_")"
mk libproject_qnxapp_collect_srvlayermanager_client.so "$(echo "$SYMS" | grep "^lmgr")"
F="-m4 -O2 -Wall -I/w -I/doom -I/plat -I/status"
mkdir -p obj
$X-gcc $F -c ../example.c -o obj/example.o
for o in lmgr qnx_backend pixels; do $X-gcc $F -c /doom/$o.c -o obj/$o.o; done
$X-gcc -m4 -O2 -o example obj/*.o -lgcc ./libgf.so.1 ./libproject_qnxapp_collect_srvlayermanager_client.so -L$QNX_TARGET/shle/lib -lc
$X-strip example
ls -l example
'
: > "$HERE/build/.ok"
