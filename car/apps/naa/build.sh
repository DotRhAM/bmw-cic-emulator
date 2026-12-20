#!/bin/sh
# car/apps/naa/build.sh -- native Android Auto prototype (car/apps/naa/notes/native-aa-design.md):
#   NaaShim.so      HmiMain plugin (Plugins/NAA), emulator variant: RAM log on, daemon paths /usr/bin
#   NaaShim-car.so  same source, car variant: no RAM log, daemon paths /mnt/hbuser/naa (built for review/size only; NOT installed anywhere)
#   naad            native AA daemon (libcicaa via dlopen, ring consumer, emulator video backend, input, screen mode)
#   naasup          its supervisor
#   naaroute        route module (car/apps/naa/notes/route-module.md), emulator build: car signature + fake-videoctrl signature
#   naaroute-car    same source, car build: car signature only (built for review/audit; NOT installed anywhere)
#                   + naaroute*.{imports,dis,strings,relplt} for car/apps/naa/audit_route.py
# SH-4 QNX 6.3.2 SDK container as emu/app/build.sh; link-only stubs for the car's libs (they have no section headers).
# Upstream headers aa_ring.h / aap_paths.h are read from third_party/bmw-cic-androidauto (PolyForm Noncommercial, read-only mount).
# libcicaa itself is not built here: emu/aa/build.sh (libcicaa-naa.so for the car, libcicaa-naa-pipe.so for the emulator).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
mkdir -p "$HERE/build"
V="$GUEST_FAKES/videoctrl/build/vcsig.txt"
[ -f "$V" ] || { echo "missing $V: run emulator/guest/fakes/videoctrl/build.sh first"; exit 2; }
read VA VL VH VS < "$V"
printf '    { "dev-videoctrl", "emulator fake-videoctrl", { { %s, %s, %sULL } }, %s },\n' "$VA" "$VL" "$VH" "$VS" > "$HERE/build/vcsig.h"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$ROOT/third_party/bmw-cic-androidauto/src:/aa:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
GCCLIB=$($X-gcc -m4 -ml -fPIC -print-libgcc-file-name)
shim() {   # $1 = output, $2 = extra defines
  $X-g++ -m4 -ml -fPIC -Os -fno-exceptions -fno-rtti -fcheck-new -Wall -I/w $2 -c ../shim.cpp -o shim.o
  U=$($X-nm -u shim.o | awk "{print \$NF}")
  mk libAppFramework.A.so "$(echo "$U" | grep "^_ZN3bmw9PluginApp")"
  mk libCoreFramework.A.so "$(echo "$U" | grep "^_ZNK*3bmw" | grep -v "^_ZN3bmw9PluginApp")"
  mk libecpp-ne.so.4 _Znwj
  $X-ld -EL -shared -soname NaaShim.so -z defs -o $1 shim.o libAppFramework.A.so libCoreFramework.A.so libecpp-ne.so.4 $QNX_TARGET/shle/lib/libc.so.2 $GCCLIB
  $X-strip $1
  echo "$U" > $1.undef.txt
}
shim NaaShim.so "-DNAA_RAMLOG"
shim NaaShim-car.so "-DNAA_SUP=\"/mnt/hbuser/naa/naasup\" -DNAA_BIN=\"/mnt/hbuser/naa/naad\""
$X-readelf -d NaaShim.so | grep -E "NEEDED|SONAME"; $X-readelf -S NaaShim.so 2>/dev/null | grep -E "ctors|init_array" || echo "NaaShim: no .ctors"
mk libproject_qnxapp_collect_srvlayermanager_client.so "lmgrComponentConnect lmgrComponentDisconnect lmgrShowDisplayables"
L="./libproject_qnxapp_collect_srvlayermanager_client.so -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib"
I="-I/w -I/aa/libcicaa -I/w/include -I/aa/common"   # /w/include re-points AAP_DIR to /mnt/hbuser/naa
R="-DNAA_ROUTE=\"/usr/bin/naaroute\""
$X-gcc -m4 -O2 -Wall -DNAA_EMU $R $I -o naad ../naad.c $L
$X-gcc -m4 -O2 -Wall $R $I -o naasup ../naasup.c $L
$X-gcc -m4 -O2 -Wall -DNAA_EMU -o naaroute ../naaroute.c
$X-gcc -m4 -O2 -Wall -o naaroute-car ../naaroute.c
for b in naaroute naaroute-car; do          # audit inputs (car/apps/naa/audit_route.py), from the unstripped binaries
  $X-nm -D -u $b | awk "{print \$NF}" > $b.imports
  $X-objdump -d $b > $b.dis
  $X-strings -a $b > $b.strings
  $X-readelf -r $b > $b.relplt
done
$X-strip naad naasup naaroute naaroute-car
$X-readelf -d naad | grep NEEDED
ls -l NaaShim.so NaaShim-car.so naad naasup naaroute naaroute-car; cat NaaShim.so.undef.txt
'
