#!/bin/sh
# emulator/image/mkimg-unit.sh [PROFILE] -> the profile's image (f13-us: var/images/cic.ifs), the emulator's DEFAULT image (docs/research/emulator/unit-notes/unit.md).
#   = the cic image (mk-cic-spec.py) with the profile's coding, PLUS what makes it a car you can reach:
#     - the car's network + login stack (io-net, npm-tcpip-v4, ifconfig, route, if_up, dhcp.client, nfm-autoip.so, inetd, telnetd,
#       ftpd, login, devc-pty and the car's inetd.conf/ftpd.conf/ftpusers/hosts), the SDK's devn-smc9000.so (QEMU patch 0033 NIC),
#       an EMULATOR-ONLY passwd/shadow (password in emulator/emu.env; never the car's);
#     - the car's HDD stack at the car's paths (/usr/lib/io-blk.so, cam-disk.so, fs-qnx6.so, /lib/libcam.so.2) under the SDK's
#       devb-eide (QEMU patch 0034 ATA channel), mkqnx6fs/fdisk for the factory step;
#     - the car's tools at the car's paths (installer and guard procedures use exactly these);
#     - the SDK's devf-ram, which runs the car's four flash file systems from QEMU's host-backed NV window (patch 0034);
#     - unit-trip (tripwires on the flash and the coding store); cic.sh with CIC_UNIT=1 brings the platform up as the car's starter does it.
#   No Plugins tree and no EFS_RO content beyond the HMI's ro data: the real EFS_RO is the unit's flash.  No sshd: the installer brings it.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"
PROFILE=${1:-$DEFAULT_PROFILE}; PD=$PROFILES/$PROFILE; PJ=$PD/profile.json
B=$IMAGE_WORK/$PROFILE; mkdir -p "$B" "$SPECS"
val() { python3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); exec('print(d' + sys.argv[2] + ')')" "$PJ" "$1"; }
IMG=$(val "['image']")
FR=$(val "['firmware']['root']"); FU=$(val "['firmware']['usr']"); FE=$(val "['firmware']['efs']"); IC=$(val "['firmware']['installer_carfs']")
C=$B/coding; mkcoding "$C" "$PROFILE"
# emulator-only accounts (DES crypt as QNX 6.3 login/ftpd expect); the car's /etc/shadow is never read or copied
PW=$(sed -n 's/^CIC_PASS=//p' "$EMU_ENV_FILE")
printf 'root:x:0:0:Superuser:/:/bin/ksh\nnobody:x:99:99:nobody:/:\n' > "$B/passwd"
printf 'root:%s:0:0:0\n' "$(perl -e 'print crypt($ARGV[0],"em")' "$PW")" > "$B/shadow"
printf 'root:x:0:root\nnobody:x:99:\n' > "$B/group"
R=$ROOT/$IC/root; E=$ROOT/$IC/efs; S=$SDK/target/qnx6/shle
DR=$ROOT/$FR; DU=$ROOT/$FU; DE=$ROOT/$FE; BB=$B; G=$GUEST_UNIT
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
add usr/sbin/unit-trip "$G/build/unit-trip"; add etc/hddmgr.conf "$DR/etc/hddmgr.conf"
# the car's /dev/videoctrl (dev-videoctrl, started by srv-starter on the car): emulator fake with the car's devctls (cic.sh starts it);
# the native AA app's route module drives the video capture through it
add usr/bin/dev-videoctrl "$GUEST_FAKES/videoctrl/build/fake-videoctrl"; add usr/bin/vctl "$GUEST_FAKES/videoctrl/build/vctl"
# the car's /lib USB and audio libraries (in the car's boot IFS, fs0p2): the AA library of an installed native-AA app links them
for f in libusbdi.so.2 libasound.so.2; do [ -f "$AA_CARFS/$f" ] || { echo "missing $AA_CARFS/$f (run: python3 firmware/tools/extract_aa_carfs.py)"; exit 2; }; add lib/$f "$AA_CARFS/$f"; done
mkspec "$C" "$X" "$B/cic.json"
python3 -I - "$B/cic.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
# the unit's EFS_RO is its flash (the car's partition): only the HMI's ro data stays in the IFS underneath (union mount)
s['files'] = [f for f in s['files'] if not f['path'].startswith('mnt/EFS_RO/Hmi/data/ro/Plugins/')]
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
    {'path': 'EFS_RO', 'target': '/mnt/EFS_RO'},        # the car's starter runs /EFS_RO/netinit.sh (archive/analysis/boot/starter.cfg); inferred link
    {'path': 'tmp', 'target': '/dev/shmem'}]           # car IFS: tmp -> /dev/shmem (archive/analysis/boot/ifs-directory-listing.txt)
json.dump(s, open(sys.argv[1], 'w'), indent=1)
PY
mkdir -p "$IMAGES"; OUT=$IMAGES/$IMG
cp "$B/cic.json" "$SPECS/unit-$PROFILE.json"
python3 -I "$HERE/mkifs.py" "$SPECS/unit-$PROFILE.json" "$OUT.tmp.$$" > /dev/null
mv -f "$OUT.tmp.$$" "$OUT"   # atomic: running QEMUs may be reading it
echo "image ${OUT#$ROOT/} ($(wc -c < "$OUT") B), profile $PROFILE"
