#!/bin/sh
# emu/app/mkimg.sh -> var/images/cic-app.ifs : the cic-play image (ifs/mk-cic-spec.py) with SYNTHETIC coding us-best + REMOTE_HMI=-
# (plugins allowed, as every plugin/AA run), Plugins/APS (handoff shim), /usr/bin/napp + /usr/bin/appd.  Guest script: the
# unchanged /etc/cic.sh.  Boot/test with emulator/runner/app-play.py.  Prerequisite: ./build.sh.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../emulator/paths.sh"
C=$HERE/build/coding-cicapp; rm -rf "$C"
python3 "$EMU/m4v/mkcoding_v.py" "$C" $(sed 's/#.*//' "$EMU/m4v/coding/us-best.args") --set REMOTE_HMI=- > /dev/null
rm -f "$C/APIX_CID"; echo 'SYNTHETIC coding for emulator experiments, NOT read from the car. us-best.args + REMOTE_HMI=-' > "$C/SYNTHETIC.txt"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/APS
X="$P/AppShim.manifest=../app/AppShim.manifest,$P/AppShim.xml=../app/AppShim.xml,$P/AppShim.so=../app/build/AppShim.so"
X="$X,usr/bin/napp=../app/build/napp,usr/bin/appd=../app/build/appd"
cd "$EMU/ifs"
M4V_CODING="$C" M4V_EXTRA="$X" python3 -I mk-m4v-spec.py > "$HERE/build/m4v-cicapp.json"
cp "$HERE/build/m4v-cicapp.json" m4v-cicapp.json
python3 -I mk-cic-spec.py m4v-cicapp.json > cic-app.json
python3 -I - cic-app.json <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
s['files'] = [f for f in s['files'] if f['path'] != 'etc/coding/APIX_CID']
for f in s['files']:
    if f['path'] in ('usr/bin/napp', 'usr/bin/appd') or f['path'].endswith('AppShim.so'):
        f['mode'] = '0o555'; f['align'] = 4096
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
mkdir -p "$IMAGES"; python3 -I mkifs.py cic-app.json "$IMAGES/cic-app.ifs" > /dev/null
echo "image var/images/cic-app.ifs ($(wc -c < "$IMAGES/cic-app.ifs") B)"
