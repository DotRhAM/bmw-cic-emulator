#!/bin/sh
# emu/app/build.sh -- handoff prototype: AppShim.so (HmiMain plugin), napp (native test app), appd (supervisor).
# SH-4 QNX 6.3.2 SDK container as emu/plugin/build.sh and emu/m3b/build.sh; link-only stubs (the car's libs have no section headers).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$ROOT/out/gfx:/g:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
# ---- shim plugin ----
$X-g++ -m4 -ml -fPIC -Os -fno-exceptions -fno-rtti -fcheck-new -Wall -I/w -c ../shim.cpp -o shim.o
U=$($X-nm -u shim.o | awk "{print \$NF}")
echo "$U" > shim-undef.txt
mk libAppFramework.A.so "$(echo "$U" | grep "^_ZN3bmw9PluginApp")"
mk libCoreFramework.A.so "$(echo "$U" | grep "^_ZNK*3bmw" | grep -v "^_ZN3bmw9PluginApp")"
mk libecpp-ne.so.4 _Znwj
GCCLIB=$($X-gcc -m4 -ml -fPIC -print-libgcc-file-name)
$X-ld -EL -shared -soname AppShim.so -z defs -o AppShim.so shim.o libAppFramework.A.so libCoreFramework.A.so libecpp-ne.so.4 $QNX_TARGET/shle/lib/libc.so.2 $GCCLIB
$X-strip AppShim.so
$X-readelf -d AppShim.so | grep -E "NEEDED|SONAME"; $X-readelf -S AppShim.so | grep -E "ctors|init_array" || echo "AppShim: no .ctors"
# ---- native app + supervisor ----
SYMS=$(cat /g/qnx_backend.c ../napp.c ../appd.c | grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" | sort -u)
mk libgf.so.1 "$(echo "$SYMS" | grep ^gf_)"
mk libproject_qnxapp_collect_srvlayermanager_client.so "$(echo "$SYMS" | grep ^lmgr)"
L="./libproject_qnxapp_collect_srvlayermanager_client.so ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib"
$X-gcc -m4 -O2 -Wall -I/g -I/w -o napp ../napp.c /g/lmgr.c /g/qnx_backend.c /g/pixels.c $L
$X-gcc -m4 -O2 -Wall -I/w -o appd ../appd.c $L
$X-strip napp appd
ls -l AppShim.so napp appd; cat shim-undef.txt
'
