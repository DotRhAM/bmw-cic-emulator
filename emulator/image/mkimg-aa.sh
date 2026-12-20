#!/bin/sh
# emulator/image/mkimg-aa.sh -> var/images/cic-aa.ifs : the cic-play image (mk-cic-spec.py) with
#   - the profile's coding (REMOTE_HMI=-: plugins allowed)
#   - Plugins/AAP (unmodified upstream manifest + xml, our build of AAPlugin.so), libcicaa-pipe.so as etc/aa/libcicaa.so, hu.crt/hu.key
#     (the AA repo's head-unit certificate, copied BY PATH, never printed), car io-usb + libs, cicaalive-tap (installed as
#     /mnt/hbdebug/aap/cicaalive by cic.sh with CIC_AA=1).  Boot with `emulator/runner/cic-play.py --aa` (cic-hostpipe, patch 0024, is in var/qemu/build).
# Prerequisites: emulator/build-all.sh (the guest binaries), firmware/tools/extract_aa_carfs.py (the car's io-usb and libs).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
for f in io-usb libusbdi.so.2 libasound.so.2 devu-ohci.so; do [ -f "$AA_CARFS/$f" ] || { echo "missing $AA_CARFS/$f (run: python3 firmware/tools/extract_aa_carfs.py)"; exit 2; }; done
for f in AAHU.CRT AAHU.KEY; do [ -f "$AA_CERT/$f" ] || { echo "missing $AA_CERT/$f (third_party/bmw-cic-androidauto)"; exit 2; }; done
C=$IMAGE_WORK/coding-cicaa; mkcoding "$C"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/AAP; U=$THIRD_PARTY/bmw-cic-androidauto/src/plugin; A=$EMU_AA; S=$AA_CARFS
X="etc/aa-most.txt=$A/aa-most.txt,etc/aa/libcicaa.so=$A/build/libcicaa-pipe.so,etc/aa/hu.crt=$AA_CERT/AAHU.CRT,etc/aa/hu.key=$AA_CERT/AAHU.KEY"
X="$X,sbin/io-usb=$S/io-usb,lib/libusbdi.so.2=$S/libusbdi.so.2,lib/libasound.so.2=$S/libasound.so.2"
X="$X,lib/dll/devu-ohci.so=$S/devu-ohci.so,usr/bin/cicaalive-tap=$A/build/cicaalive-tap,usr/bin/aadl=$A/build/aadl"
X="$X,$P/AAPlugin.manifest=$U/AAPlugin.manifest,$P/AAPlugin.xml=$U/AAPlugin.xml,$P/AAPlugin.so=$A/build/AAPlugin.so"
mkspec "$C" "$X" "$SPECS/cic-aa.json"
python3 -I "$HERE/mkifs.py" "$SPECS/cic-aa.json" "$IMAGES/cic-aa.ifs" > /dev/null
echo "image var/images/cic-aa.ifs ($(wc -c < "$IMAGES/cic-aa.ifs") B)"
