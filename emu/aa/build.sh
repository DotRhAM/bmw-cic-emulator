#!/bin/sh
# emu/aa/build.sh -- build the UNMODIFIED AAPlugin.so + libcicaa.so (third_party/bmw-cic-androidauto, AAP 1.1.2)
# with our SH-4 QNX 6.3.2 SDK container (same ntosh-gcc-3.3.5 as upstream). Reimplements the compile/link
# steps of upstream tools/build.py (their script is not run). cicaalive, dspload, aapsplash are NOT built
# (the emulator probe leaves the DSP alone).
# mbedTLS: third_party/mbedtls-3.6.7 = github.com/Mbed-TLS/mbedtls @ 068ff080 (the commit pinned by the AA repo's
# submodule; tag v3.6.7). Upstream's x509 UTC-offset patch is applied to a copy in build/patched/.
# Sources are mounted read-only. Outputs: emu/aa/build/{AAPlugin.so,libcicaa.so,libcicaa-pipe.so,aadl,hpbench,cicaalive-tap,vtapfeed}.
# libcicaa-pipe.so = libcicaa + emu/aa/aa_pipe_qnx.c (cic-hostpipe transport, EMULATOR ONLY; see aa-notes/aa-transport.md).
# libcicaa-naa.so / libcicaa-naa-pipe.so = the same for native AA, files under /mnt/hbuser/naa (emu/naa/include/aap_paths.h).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
AA=$ROOT/third_party/bmw-cic-androidauto
MB=$ROOT/third_party/mbedtls-3.6.7
B=$HERE/build
mkdir -p "$B/patched/library" "$B/obj" "$B/stubs"
[ -f "$MB/library/ssl_tls.c" ] || { echo "mbedTLS missing at $MB"; exit 1; }
# upstream patch -> copy (submodule untouched)
cp "$MB/library/x509.c" "$B/patched/library/x509.c"
patch -s "$B/patched/library/x509.c" < "$AA/patches/mbedtls-3.6.7-x509-utc-offset.patch"
# link-only stub sources from upstream's symbol list (libc.so.2 comes from the SDK)
python3 -I - "$AA/tools/link_providers.json" "$B/stubs" <<'EOF'
import json, sys
for p in json.load(open(sys.argv[1])):
    if p['soname'] == 'libc.so.2':
        continue
    with open(f"{sys.argv[2]}/{p['soname']}.s", 'w') as f:
        f.write('.text\n.align 2\n' + ''.join(f'.global {n}\n.type {n},@function\n{n}:\n .long 0\n' for n in sorted(set(p['symbols']))))
    print(p['soname'])
