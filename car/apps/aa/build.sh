#!/bin/sh
# car/apps/aa/build.sh -- native Android Auto, the first platform app (car/apps/aa/notes/native-aa-design.md, car/platform/README.md):
#   naad                 the AA daemon, emulator build (-DNAA_EMU: video to the emulator's host pipe + SM501 overlay)
#   naad-car             the same source, car build (sessions, input, settings, route; no video backend yet: design section 5)
#   naaroute             route module (car/apps/aa/notes/route-module.md), emulator build: car signature + fake-videoctrl signature
#   naaroute-car         same source, car build: car signature only
#                        + naaroute*.{imports,dis,strings,relplt} for car/apps/aa/audit_route.py
#   libcicaa-naa.so      libcicaa (third_party/bmw-cic-androidauto, PolyForm Noncommercial; unmodified sources), AAP_DIR re-pointed to
#                        the app directory by include/aap_paths.h, car USB transport
#   libcicaa-naa-pipe.so the same with aa_pipe_qnx.c (EMULATOR ONLY: the session goes through the QEMU host pipe when
#                        AAP_DIR/transport.pipe exists)
# mbedTLS: third_party/mbedtls-3.6.7 = github.com/Mbed-TLS/mbedtls @ 068ff080 (the AA repo's pinned submodule); the AA repo's x509
# UTC-offset patch is applied to a copy in build/patched/.  SH-4 QNX 6.3.2 SDK container; sources mounted read-only; link-only stubs
# for the car's libraries.  -lgcc before -lc: the SH-4 helpers with their own register conventions are linked in, never imported
# (car/platform/audit_helpers.py).  The build ends with the audits (audit_helpers.py, audit_route.py) and fails if either does.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
rm -f "$HERE/build/.ok"      # written again at the end: a successful build (car/platform/apppkg.py)
AA=$AA_SOURCES
MB=$MBEDTLS
B=$HERE/build
mkdir -p "$B/patched/library" "$B/obj"
[ -d "$AA/src/libcicaa" ] || { echo "AA sources missing at $AA"; exit 2; }
[ -f "$MB/library/ssl_tls.c" ] || { echo "mbedTLS missing at $MB"; exit 2; }
V="$GUEST_FAKES/videoctrl/build/vcsig.txt"
[ -f "$V" ] || { echo "missing $V: run emulator/guest/fakes/videoctrl/build.sh first"; exit 2; }
read VA VL VH VS < "$V"
printf '    { "dev-videoctrl", "emulator fake-videoctrl", { { %s, %s, %sULL } }, %s },\n' "$VA" "$VL" "$VH" "$VS" > "$B/vcsig.h"
cp "$MB/library/x509.c" "$B/patched/library/x509.c"
patch -s "$B/patched/library/x509.c" < "$AA/patches/mbedtls-3.6.7-x509-utc-offset.patch"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$AA/src:/aa:ro" -v "$MB:/mb:ro" -v "$CAR_PLATFORM:/plat:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
CC=ntosh-gcc-3.3.5
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
# ---- libcicaa (flags as upstream build_libcicaa; /w/include first: AAP_DIR = the app directory) ----
F="-m4 -ml -std=c99 -D_QNX_SOURCE -fPIC -Os -Wall -DMBEDTLS_CONFIG_FILE=<cicaa_config.h> -I/w/include -I/aa/libcicaa -I/aa/common -I/mb/include -I/mb/library"
objs=""
for f in /mb/library/*.c; do
  n=$(basename $f .c)
  case $n in net_sockets|timing) continue ;; esac
  [ $n = x509 ] && f=/w/build/patched/library/x509.c
  o=obj/$n.o
  if [ ! -f $o ] || [ $n = x509 ]; then $CC $F -c $f -o $o 2>>obj/mbedtls-warn.txt; fi
  objs="$objs $o"
done
for n in aa_core aa_usb_qnx cicaa aa_video aa_video_native; do $CC $F -c /aa/libcicaa/$n.c -o obj/naa_$n.o; done
$CC $F -Daa_usb_open=aa_usbreal_open -Daa_usb_close=aa_usbreal_close -c /aa/libcicaa/aa_usb_qnx.c -o obj/naa_aa_usb_real.o
$CC $F -c ../aa_pipe_qnx.c -o obj/naa_aa_pipe_qnx.o
N="obj/naa_aa_core.o obj/naa_cicaa.o obj/naa_aa_video.o obj/naa_aa_video_native.o"
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa-naa.so $objs $N obj/naa_aa_usb_qnx.o -lusbdi -lasound -lgcc -lc
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa-naa-pipe.so $objs $N obj/naa_aa_usb_real.o obj/naa_aa_pipe_qnx.o -lusbdi -lasound -lgcc -lc
ntosh-strip --strip-unneeded libcicaa-naa.so libcicaa-naa-pipe.so
echo "mbedTLS warnings (not shown): $(grep -c warning obj/mbedtls-warn.txt || true)"
# ---- naad, naaroute ----
mk libproject_qnxapp_collect_srvlayermanager_client.so "lmgrComponentConnect lmgrComponentDisconnect lmgrShowDisplayables"
L="./libproject_qnxapp_collect_srvlayermanager_client.so -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib"
I="-I/w/include -I/plat -I/aa/libcicaa -I/aa/common"
$X-gcc -m4 -O2 -Wall -DNAA_EMU $I -o naad ../naad.c $L
$X-gcc -m4 -O2 -Wall $I -o naad-car ../naad.c $L
$X-gcc -m4 -O2 -Wall -DNAA_EMU -o naaroute ../naaroute.c
$X-gcc -m4 -O2 -Wall -o naaroute-car ../naaroute.c
for b in naaroute naaroute-car; do          # audit inputs (car/apps/aa/audit_route.py), from the unstripped binaries
  $X-nm -D -u $b | awk "{print \$NF}" > $b.imports
  $X-objdump -d $b > $b.dis
  $X-strings -a $b > $b.strings
  $X-readelf -r $b > $b.relplt
done
$X-strip naad naad-car naaroute naaroute-car
$X-readelf -d naad | grep NEEDED
ls -l naad naad-car naaroute naaroute-car libcicaa-naa.so libcicaa-naa-pipe.so
'
python3 -I "$CAR_PLATFORM/audit_helpers.py" "$B"/naad "$B"/naad-car "$B"/naaroute "$B"/naaroute-car "$B"/libcicaa-naa.so "$B"/libcicaa-naa-pipe.so > "$B/audit_helpers.txt" || { cat "$B/audit_helpers.txt"; exit 1; }
python3 -I "$HERE/audit_route.py" > "$B/audit_route.txt" || { grep -E "^FAIL|^AUDIT" "$B/audit_route.txt"; exit 1; }
echo "aa build ok (audits PASS)"
: > "$HERE/build/.ok"
