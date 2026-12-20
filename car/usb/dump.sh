#!/bin/ksh
# CIC READ-ONLY one-shot dump for the emulator (car/usb/README.md).  `cic usb prepare` encodes this file into the stick's copie_scr.sh.
#
# SAFETY: writes ONLY to the USB stick (/fs/usb0).  Never writes flash, never remounts anything, never starts or stops a service, never
# changes the car.  Every command here reads (cp FROM a device or a directory) or writes a file on the stick.
# Order: what the emulator needs first (raw flash partitions, then EFS_RO, then the HDD seed directories), small recon text last, so that
# a stick that fills up or a run that is stopped early still holds the important part.  A mkdir lock makes the dump run once.
#
# Test overrides (the emulator exposes other device names; see docs/firmware.md): USB=<dir>  P0..P7=<device of partition N>
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=${USB:-/fs/usb0}
D="$USB/CICDUMP"

# proof that the stick ran this script even if the dump below fails
echo "FIRED copie_scr (cic usb dump.sh)" > "$USB/FIRED_copie_scr.txt" 2>&1
if ! mkdir "$D" 2>/dev/null ; then
  echo "CICDUMP already exists on this stick; exiting" >> "$USB/FIRED_copie_scr.txt" 2>&1
  exit 0
fi
mkdir "$D/flash" "$D/info" 2>/dev/null
LOG="$D/_LOG.txt"
echo "CICDUMP start" > "$LOG" 2>&1
step() { echo "$*" >> "$LOG" 2>&1; }

# ---------- A. raw flash partition images: device -> file ONLY.  fs0p1 2 3 5 6 are what the emulator needs; 0 4 7 are for the record ----------
for n in 3 2 5 1 6 0 4 7 ; do
  eval dev=\${P$n:-/dev/fs0p$n}
  if test -e "$dev" ; then
    step "dump $dev -> flash/fs0p$n.img"
    cp "$dev" "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    ls -l "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    echo "flash fs0p$n.img" >> "$D/_DONE.txt" 2>&1
  else
    step "skip $dev (absent)"
  fi
done

# ---------- B. EFS_RO (the HMI's read-only userland: tools, resources) ----------
step "copy /mnt/EFS_RO -> EFS_RO"
mkdir "$D/EFS_RO" 2>/dev/null
cp -R /mnt/EFS_RO/* "$D/EFS_RO"/ >> "$LOG" 2>&1
echo "EFS_RO" >> "$D/_DONE.txt" 2>&1

# ---------- C. the HDD directories the emulator seeds its disk with (what the profile skips is not copied) ----------
grab() {  # grab <source dir> <name under the dump>: every entry of the source except the names in $SKIP
  mkdir "$D/$2" 2>/dev/null
  for e in $1/* ; do
    b=${e##*/}
    skip=0
    for s in $SKIP ; do test "$b" = "$s" && skip=1 ; done
    test "$skip" = 1 && continue
    step "copy $e -> $2/$b"
    cp -R "$e" "$D/$2"/ >> "$LOG" 2>&1
  done
  echo "$2" >> "$D/_DONE.txt" 2>&1
}
SKIP="openssh tmp t_gfx t_gfx_anim t_knob t_knob2 t_unreg"; grab /mnt/hbuser hbuser
SKIP="IBA speech";                                         grab /mnt/hbdata hbdata
SKIP="core";                                               grab /mnt/hbdebug hbdebug

# ---------- D. recon (small text; nothing with credentials, addresses or keys) ----------
{ echo "## uname"; uname -a; echo "## id"; id; } > "$D/info/system.txt" 2>&1
mount                > "$D/info/mount.txt"    2>&1
df -h                > "$D/info/df.txt"       2>&1
ls -l /dev/fs0*      > "$D/info/dev_fs0.txt"  2>&1
ls -l /mnt           > "$D/info/mnt.txt"      2>&1
pidin                > "$D/info/pidin.txt"    2>&1
cat /etc/starter.cfg > "$D/info/starter.cfg"  2>&1

step "ALL DONE"
echo "CICDUMP complete" >> "$D/_DONE.txt" 2>&1
