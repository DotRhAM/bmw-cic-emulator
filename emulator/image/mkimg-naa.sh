#!/bin/sh
# emulator/image/mkimg-naa.sh -> var/images/cic-naa.ifs : the cic-play image (mk-cic-spec.py) with the profile's coding (REMOTE_HMI=-: plugins
# allowed), Plugins/NAA (the NAA shim), /usr/bin/naad + /usr/bin/naasup, libcicaa-naa-pipe.so as etc/aa/libcicaa.so (+ the car's
# libusbdi/libasound it links against), hu.crt/hu.key (the AA repo's head-unit certificate, copied BY PATH, never printed), etc/naa/naa.conf
# (the default settings, emu/naa/naa.conf), the route module /usr/bin/naaroute + fake dev-videoctrl (emulator/guest/fakes/videoctrl) + vctl
# (test tool).  No AAPlugin.  Boot: emulator/runner/cic-play.py --naa (cic.sh with CIC_NAA=1).
# Prerequisites: emulator/build-all.sh (the guest binaries), firmware/tools/extract_aa_carfs.py (the car's USB/audio libs).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
for f in libusbdi.so.2 libasound.so.2; do [ -f "$AA_CARFS/$f" ] || { echo "missing $AA_CARFS/$f (run: python3 firmware/tools/extract_aa_carfs.py)"; exit 2; }; done
for f in AAHU.CRT AAHU.KEY; do [ -f "$AA_CERT/$f" ] || { echo "missing $AA_CERT/$f (third_party/bmw-cic-androidauto)"; exit 2; }; done
[ -f "$EMU_AA/build/libcicaa-naa-pipe.so" ] || { echo "missing emu/aa/build/libcicaa-naa-pipe.so (emu/aa/build.sh)"; exit 2; }
C=$IMAGE_WORK/coding-cicnaa; mkcoding "$C"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/NAA
N=$EMU_NAA; A=$EMU_AA; F=$GUEST_FAKES
X="$P/NaaShim.manifest=$N/NaaShim.manifest,$P/NaaShim.xml=$N/NaaShim.xml,$P/NaaShim.so=$N/build/NaaShim.so"
X="$X,usr/bin/naad=$N/build/naad,usr/bin/naasup=$N/build/naasup,etc/naa/naa.conf=$N/naa.conf"
X="$X,usr/bin/naaroute=$N/build/naaroute,usr/bin/dev-videoctrl=$F/videoctrl/build/fake-videoctrl,usr/bin/vctl=$F/videoctrl/build/vctl,usr/bin/naaroute-car=$N/build/naaroute-car"
X="$X,etc/aa/libcicaa.so=$A/build/libcicaa-naa-pipe.so,etc/aa/hu.crt=$AA_CERT/AAHU.CRT,etc/aa/hu.key=$AA_CERT/AAHU.KEY"
X="$X,lib/libusbdi.so.2=$AA_CARFS/libusbdi.so.2,lib/libasound.so.2=$AA_CARFS/libasound.so.2"
mkspec "$C" "$X" "$SPECS/cic-naa.json"
python3 -I "$HERE/mkifs.py" "$SPECS/cic-naa.json" "$IMAGES/cic-naa.ifs" > /dev/null
echo "image var/images/cic-naa.ifs ($(wc -c < "$IMAGES/cic-naa.ifs") B)"
