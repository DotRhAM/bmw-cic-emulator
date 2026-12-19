#!/bin/sh
# emu/aa/run.sh NAME VARIANT [extra mkcod args...]      e.g.  ./run.sh rhA1 aa --set REMOTE_HMI=-
#   VARIANT: aa   -> Plugins/AAP/{AAPlugin.manifest,AAPlugin.xml,AAPlugin.so} (unmodified upstream manifest + xml)
#            none -> no plugin directory (baseline); the rest of the staging (hbdebug, io-usb) is identical
#   PIPE=1: stage libcicaa-pipe.so as libcicaa.so, touch transport.pipe, boot emu/qemu-build (patch 0024) with a cic-hostpipe
#           through hprelay.py (lazy) to 127.0.0.1:${PIPEPORT:-5277} (phone AA head unit server via adb forward) and one to hpecho.py (hpbench). aa-notes/aa-transport.md
#   VIDEO=1 (with PIPE=1): a third cic-hostpipe (addr 0x06200000) to vidsink.py; guest runs /usr/bin/cicaalive-tap (reads /cicaa_live,
#           sends Annex-B H.264); host decodes it into the SM501 host overlay (aa-notes/aa-inwindow.md) and records emu/run/aa-video-NAME.h264
#           VFEED=1 additionally: no phone session (AA_NOAUTO), vtapfeed plays stage/vtest.h264 (ffmpeg testsrc2) through the same ring.
# Image cod-aa-NAME = emu/m4v/coding/us-best.args + extra args, plus (both variants):
#   etc/aa.sh (guest script, guard kept), etc/aa/{libcicaa.so,hu.crt,hu.key}, sbin/io-usb, lib/libusbdi.so.2,
#   lib/libasound.so.2, lib/dll/devu-ohci.so  (car binaries copied READ-ONLY out of private/dumps/; see stage()).
# hu.crt/hu.key are COPIED BY PATH from third_party/bmw-cic-androidauto/certs (CLAUDE.md 6.3 exception): never printed,
# never committed.  No cicaalive / dspload is staged: nothing touches a DSP.
# One QEMU boot through m4v-run.py; waits while >= 2 qemu-system-sh4 run machine-wide.
set -e
N=aa-$1; V=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
S=$HERE/stage
mkdir -p "$S/car"
# ---- stage (idempotent) ----
[ -f "$S/car/io-usb" ] || python3 -I - "$ROOT/private/dumps/flash-20261215/fs0p2.img" "$S/car/io-usb" <<'EOF'
import sys   # sbin/io-usb from the fs0p2 ImageFS (offset/size from analysis/boot/ifs-directory-listing.txt)
f = open(sys.argv[1], 'rb'); f.seek(0x4de000); b = f.read(0x1e02b); assert b[:4] == b'\x7fELF'; open(sys.argv[2], 'wb').write(b)
EOF
# libusbdi.so.2 / libasound.so.2 / devu-ohci.so: byte-identical to the fs0p2 carve (cmp, 2026-12-18)
for f in libusbdi.so.2 libasound.so.2 dll/devu-ohci.so; do
  [ -f "$S/car/$(basename $f)" ] || cp "$ROOT/private/dumps/lib-20261215/lib/$f" "$S/car/"; done
chmod u+w "$S/car/"*
[ -f "$S/hu.crt" ] || cp "$ROOT/third_party/bmw-cic-androidauto/certs/AAHU.CRT" "$S/hu.crt"
[ -f "$S/hu.key" ] || cp "$ROOT/third_party/bmw-cic-androidauto/certs/AAHU.KEY" "$S/hu.key"
chmod 600 "$S/hu.crt" "$S/hu.key"
cp "$HERE/../m4/etc/aa.sh" "$S/aa.sh"
LIB=libcicaa.so; [ -n "${PIPE:-}" ] && LIB=libcicaa-pipe.so
X="etc/aa.sh=../aa/stage/aa.sh,etc/aa/libcicaa.so=../aa/build/$LIB,usr/bin/hpbench=../aa/build/hpbench,etc/aa/hu.crt=../aa/stage/hu.crt,etc/aa/hu.key=../aa/stage/hu.key"
X="$X,sbin/io-usb=../aa/stage/car/io-usb,lib/libusbdi.so.2=../aa/stage/car/libusbdi.so.2,lib/libasound.so.2=../aa/stage/car/libasound.so.2"
X="$X,lib/dll/devu-ohci.so=../aa/stage/car/devu-ohci.so,usr/bin/aadl=../aa/build/aadl,usr/bin/cicaalive-tap=../aa/build/cicaalive-tap,usr/bin/vtapfeed=../aa/build/vtapfeed,etc/aa/vtest.h264=../aa/stage/vtest.h264"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/AAP
U=../../third_party/bmw-cic-androidauto/src/plugin
case $V in
  aa)   X="$X,$P/AAPlugin.manifest=$U/AAPlugin.manifest,$P/AAPlugin.xml=$U/AAPlugin.xml,$P/AAPlugin.so=../aa/build/AAPlugin.so" ;;
  none) ;;
  *) echo "variant?"; exit 2 ;;
esac
export M4V_EXTRA="$X"
cd "$HERE/../m4v/coding"
python3 mkcod.py "$N" us-best.args "$@"
# M4V_EXTRA files are 0444 and unaligned; executables and shared objects need 0555 + 4 KiB alignment (as m4seed.json)
cd ../../ifs
python3 -I - "cod-$N.json" <<'EOF'
import json, sys
s = json.load(open(sys.argv[1]))
for f in s['files']:
    if f['path'] in ('sbin/io-usb', 'usr/bin/aadl', 'usr/bin/hpbench', 'usr/bin/cicaalive-tap', 'usr/bin/vtapfeed') or '.so' in f['path'].rsplit('/', 1)[-1]:
        f['mode'] = '0o555'; f['align'] = 4096
