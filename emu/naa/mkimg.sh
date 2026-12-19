#!/bin/sh
# emu/naa/mkimg.sh -> var/images/cic-naa.ifs : the cic-play image (ifs/mk-cic-spec.py) with SYNTHETIC coding us-best + REMOTE_HMI=-
# (plugins allowed, as every plugin/AA run), Plugins/NAA (the NAA shim), /usr/bin/naad + /usr/bin/naasup, libcicaa-naa-pipe.so as
# etc/aa/libcicaa.so (+ the car's libusbdi/libasound it links against), hu.crt/hu.key (copied BY PATH from emu/aa/stage; never
# printed), etc/cic-naa.sh, etc/naa/naa.conf (the default settings, emu/naa/naa.conf), the route module /usr/bin/naaroute + fake dev-videoctrl (emu/fakes/videoctrl) + vctl (test tool).  No AAPlugin.  Boot: emu/run/cic-play.py --naa.  Prerequisites: ./build.sh, emu/aa/build.sh,
# emu/aa/stage (NOBOOT=1 ./run.sh stage aa in emu/aa), emu/fakes/videoctrl/build.sh.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../emulator/paths.sh"; S=$EMU_AA/stage
for f in hu.crt hu.key car/libusbdi.so.2 car/libasound.so.2; do [ -f "$S/$f" ] || { echo "missing emu/aa/stage/$f"; exit 2; }; done
[ -f "$EMU/aa/build/libcicaa-naa-pipe.so" ] || { echo "missing emu/aa/build/libcicaa-naa-pipe.so (emu/aa/build.sh)"; exit 2; }
C=$HERE/build/coding-cicnaa; rm -rf "$C"
python3 "$EMU/m4v/mkcoding_v.py" "$C" $(sed 's/#.*//' "$EMU/m4v/coding/us-best.args") --set REMOTE_HMI=- > /dev/null
rm -f "$C/APIX_CID"; echo 'SYNTHETIC coding for emulator experiments, NOT read from the car. us-best.args + REMOTE_HMI=-' > "$C/SYNTHETIC.txt"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/NAA
X="$P/NaaShim.manifest=../naa/NaaShim.manifest,$P/NaaShim.xml=../naa/NaaShim.xml,$P/NaaShim.so=../naa/build/NaaShim.so"
X="$X,usr/bin/naad=../naa/build/naad,usr/bin/naasup=../naa/build/naasup,etc/cic-naa.sh=../m4/etc/cic-naa.sh,etc/naa/naa.conf=../naa/naa.conf"
X="$X,usr/bin/naaroute=../naa/build/naaroute,usr/bin/dev-videoctrl=../fakes/videoctrl/build/fake-videoctrl,usr/bin/vctl=../fakes/videoctrl/build/vctl,usr/bin/naaroute-car=../naa/build/naaroute-car"
X="$X,etc/aa/libcicaa.so=../aa/build/libcicaa-naa-pipe.so,etc/aa/hu.crt=../aa/stage/hu.crt,etc/aa/hu.key=../aa/stage/hu.key"
X="$X,lib/libusbdi.so.2=../aa/stage/car/libusbdi.so.2,lib/libasound.so.2=../aa/stage/car/libasound.so.2"
cd "$EMU/ifs"
M4V_CODING="$C" M4V_EXTRA="$X" python3 -I mk-m4v-spec.py > "$HERE/build/m4v-cicnaa.json"
cp "$HERE/build/m4v-cicnaa.json" m4v-cicnaa.json
python3 -I mk-cic-spec.py m4v-cicnaa.json > cic-naa.json
python3 -I - cic-naa.json <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
s['files'] = [f for f in s['files'] if f['path'] != 'etc/coding/APIX_CID']
for f in s['files']:
    if f['path'] in ('usr/bin/naad', 'usr/bin/naasup', 'usr/bin/naaroute', 'usr/bin/dev-videoctrl', 'usr/bin/vctl', 'usr/bin/naaroute-car') or '.so' in f['path'].rsplit('/', 1)[-1] and ('NAA' in f['path'] or f['path'].startswith(('etc/aa/', 'lib/libusbdi', 'lib/libasound'))):
        f['mode'] = '0o555'; f['align'] = 4096
    if f['path'] == 'etc/cic-naa.sh': f['mode'] = '0o555'
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
mkdir -p "$IMAGES"; python3 -I mkifs.py cic-naa.json "$IMAGES/cic-naa.ifs" > /dev/null
echo "image var/images/cic-naa.ifs ($(wc -c < "$IMAGES/cic-naa.ifs") B)"
