#!/bin/sh
# emu/unit/mkimg.sh [PROFILE] -> the profile's image (f13-us: emu/ifs/out/cic.ifs), the emulator's DEFAULT image (emu/unit-notes/unit.md).
#   = the cic-play image (ifs/mk-m4v-spec.py + ifs/mk-cic-spec.py) with the profile's coding, PLUS what makes it a car you can reach:
#     - the car's network + login stack (io-net, npm-tcpip-v4, ifconfig, route, if_up, dhcp.client, nfm-autoip.so, inetd, telnetd,
#       ftpd, login, devc-pty and the car's inetd.conf/ftpd.conf/ftpusers/hosts), the SDK's devn-smc9000.so (QEMU patch 0033 NIC),
#       an EMULATOR-ONLY passwd/shadow (password in emu/unit/emu.env; never the car's);
#     - the car's HDD stack at the car's paths (/usr/lib/io-blk.so, cam-disk.so, fs-qnx6.so, /lib/libcam.so.2) under the SDK's
#       devb-eide (QEMU patch 0034 ATA channel), mkqnx6fs/fdisk for the factory step;
#     - the car's tools at the car's paths (installer and guard procedures use exactly these);
#     - the SDK's devf-ram, which runs the car's four flash file systems from QEMU's host-backed NV window (patch 0034);
#     - /etc/unit-boot.sh (platform bring-up as the car's starter does it, then the unchanged /etc/cic.sh).
#   No Plugins tree and no EFS_RO content beyond the HMI's ro data: the real EFS_RO is the unit's flash.  No sshd: the installer brings it.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); EMU=$(cd "$HERE/.." && pwd); ROOT=$(cd "$EMU/.." && pwd)
PROFILE=${1:-f13-us}; PJ=$HERE/profiles/$PROFILE/profile.json
B=$HERE/build/$PROFILE; mkdir -p "$B"
val() { python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); exec('print(d' + sys.argv[2] + ')')" "$PJ" "$1"; }
IMG=$(val "['image']"); CARGS=$(val "['coding']['args']"); CSET=$(val "['coding']['set']" | tr -d "[]',")
FR=$(val "['firmware']['root']"); FU=$(val "['firmware']['usr']"); FE=$(val "['firmware']['efs']"); IC=$(val "['firmware']['installer_carfs']")
C=$B/coding; rm -rf "$C"
set -- ; for x in $CSET; do set -- "$@" --set "$x"; done
python3 "$EMU/m4v/mkcoding_v.py" "$C" $(sed 's/#.*//' "$ROOT/$CARGS") "$@" > /dev/null
rm -f "$C/APIX_CID"; echo "SYNTHETIC coding for emulator experiments, NOT read from the car: $CARGS + $CSET" > "$C/SYNTHETIC.txt"
# emulator-only accounts (DES crypt as QNX 6.3 login/ftpd expect); the car's /etc/shadow is never read or copied
PW=$(sed -n 's/^CIC_PASS=//p' "$HERE/emu.env")
printf 'root:x:0:0:Superuser:/:/bin/ksh\nnobody:x:99:99:nobody:/:\n' > "$B/passwd"
printf 'root:%s:0:0:0\n' "$(perl -e 'print crypt($ARGV[0],"em")' "$PW")" > "$B/shadow"
printf 'root:x:0:root\nnobody:x:99:\n' > "$B/group"
rel() { python3 -I -c "import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$1" "$EMU/ifs"; }
R=$(rel "$ROOT/$IC/root"); E=$(rel "$ROOT/$IC/efs"); S=$(rel "$ROOT/third_party/downloads/qnx632-sdk/target/qnx6/shle")
DR=$(rel "$ROOT/$FR"); DU=$(rel "$ROOT/$FU"); DE=$(rel "$ROOT/$FE"); BB=$(rel "$B"); G=$(rel "$HERE/guest")
X=""
add() { X="$X${X:+,}$1=$2"; }
for f in sbin/io-net lib/dll/npm-tcpip-v4.so sbin/ifconfig usr/bin/inetd usr/sbin/telnetd usr/sbin/ftpd bin/login sbin/devc-pty \
         lib/libsocket.so.2 lib/dll/devn-smc9000.so etc/inetd.conf etc/ftpd.conf etc/ftpusers etc/hosts bin/mount bin/umount bin/sync \
         usr/bin/rm usr/bin/touch bin/cp bin/mv bin/mkdir bin/cat sbin/pipe bin/slay sbin/route; do add "$f" "$R/$f"; done
