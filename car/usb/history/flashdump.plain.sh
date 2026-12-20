#!/bin/ksh
# CIC READ-ONLY flash dump, round 2b. Writes ONLY to /fs/usb0 (the stick).
# Reads raw flash partitions device->file. NEVER writes to /dev/fs0*, never
# remounts, never changes the car.
#
# Lessons from round 2a: (1) the CIC's FAT32 /fs/usb0 cannot `mkdir -p` a
# missing intermediate dir, so we create NO directories at all -- every file
# goes straight to the USB root. (2) status is written ONLY after confirming
# the image exists and is non-empty, with its real byte size, so "done" can
# never be a false positive again.
#
# Partition map: fs0p3=/mnt/EFS_RO (rootfs+IFS2), fs0p0=base NOR (bootloader+
# IFS images), fs0p5=HBpersistence, fs0p1=equalizing, fs0p6=logistics(SVK),
# fs0p2/4/7=unmounted reserved. Dumped most-valuable first.
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=/fs/usb0
F="$USB/FIRED_flashdump.txt"
LOG="$USB/_FLASHLOG.txt"

echo "FIRED flashdump pwd=$(pwd 2>&1)" > "$F" 2>&1
echo "flash dump round 2b start; uname=$(uname -a 2>&1)" > "$LOG" 2>&1

# prove we can write a real (non-empty) file to the USB root before trusting cp
echo "usb-write-test ok" > "$USB/_WRITETEST.txt" 2>&1
if test -s "$USB/_WRITETEST.txt" ; then
  echo "usb root writable: yes" >> "$F" 2>&1
else
  echo "usb root writable: NO -- aborting" >> "$F" 2>&1
  exit 0
fi

for n in 3 0 5 1 6 2 4 7 ; do
  dev="/dev/fs0p$n"
  out="$USB/fs0p$n.img"
  if test -e "$dev" ; then
    echo "--- begin $dev -> fs0p$n.img" >> "$LOG" 2>&1
    cp "$dev" "$out" >> "$LOG" 2>&1
    # fallback: if cp yielded no data, try a read-only dd
    if test ! -s "$out" ; then
      echo "    cp gave no data; trying dd (read-only)" >> "$LOG" 2>&1
      dd if="$dev" of="$out" bs=65536 >> "$LOG" 2>&1
    fi
    # CONDITIONAL status: only report OK if the file really has bytes
    if test -s "$out" ; then
      info=$(ls -l "$out" 2>/dev/null)
      echo "fs0p$n OK  $info" >> "$F" 2>&1
      echo "    OK  $info" >> "$LOG" 2>&1
    else
      echo "fs0p$n FAILED (no data written)" >> "$F" 2>&1
      echo "    FAILED (no data written)" >> "$LOG" 2>&1
    fi
  else
    echo "fs0p$n absent" >> "$F" 2>&1
    echo "--- skip $dev (absent)" >> "$LOG" 2>&1
  fi
done

echo "flashdump finished" >> "$LOG" 2>&1
echo "FLASHDUMP FINISHED" >> "$F" 2>&1
