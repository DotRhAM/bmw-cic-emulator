#!/bin/sh
# emu/installer/build.sh -- installer payload binaries, SH-4 QNX 6.3.2 SDK container (as emu/app/build.sh; SDK read-only):
#   build/AppShim.so      handoff shim (src/shim.cpp): the ONLY file of ours HmiMain loads (goes to flash, G2)
#   build/AppShimCrash.so the same with a NULL write in create(): fault-injection only, never shipped
#   build/AppShimCrashHook.so the same with a NULL write in the boot hook (after registration): fault-injection only, never shipped
#   build/AppShimDbg.so   create() marks the shm (n_boot = 7), boot hook after 3 s: emulator debugging only, never shipped
#   build/cicsup          HDD supervisor (src/cicsup.c)
#   build/appd            app restorer (src/appd.c, from emu/app), build/napp test app (src/napp.c, from emu/app)
# Link-only stub libraries for the car's libs (they have no section headers); imports are checked against the car's
# libAppFramework/libCoreFramework symbol lists afterwards (build/shim-undef.txt vs analysis/libs/*.syms.txt).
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
GCCLIB=$($X-gcc -m4 -ml -fPIC -print-libgcc-file-name)
shim() {   # $1 output, $2 extra flags
  $X-g++ -m4 -ml -fPIC -Os -fno-exceptions -fno-rtti -fcheck-new -Wall -I/w/src $2 -c ../src/shim.cpp -o shim.o
  U=$($X-nm -u shim.o | awk "{print \$NF}")
  echo "$U" > shim-undef.txt
  mk libAppFramework.A.so "$(echo "$U" | grep -E "^_ZN3bmw(9PluginApp|11newRunnable)")"
  mk libCoreFramework.A.so "$(echo "$U" | grep "^_ZNK*3bmw" | grep -v -E "^_ZN3bmw(9PluginApp|11newRunnable)")"
  mk libecpp-ne.so.4 _Znwj
  $X-ld -EL -shared -soname AppShim.so -z defs -o $1 shim.o libAppFramework.A.so libCoreFramework.A.so libecpp-ne.so.4 $QNX_TARGET/shle/lib/libc.so.2 $GCCLIB
  $X-strip $1
}
shim AppShimCrash.so "-DSHIM_CRASH"
shim AppShimCrashHook.so "-DSHIM_CRASH_HOOK"
shim AppShimDbg.so "-DSHIM_DEBUG -DBOOT_DELAY_MS=3000"
shim AppShim.so ""
$X-readelf -d AppShim.so | grep -E "NEEDED|SONAME"; $X-readelf -S AppShim.so | grep -E "ctors|init_array" || echo "AppShim: no .ctors"
SYMS=$(cat /g/qnx_backend.c ../src/napp.c ../src/appd.c | grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" | sort -u)
mk libgf.so.1 "$(echo "$SYMS" | grep ^gf_)"
mk libproject_qnxapp_collect_srvlayermanager_client.so "$(echo "$SYMS" | grep ^lmgr)"
L="./libproject_qnxapp_collect_srvlayermanager_client.so ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib"
$X-gcc -m4 -O2 -Wall -I/g -I/w/src -o napp ../src/napp.c /g/lmgr.c /g/qnx_backend.c /g/pixels.c $L
$X-gcc -m4 -O2 -Wall -I/w/src -o appd ../src/appd.c $L
$X-gcc -m4 -O2 -Wall -I/w/src -o cicsup ../src/cicsup.c -lsocket
$X-gcc -m4 -O2 -Wall -o cicprobe ../src/cicprobe.c
$X-strip napp appd cicsup cicprobe
ls -l AppShim.so AppShimCrash.so napp appd cicsup cicprobe; cat shim-undef.txt
'
# imports vs the car's exported symbols (proven check, no car contact)
for s in $(grep -E '^_Z' "$HERE/build/shim-undef.txt"); do
  awk -v s="$s" '$NF == s && $3 != "UND" {f=1} END {exit !f}' "$ROOT/analysis/libs/libAppFramework.A.so.syms.txt" "$ROOT/analysis/libs/libCoreFramework.A.so.syms.txt" || echo "IMPORT-NOT-IN-CAR-LIBS $s"
done
echo build ok