add usr/bin/flashctl-car "$R/usr/bin/flashctl"
add usr/sbin/if_up "$DU/sbin/if_up"; add usr/bin/dhcp.client "$DU/bin/dhcp.client"; add lib/dll/nfm-autoip.so "$DR/lib/dll/nfm-autoip.so"
for f in io-blk.so cam-disk.so fs-qnx6.so; do add "usr/lib/$f" "$DU/lib/$f"; done
add lib/libcam.so.2 "$DR/lib/libcam.so.2"; add sbin/devb-eide "$S/sbin/devb-eide"; add sbin/chkqnx6fs "$DR/sbin/chkqnx6fs"
for f in ls sleep ln; do add "mnt/EFS_RO/bin/$f" "$E/bin/$f"; done
for f in chmod cmp df grep netstat find tar touch uname du nicinfo mkqnx6fs fdisk; do add "mnt/EFS_RO/opt/bin/$f" "$DE/opt/bin/$f"; done
add etc/passwd "$BB/passwd"; add etc/shadow "$BB/shadow"; add etc/group "$BB/group"
[ "$HERE/guest/unit-trip" -nt "$HERE/guest/unit-trip.c" ] || sh "$HERE/guest/build.sh"
add etc/unit-boot.sh "$G/unit-boot.sh"; add usr/sbin/unit-trip "$G/unit-trip"; add etc/hddmgr.conf "$DR/etc/hddmgr.conf"
cd "$EMU/ifs"
M4V_CODING="$C" M4V_EXTRA="$X" python3 -I mk-m4v-spec.py > "$B/m4v.json"
python3 -I mk-cic-spec.py "$B/m4v.json" > "$B/cic.json"
python3 -I - "$B/cic.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
# the unit's EFS_RO is its flash (the car's partition): only the HMI's ro data stays in the IFS underneath (union mount)
s['files'] = [f for f in s['files'] if f['path'] != 'etc/coding/APIX_CID' and not f['path'].startswith('mnt/EFS_RO/Hmi/data/ro/Plugins/')]
seen = {}
for i, f in enumerate(s['files']): seen[f['path']] = i          # car tools override SDK ones at the same path (last one wins)
s['files'] = [f for i, f in enumerate(s['files']) if seen[f['path']] == i]
ex = ('sbin/', 'bin/', 'usr/bin/', 'usr/sbin/', 'mnt/EFS_RO/bin/', 'mnt/EFS_RO/opt/bin/')
for f in s['files']:
    p = f['path']
    if p.startswith(ex) or p.endswith('.so') or '.so.' in p or p.endswith('.sh'): f['mode'] = '0o555'
    if f.get('mode') == '0o555' and not p.endswith('.sh'): f['align'] = 4096    # car IFS carves must be page aligned (exec EINVAL otherwise)
s['links'] = [l for l in s['links'] if l['path'] not in ('bin/sh', 'EFS_RO', 'tmp')] + [
    {'path': 'bin/sh', 'target': '/bin/ksh'},
    {'path': 'EFS_RO', 'target': '/mnt/EFS_RO'},        # the car's starter runs /EFS_RO/netinit.sh (analysis/boot/starter.cfg); inferred link
    {'path': 'tmp', 'target': '/dev/shmem'}]           # car IFS: tmp -> /dev/shmem (analysis/boot/ifs-directory-listing.txt)
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
OUT=$ROOT/$IMG
cp "$B/cic.json" "unit-$PROFILE.json"            # mkifs resolves sources relative to the spec's directory
python3 -I mkifs.py "unit-$PROFILE.json" "$OUT.tmp.$$" > /dev/null && mv -f "$OUT.tmp.$$" "$OUT"   # atomic: running QEMUs/cic-plays may be reading it
echo "image $IMG ($(wc -c < "$OUT") B), profile $PROFILE"
