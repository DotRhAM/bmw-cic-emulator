#!/bin/sh
# emulator/image/mkimg-naa.sh -> var/images/cic-naa.ifs : the cic-play image (mk-cic-spec.py) with SYNTHETIC coding us-best + REMOTE_HMI=-
# (plugins allowed, as every plugin/AA run), Plugins/NAA (the NAA shim), /usr/bin/naad + /usr/bin/naasup, libcicaa-naa-pipe.so as
# etc/aa/libcicaa.so (+ the car's libusbdi/libasound it links against), hu.crt/hu.key (copied BY PATH from emu/aa/stage; never
# printed), etc/cic-naa.sh (emulator/guest/boot), etc/naa/naa.conf (the default settings, emu/naa/naa.conf), the route module /usr/bin/naaroute + fake dev-videoctrl (emulator/guest/fakes/videoctrl) + vctl (test tool).  No AAPlugin.  Boot: emulator/runner/cic-play.py --naa.  Prerequisites: ./build.sh, emu/aa/build.sh,
# emu/aa/stage (NOBOOT=1 ./run.sh stage aa in emu/aa), emulator/guest/fakes/videoctrl/build.sh.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; S=$EMU_AA/stage; mkdir -p "$SPECS" "$IMAGE_WORK"
for f in hu.crt hu.key car/libusbdi.so.2 car/libasound.so.2; do [ -f "$S/$f" ] || { echo "missing emu/aa/stage/$f"; exit 2; }; done
[ -f "$EMU_AA/build/libcicaa-naa-pipe.so" ] || { echo "missing emu/aa/build/libcicaa-naa-pipe.so (emu/aa/build.sh)"; exit 2; }
C=$IMAGE_WORK/coding-cicnaa; rm -rf "$C"
python3 "$FW_TOOLS/mkcoding_v.py" "$C" $(sed 's/#.*//' "$PROFILE_DIR/coding.args") --set REMOTE_HMI=- > /dev/null
rm -f "$C/APIX_CID"; echo 'SYNTHETIC coding for emulator experiments, NOT read from the car. us-best.args + REMOTE_HMI=-' > "$C/SYNTHETIC.txt"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/NAA
N=$EMU_NAA; A=$EMU_AA; F=$GUEST_FAKES
X="$P/NaaShim.manifest=$N/NaaShim.manifest,$P/NaaShim.xml=$N/NaaShim.xml,$P/NaaShim.so=$N/build/NaaShim.so"
X="$X,usr/bin/naad=$N/build/naad,usr/bin/naasup=$N/build/naasup,etc/cic-naa.sh=$GUEST_BOOT/cic-naa.sh,etc/naa/naa.conf=$N/naa.conf"
X="$X,usr/bin/naaroute=$N/build/naaroute,usr/bin/dev-videoctrl=$F/videoctrl/build/fake-videoctrl,usr/bin/vctl=$F/videoctrl/build/vctl,usr/bin/naaroute-car=$N/build/naaroute-car"
X="$X,etc/aa/libcicaa.so=$A/build/libcicaa-naa-pipe.so,etc/aa/hu.crt=$A/stage/hu.crt,etc/aa/hu.key=$A/stage/hu.key"
X="$X,lib/libusbdi.so.2=$A/stage/car/libusbdi.so.2,lib/libasound.so.2=$A/stage/car/libasound.so.2"
M4V_CODING="$C" M4V_EXTRA="$X" python3 -I "$HERE/mk-m4v-spec.py" > "$SPECS/m4v-cicnaa.json"
python3 -I "$HERE/mk-cic-spec.py" "$SPECS/m4v-cicnaa.json" > "$SPECS/cic-naa.json"
python3 -I - "$SPECS/cic-naa.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
s['files'] = [f for f in s['files'] if f['path'] != 'etc/coding/APIX_CID']
for f in s['files']:
    if f['path'] in ('usr/bin/naad', 'usr/bin/naasup', 'usr/bin/naaroute', 'usr/bin/dev-videoctrl', 'usr/bin/vctl', 'usr/bin/naaroute-car') or '.so' in f['path'].rsplit('/', 1)[-1] and ('NAA' in f['path'] or f['path'].startswith(('etc/aa/', 'lib/libusbdi', 'lib/libasound'))):
        f['mode'] = '0o555'; f['align'] = 4096
    if f['path'] == 'etc/cic-naa.sh': f['mode'] = '0o555'
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
mkdir -p "$IMAGES"; python3 -I "$HERE/mkifs.py" "$SPECS/cic-naa.json" "$IMAGES/cic-naa.ifs" > /dev/null
echo "image var/images/cic-naa.ifs ($(wc -c < "$IMAGES/cic-naa.ifs") B)"
