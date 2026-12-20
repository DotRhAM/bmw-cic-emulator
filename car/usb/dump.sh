#!/bin/ksh
# CIC one-shot dump for the emulator, USB FALLBACK (car/usb/README.md; the main path is `cic firmware import` over ssh).
# `cic usb prepare` encodes this file into the stick's copie_scr.sh.
#
# WHAT THIS SCRIPT DOES: it only reads the car and writes files to the USB stick (/fs/usb0).  It never writes flash itself, never
# remounts anything, never starts or stops a service.  Every cp/dd reads a device or a directory and writes a file under the stick.
# WHAT THE CAR DOES AROUND IT (not this script): the head unit's USB update mechanism decodes copie_scr.sh, STORES the decoded script
# as /mnt/HBpersistence/copie_scr.sh (flash partition fs0p5) and runs it from there.  That is a small flash write made by the car's
# own mechanism on every stick run, and the file stays (proven from the 2026-12-15 runs, docs/firmware.md).  Hence: stable power.
#
# Order: what the emulator needs first (raw flash partitions, then EFS_RO, then the HDD seed directories), listings and recon text
# last, so that a stick that fills up or a run that is stopped early still holds the important part.  A mkdir lock: it runs once.
# Safeguards (from the round-2b script, history/flashdump.plain.sh): a write test of the stick before anything else; a flash image
# is reported only when the file exists and is non-empty, with its size; an empty cp result is retried with a read-only dd.
# Fixed locations only: nothing is taken from the environment of the car's update mechanism.
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=/fs/usb0
D="$USB/CICDUMP"

# proof that the stick ran this script even if the dump below fails
echo "FIRED copie_scr (cic usb dump.sh)" > "$USB/FIRED_copie_scr.txt" 2>&1
echo "usb-write-test ok" > "$USB/_WRITETEST.txt" 2>&1
if ! test -s "$USB/_WRITETEST.txt" ; then
  echo "stick not writable: aborting" >> "$USB/FIRED_copie_scr.txt" 2>&1
  exit 0
fi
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
  dev="/dev/fs0p$n"
  out="$D/flash/fs0p$n.img"
  if test -e "$dev" ; then
    step "dump $dev -> flash/fs0p$n.img"
    cp "$dev" "$out" >> "$LOG" 2>&1
    if test ! -s "$out" ; then
      step "    cp gave no data; retrying with a block-wise read of the device"
      dd if="$dev" of="$out" bs=65536 >> "$LOG" 2>&1
    fi
    if test -s "$out" ; then
      info=$(ls -l "$out" 2>/dev/null)
      step "    OK  $info"
      echo "flash fs0p$n.img OK  $info" >> "$D/_DONE.txt" 2>&1
    else
      step "    FAILED (no data written)"
      echo "flash fs0p$n.img FAILED (no data)" >> "$D/_DONE.txt" 2>&1
    fi
  else
    step "skip $dev (absent)"
  fi
done

# ---------- B. EFS_RO (the HMI's read-only userland: tools, resources) ----------
step "copy /mnt/EFS_RO -> EFS_RO"
mkdir "$D/EFS_RO" 2>/dev/null
cp -R /mnt/EFS_RO/* "$D/EFS_RO"/ >> "$LOG" 2>&1
echo "EFS_RO" >> "$D/_DONE.txt" 2>&1

# ---------- C. the HDD directories the emulator seeds its disk with ----------
# SKIP: paths below /mnt that are never copied.  They match the profile's skip list (firmware/profiles/f13-us/needs.txt):
#   ours, never twice: the platform (cicapps: one-use entropy pools, logs; cicapps-stage, cicapps-backup) and sshd (host keys)
#   the owner's personal data, not needed to boot: contacts and media databases (SQL), media enrolment lists, navigation
#   persistence (last position, destinations), the CD-lookup and browser caches
#   bulk content the emulator does not read (IBA, speech), crash dumps (core), test files (tmp, t_*)
SKIP="hbuser/openssh hbuser/tmp hbuser/t_gfx hbuser/t_gfx_anim hbuser/t_knob hbuser/t_knob2 hbuser/t_unreg
      hbuser/cicapps hbuser/cicapps-stage hbuser/cicapps-backup
      hbuser/SQL hbuser/textenrolements hbuser/navigation hbuser/Gracenote hbuser/online/SGBrowser
      hbdata/IBA hbdata/speech hbdebug/core"
grab() {  # grab <source dir> <path under the dump>: every entry except the SKIP paths; descends where a SKIP path lies deeper
  mkdir "$D/$2" 2>/dev/null
  for e in $1/* ; do
    test -e "$e" || continue
    r="$2/${e##*/}"
    skip=0 ; deeper=0
    for s in $SKIP ; do
      test "$r" = "$s" && skip=1
      case "$s" in "$r"/*) deeper=1 ;; esac
    done
    test "$skip" = 1 && { step "skip $e" ; continue ; }
    if test "$deeper" = 1 && test -d "$e" ; then grab "$e" "$r" ; continue ; fi
    step "copy $e -> $r"
    cp -R "$e" "$D/$2"/ >> "$LOG" 2>&1
  done
}
for d in hbuser hbdata hbdebug ; do grab /mnt/$d $d ; echo "$d" >> "$D/_DONE.txt" 2>&1 ; done
# the HMI's own rw store (registry, statistics, app cache; optional for the import): a read through the HMI's /usr path
mkdir "$D/hmi-rw" 2>/dev/null
cp -R /usr/Hmi/data/rw/* "$D/hmi-rw"/ >> "$LOG" 2>&1
echo "hmi-rw" >> "$D/_DONE.txt" 2>&1

# ---------- D. listings and recon (small text; nothing with credentials, addresses or keys) ----------
{ echo "## uname"; uname -a; echo "## id"; id; } > "$D/info/system.txt" 2>&1
mount                > "$D/info/mount.txt"    2>&1
df -h                > "$D/info/df.txt"       2>&1
ls -l /              > "$D/info/root.txt"     2>&1
ls -l /dev           > "$D/info/dev.txt"      2>&1
ls -l /dev/fs0*      > "$D/info/dev_fs0.txt"  2>&1
ls -l /mnt           > "$D/info/mnt.txt"      2>&1
pidin                > "$D/info/pidin.txt"    2>&1
cat /etc/starter.cfg > "$D/info/starter.cfg"  2>&1
cat /etc/inetd.conf  > "$D/info/inetd.conf"   2>&1
# file listings (names and sizes only) of the trees an import on another firmware may miss
ls -lR /proc/boot /etc /bin /sbin /usr/bin /usr/sbin /usr/lib /mnt/EFS_RO > "$D/info/ls-lR.txt" 2>&1

step "ALL DONE"
echo "CICDUMP complete" >> "$D/_DONE.txt" 2>&1
