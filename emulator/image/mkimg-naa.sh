#!/bin/sh
# emulator/image/mkimg-naa.sh -> var/images/cic-naa.ifs : the cic image (mk-cic-spec.py) with the profile's coding (REMOTE_HMI=-: plugins
# allowed) and the app platform with native Android Auto installed, laid out as the base installer + `install-app naa` leave a car:
#   Plugins/APP/CicApps.{manifest,xml,so}   the platform shim (the emulator build: + RAM log for the tests)
#   /etc/cicapps/...                        the HDD tree (boot.sh, bin/cicsup, bin/cicprobe, bin/app.sh, etc/cicsup.conf, apps/naa/*
#                                           from car/apps/naa/files.txt, IMAGE column); cic.sh (CIC_APPS=1) copies it to
#                                           /mnt/hbuser/cicapps (RAM stand-in), the shim's boot hook then starts the supervisor
#   /etc/cicapps-extra/example/...          the example app, not installed (tests install it with app.sh)
#   the car's tools at the car's paths that app.sh and the launcher use; the car's libusbdi/libasound (libcicaa); dev-videoctrl (the
#   emulator's fake of the car's video capture driver), vctl and naaroute-car (test tools).
# The emulator's cicsup.conf: ssh=off (no network in this image), console=/dev/ser1 (the tests read the supervisor's lines and the apps'
# output on the console).  Boot: cic run --app naa.
# Prerequisites: emulator/build-all.sh (the guest binaries, car/platform, car/apps/*), firmware/tools/extract_aa_carfs.py.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
for f in libusbdi.so.2 libasound.so.2; do [ -f "$AA_CARFS/$f" ] || { echo "missing $AA_CARFS/$f (run: python3 firmware/tools/extract_aa_carfs.py)"; exit 2; }; done
PB=$CAR_PLATFORM/build
for f in CicApps-emu.so cicsup cicprobe; do [ -f "$PB/$f" ] || { echo "missing $PB/$f (sh car/platform/build.sh)"; exit 2; }; done
C=$IMAGE_WORK/coding-cicnaa; mkcoding "$C"
W=$IMAGE_WORK/cicapps-naa; rm -rf "$W"; mkdir -p "$W"
: > "$W/empty"
{ sed 's/^ssh=on$/ssh=off/' "$CAR_PLATFORM/cicsup.conf"; echo "console=/dev/ser1"; } > "$W/cicsup.conf"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/APP
X="$P/CicApps.manifest=$CAR_PLATFORM/CicApps.manifest,$P/CicApps.xml=$CAR_PLATFORM/CicApps.xml,$P/CicApps.so=$PB/CicApps-emu.so"
T="boot.sh=$CAR_PLATFORM/boot.sh,bin/cicsup=$PB/cicsup,bin/cicprobe=$PB/cicprobe,bin/app.sh=$CAR_PLATFORM/app.sh,etc/cicsup.conf=$W/cicsup.conf"
T="$T,$(python3 -I "$CAR_PLATFORM/apppkg.py" spec naa image apps/naa "$W/empty")"
echo "$T" | tr ',' '\n' | sed 's/=.*//' > "$W/cicapps.list"
X="$X,etc/cicapps.list=$W/cicapps.list,$(echo "$T" | tr ',' '\n' | sed 's#^#etc/cicapps/#' | tr '\n' ',' | sed 's/,$//')"
X="$X,$(python3 -I "$CAR_PLATFORM/apppkg.py" spec example image etc/cicapps-extra/example "$W/empty")"
F=$GUEST_FAKES; E=$ROOT/$(python3 -I -c "import json,sys; print(json.load(open(sys.argv[1]))['firmware']['installer_carfs'])" "$PROFILE_DIR/profile.json")
X="$X,usr/bin/dev-videoctrl=$F/videoctrl/build/fake-videoctrl,usr/bin/vctl=$F/videoctrl/build/vctl,usr/bin/naaroute-car=$CAR_NAA/build/naaroute-car"
X="$X,lib/libusbdi.so.2=$AA_CARFS/libusbdi.so.2,lib/libasound.so.2=$AA_CARFS/libasound.so.2"
X="$X,usr/bin/rm=$E/root/usr/bin/rm,usr/bin/touch=$E/root/usr/bin/touch,sbin/pipe=$E/root/sbin/pipe,bin/sync=$E/root/bin/sync"
for f in ls sleep; do X="$X,mnt/EFS_RO/bin/$f=$E/efs/bin/$f"; done
for f in chmod cmp grep; do X="$X,mnt/EFS_RO/opt/bin/$f=$ROOT/$(python3 -I -c "import json,sys; print(json.load(open(sys.argv[1]))['firmware']['efs'])" "$PROFILE_DIR/profile.json")/opt/bin/$f"; done
mkspec "$C" "$X" "$SPECS/cic-naa.json"
python3 -I - "$SPECS/cic-naa.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
for f in s['files']:                                   # executables of the platform tree: exec needs page-aligned, 0555 files
    p = f['path']
    exe = (p.startswith(('etc/cicapps/bin/', 'etc/cicapps-extra/', 'usr/bin/', 'sbin/', 'mnt/EFS_RO/bin/', 'mnt/EFS_RO/opt/bin/'))
           or p.endswith(('/naad', '/naaroute', '.so', '/example')) or p == 'bin/sync') and not p.endswith(('.sh', 'app.conf'))
    if exe:
        f['mode'] = '0o555'; f['align'] = 4096
    elif p.startswith(('etc/cicapps/', 'etc/cicapps-extra/')):
        f['mode'] = '0o644'                            # data files as the installer leaves them on the HDD
    if p.endswith(('/hu.key', '/hu.crt')):
        f['mode'] = '0o444'
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
python3 -I "$HERE/mkifs.py" "$SPECS/cic-naa.json" "$IMAGES/cic-naa.ifs.tmp.$$" > /dev/null
mv -f "$IMAGES/cic-naa.ifs.tmp.$$" "$IMAGES/cic-naa.ifs"
echo "image var/images/cic-naa.ifs ($(wc -c < "$IMAGES/cic-naa.ifs") B)"
