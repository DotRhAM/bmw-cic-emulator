#!/bin/ksh
# CIC USB execution PROOF + passive recon. READ-ONLY w.r.t. the car:
# it writes ONLY to the USB stick (/fs/usb0). It never touches flash, never
# remounts anything, never installs anything. Purpose: confirm the CIC runs
# our copie_scr.sh, and capture the system layout so we can plan the dump.
# The car's USB update mechanism (not this script) stores the decoded script as
# /mnt/HBpersistence/copie_scr.sh on its flash (fs0p5) and runs it from there:
# car/usb/README.md, "Warning".
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=/fs/usb0
OUT="$USB/PROOF.TXT"

{
  echo "=== CIC exec proof ==="
  echo "date: $(date 2>&1)"
  echo "uname: $(uname -a 2>&1)"
  echo "id: $(id 2>&1)"
  echo "pwd: $(pwd 2>&1)"
  echo
  echo "=== mounts ==="
  mount 2>&1
  echo
  echo "=== / ==="
  ls -l / 2>&1
  echo
  echo "=== /dev (flash nodes) ==="
  ls -l /dev/fs0* 2>&1
  echo
  echo "=== partition mount points of interest ==="
  for d in /mnt/EFS_RO /mnt/HBpersistence /mnt/hbuser /mnt/hbdebug /mnt/persistency /mnt/logistics /mnt/equalizing; do
    echo "-- $d --"; ls -l "$d" 2>&1 | head -40
  done
  echo
  echo "=== HmiMain boot cfg ==="
  cat /etc/starter.cfg 2>&1
  echo
  echo "=== update mechanism hints ==="
  cat /etc/mcd.conf 2>&1
  echo
  echo "=== df ==="
  df -h 2>&1
  echo "=== END ==="
} > "$OUT" 2>&1
