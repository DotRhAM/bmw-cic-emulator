#!/bin/sh
# emu/aa/mkimg-cic-aa.sh -> var/images/cic-aa.ifs : the cic-play image (ifs/mk-cic-spec.py: m4v stack + Doom + key serial path) with
#   - SYNTHETIC coding us-best.args + REMOTE_HMI=- (plugins allowed; same coding as every AA run, emu/aa-notes/aa-probe.md)
#   - Plugins/AAP (unmodified upstream manifest + xml, our build of AAPlugin.so), libcicaa-pipe.so as etc/aa/libcicaa.so, hu.crt/hu.key
#     (copied BY PATH by run.sh staging; never printed), car io-usb + libs, cicaalive-tap (installed as /mnt/hbdebug/aap/cicaalive by
#     etc/cic-aa.sh), etc/cic-aa.sh.  Boot with `emu/run/cic-play.py --aa` (cic-hostpipe, patch 0024, is in var/qemu/build).
# Prerequisites: emu/aa/build.sh outputs, emu/aa/stage/{hu.crt,hu.key,car/*} (created by emu/aa/run.sh's staging step: NOBOOT=1 ./run.sh x aa).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../emulator/paths.sh"; S=$HERE/stage
for f in hu.crt hu.key car/io-usb car/libusbdi.so.2 car/libasound.so.2 car/devu-ohci.so; do [ -f "$S/$f" ] || { echo "missing stage/$f (run: NOBOOT=1 ./run.sh stage aa)"; exit 2; }; done
C=$HERE/build/coding-cicaa; rm -rf "$C"
python3 "$EMU/m4v/mkcoding_v.py" "$C" $(sed 's/#.*//' "$EMU/m4v/coding/us-best.args") --set REMOTE_HMI=- > /dev/null
rm -f "$C/APIX_CID"; echo 'SYNTHETIC coding for emulator experiments, NOT read from the car. us-best.args + REMOTE_HMI=-' > "$C/SYNTHETIC.txt"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/AAP; U=../../third_party/bmw-cic-androidauto/src/plugin
X="etc/cic-aa.sh=../m4/etc/cic-aa.sh,etc/aa-most.txt=../aa/aa-most.txt,etc/aa/libcicaa.so=../aa/build/libcicaa-pipe.so,etc/aa/hu.crt=../aa/stage/hu.crt,etc/aa/hu.key=../aa/stage/hu.key"
X="$X,sbin/io-usb=../aa/stage/car/io-usb,lib/libusbdi.so.2=../aa/stage/car/libusbdi.so.2,lib/libasound.so.2=../aa/stage/car/libasound.so.2"
X="$X,lib/dll/devu-ohci.so=../aa/stage/car/devu-ohci.so,usr/bin/cicaalive-tap=../aa/build/cicaalive-tap,usr/bin/aadl=../aa/build/aadl"
X="$X,$P/AAPlugin.manifest=$U/AAPlugin.manifest,$P/AAPlugin.xml=$U/AAPlugin.xml,$P/AAPlugin.so=../aa/build/AAPlugin.so"
cd "$EMU/ifs"
M4V_CODING="$C" M4V_EXTRA="$X" python3 -I mk-m4v-spec.py > m4v-cicaa.json
python3 -I mk-cic-spec.py m4v-cicaa.json > cic-aa.json
python3 -I - cic-aa.json <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
s['files'] = [f for f in s['files'] if f['path'] != 'etc/coding/APIX_CID']
for f in s['files']:   # M4V_EXTRA entries are 0444/unaligned: executables and shared objects need 0555 + 4 KiB alignment (aa-probe.md)
    if f['path'] in ('sbin/io-usb', 'usr/bin/aadl', 'usr/bin/cicaalive-tap') or '.so' in f['path'].rsplit('/', 1)[-1]:
        f['mode'] = '0o555'; f['align'] = 4096
    if f['path'] == 'etc/cic-aa.sh': f['mode'] = '0o555'
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
mkdir -p "$IMAGES"; python3 -I mkifs.py cic-aa.json "$IMAGES/cic-aa.ifs" > /dev/null
echo "image var/images/cic-aa.ifs ($(wc -c < "$IMAGES/cic-aa.ifs") B)"