json.dump(s, open(sys.argv[1], 'w'), indent=1)
EOF
python3 -I mkifs.py "cod-$N.json" "out/cod-$N.ifs" > /dev/null
[ -n "${NOBOOT:-}" ] && { echo "image out/cod-$N.ifs built (NOBOOT)"; exit 0; }
cd ../run
w=0
while [ "$(pgrep -x qemu-system-sh4 | wc -l)" -ge 2 ]; do
  [ $w -ge 2700 ] && { echo "QEMU-BUSY: gave up after ${w}s"; exit 3; }
  sleep 30; w=$((w + 30)); done
echo "boot $N (waited ${w}s)"
QX=""; SETUP=""; QEMU=../qemu-build/qemu-system-sh4; EP=""
if [ -n "${PIPE:-}" ]; then
  # host pipe to the phone's AA head unit server (adb forward tcp:5277 tcp:5277) + a second pipe to a local echo server (hpbench)
  QEMU=../qemu-build/qemu-system-sh4
  BP=${BENCHPORT:-15277}
  python3 -I ../aa/hpecho.py $BP & EP=$!
  # lazy relay: the phone connection is opened at the guest's first write, not at QEMU start (hprelay.py)
  RP=${RELAYPORT:-15278}; rm -f hprelay-$N.log
  python3 -I ../aa/hprelay.py $RP ${PIPEPORT:-5277} hprelay-$N.log & RL=$!; EP="$EP $RL"
  sleep 1
  QX="-chardev socket,id=aa,host=127.0.0.1,port=$RP,reconnect-ms=1000 -device cic-hostpipe,chardev=aa"
  QX="$QX -chardev socket,id=hpb,host=127.0.0.1,port=$BP,reconnect-ms=1000 -device cic-hostpipe,chardev=hpb,addr=0x06100000"
  SETUP="export AA_PIPE=1;LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib /usr/bin/hpbench 06100000 2"
  if [ -n "${VIDEO:-}" ]; then
    # AA video tap: guest cicaalive-tap -> cic-hostpipe @0x06200000 -> vidsink.py (host decoder -> SM501 host overlay, patch 0025,
    # shown in the QEMU screen/screendumps; + recording)
    VP=${VIDPORT:-15279}; OV=${TMPDIR:-/tmp}/aa-overlay-$N.bin; rm -f vidsink-$N.log vidsink-$N.log.ffmpeg aa-video-$N.h264 "$OV"
    python3 -I ../aa/vidsink.py $VP "$OV" vidsink-$N.log --record aa-video-$N.h264 & VS=$!; EP="$EP $VS"
    sleep 1
    QX="$QX -chardev socket,id=vid,host=127.0.0.1,port=$VP,reconnect-ms=100 -device cic-hostpipe,chardev=vid,addr=0x06200000 -global sysbus-sm501.host-overlay=$OV"
    SETUP="$SETUP;export AA_VTAP=1"
    # VFEED=1: no phone; vtapfeed (upstream aa_video producer) plays etc/aa/vtest.h264 into the ring instead (plumbing test)
    [ -n "${VFEED:-}" ] && SETUP="$SETUP;export AA_VFEED=1 AA_NOAUTO=1"
  fi
fi
python3 m4v-run.py --qemu "$QEMU" --qextra "$QX" --setup "$SETUP" --ifs ../ifs/out/cod-$N.ifs --script 'ksh /etc/aa.sh' --secs ${SECS:-120} --shots ${SHOTS:-45,80,120} --otf --eep \
  --mtpargs="-q /etc/mtp-queue.txt" --tag cod-$N \
  --post 'ls -l /usr/Hmi/data/ro/Plugins /usr/Hmi/data/ro/Plugins/AAP /mnt/hbdebug/aap /mnt/hbdebug/aap/logs;echo PROFILE-BEGIN;cat /mnt/hbdebug/aap/hmi_profile.txt;echo PROFILE-END;echo PLUGINLOG-BEGIN;cat /mnt/hbdebug/aap/logs/plugin.log;echo PLUGINLOG-END;echo CICAALOG-BEGIN;cat /mnt/hbdebug/aap/logs/cicaa.log;echo CICAALOG-END;LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib aadl /mnt/hbdebug/aap/libcicaa.so;ls /dev/io-usb;pidin -p HmiMain;pidin -p io-usb;echo PIDIN-END;/usr/bin/sloginfo;echo SLOG-END;cat /dev/shmem/otf.log;echo OTFLOG-END' > cod-$N.res 2>&1
[ -n "$EP" ] && kill $EP
if [ -n "${VIDEO:-}" ] && [ -s aa-video-$N.h264 ]; then
  # last decoded frame + decoder check (host)
  /opt/homebrew/bin/ffmpeg -loglevel error -y -f h264 -i aa-video-$N.h264 -update 1 aa-video-$N-last.png 2> aa-video-$N.decode.txt || true
  /opt/homebrew/bin/ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=width,height,nb_read_frames -of csv=p=0 aa-video-$N.h264 >> aa-video-$N.decode.txt 2>&1 || true
  tail -3 vidsink-$N.log
fi
tail -1 cod-$N.res