EOF
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$AA:/aa:ro" -v "$MB:/mb:ro" -v "$B:/b" -v "$HERE/../naa/include:/naainc:ro" -v "$HERE/aadl.c:/w/aadl.c:ro" -v "$HERE/aa_pipe_qnx.c:/w/aa_pipe_qnx.c:ro" -v "$HERE/hpbench.c:/w/hpbench.c:ro" -v "$HERE/cicaalive-tap.c:/w/cicaalive-tap.c:ro" -v "$HERE/vtapfeed.c:/w/vtapfeed.c:ro" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
CC=ntosh-gcc-3.3.5; CXX=ntosh-g++-3.3.5
cd /b
# ---- libcicaa.so (flags as upstream build_libcicaa) ----
F="-m4 -ml -std=c99 -D_QNX_SOURCE -fPIC -Os -Wall -DMBEDTLS_CONFIG_FILE=<cicaa_config.h> -I/aa/src/libcicaa -I/aa/src/common -I/mb/include -I/mb/library"
objs=""; nw=0
for f in /mb/library/*.c; do
  n=$(basename $f .c)
  case $n in net_sockets|timing) continue ;; esac
  [ $n = x509 ] && f=/b/patched/library/x509.c
  o=obj/$n.o
  if [ ! -f $o ] || [ $n = x509 ]; then $CC $F -c $f -o $o 2>>obj/mbedtls-warn.txt; fi
  objs="$objs $o"
done
for n in aa_core aa_usb_qnx cicaa aa_video aa_video_native; do
  $CC $F -c /aa/src/libcicaa/$n.c -o obj/$n.o; objs="$objs obj/$n.o"
done
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa.so $objs -lusbdi -lasound -lc
ntosh-strip --strip-unneeded libcicaa.so
# ---- libcicaa-pipe.so (EMULATOR ONLY): same objects, but upstream aa_usb_qnx.c renamed to aa_usbreal_* and our
#      emu/aa/aa_pipe_qnx.c providing aa_usb_open/close (host pipe when /mnt/hbdebug/aap/transport.pipe exists) ----
$CC $F -Daa_usb_open=aa_usbreal_open -Daa_usb_close=aa_usbreal_close -c /aa/src/libcicaa/aa_usb_qnx.c -o obj/aa_usb_real.o
$CC $F -c /w/aa_pipe_qnx.c -o obj/aa_pipe_qnx.o
pobjs=$(echo $objs | sed "s# obj/aa_usb_qnx.o# obj/aa_usb_real.o obj/aa_pipe_qnx.o#")
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa-pipe.so $pobjs -lusbdi -lasound -lc
ntosh-strip --strip-unneeded libcicaa-pipe.so
# ---- native AA (emu/naa): same sources, AAP_DIR re-pointed to /mnt/hbuser/naa by emu/naa/include/aap_paths.h ----
#      libcicaa-naa.so (car transport) and libcicaa-naa-pipe.so (EMULATOR ONLY, host pipe); mbedTLS objects shared
FN=$(echo "$F" | sed "s#-I/aa/src/common#-I/naainc -I/aa/src/common#")
nobjs=$(echo $objs | sed "s# obj/\(aa_core\|aa_usb_qnx\|cicaa\|aa_video\|aa_video_native\)\.o##g")
for n in aa_core aa_usb_qnx cicaa aa_video aa_video_native; do $CC $FN -c /aa/src/libcicaa/$n.c -o obj/naa_$n.o; done
$CC $FN -Daa_usb_open=aa_usbreal_open -Daa_usb_close=aa_usbreal_close -c /aa/src/libcicaa/aa_usb_qnx.c -o obj/naa_aa_usb_real.o
$CC $FN -c /w/aa_pipe_qnx.c -o obj/naa_aa_pipe_qnx.o
N="obj/naa_aa_core.o obj/naa_cicaa.o obj/naa_aa_video.o obj/naa_aa_video_native.o"
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa-naa.so $nobjs $N obj/naa_aa_usb_qnx.o -lusbdi -lasound -lc
$CC -m4 -ml -shared -Wl,-z,defs -Wl,-soname,libcicaa.so -o libcicaa-naa-pipe.so $nobjs $N obj/naa_aa_usb_real.o obj/naa_aa_pipe_qnx.o -lusbdi -lasound -lc
ntosh-strip --strip-unneeded libcicaa-naa.so libcicaa-naa-pipe.so
$CC -m4 -ml -Os -Wall -o hpbench /w/hpbench.c && ntosh-strip hpbench
# cicaalive-tap (EMULATOR ONLY): /cicaa_live ring -> Annex-B -> video cic-hostpipe -> host decoder -> SM501 host overlay (aa-notes/aa-inwindow.md)
$CC -m4 -ml -Os -Wall -I/aa/src/libcicaa -I/aa/src/common -o cicaalive-tap /w/cicaalive-tap.c && ntosh-strip cicaalive-tap
# vtapfeed (EMULATOR ONLY test producer): upstream aa_video.o + aa_video_native.o (unchanged) fed from an H.264 file
$CC $F -c /w/vtapfeed.c -o obj/vtapfeed.o && $CC -m4 -ml -o vtapfeed obj/vtapfeed.o obj/aa_video.o obj/aa_video_native.o && ntosh-strip vtapfeed
echo "mbedTLS warnings (not shown): $(grep -c warning obj/mbedtls-warn.txt || true)"
# ---- AAPlugin.so (as upstream build_plugin) ----
libs=""
for s in stubs/*.s; do so=$(basename $s .s)
  ntosh-as -little -o stubs/$so.o $s
  ntosh-ld -EL -shared -soname $so -o stubs/$so stubs/$so.o
  libs="$libs stubs/$so"; done
$CXX -m4 -ml -fPIC -Os -Wall -fno-exceptions -fno-rtti -fcheck-new -I/aa/src/plugin -I/aa/src/common \
    -c /aa/src/plugin/AAPlugin.cpp -o obj/AAPlugin.o
ntosh-ld -EL -shared -soname AAPlugin.so -z defs -o AAPlugin.so obj/AAPlugin.o $libs $QNX_TARGET/shle/lib/libc.so.2 \
    $QNX_HOST/usr/lib/gcc-lib/sh-unknown-nto-qnx6.3.0/3.3.5/pic/libgcc.a
# ---- aadl (emulator diagnostic: dlopen + dlerror) ----
$CC -m4 -ml -Os -Wall -o aadl /w/aadl.c && ntosh-strip aadl
for so in AAPlugin.so libcicaa.so libcicaa-pipe.so libcicaa-naa.so libcicaa-naa-pipe.so; do
  echo "== $so"; ntosh-readelf -d $so | grep -E "NEEDED|SONAME"
  ntosh-nm -D $so | grep -E " T (pluginAppInfo|cicaa_)| [DB] pluginAppInfo" || true
done
ntosh-gcc-3.3.5 --version | head -1
ls -l AAPlugin.so libcicaa.so libcicaa-pipe.so libcicaa-naa.so libcicaa-naa-pipe.so aadl hpbench cicaalive-tap vtapfeed
'
