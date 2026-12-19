# unit-boot.sh -- EMULATOR ONLY.  Brings up an emulated car unit as the car's starter does (emu/unit-notes/unit.md), then the
# unchanged /etc/cic.sh (HMI stack).  Order and arguments follow analysis/boot/starter.cfg and the car's runtime dumps:
#   1. flash: the car's four flash file systems (/mnt/equalizing, /mnt/EFS_RO, /mnt/HBpersistence, /mnt/logistics, byte copies of
#      the car's fs0p1/p3/p5/p6) in QEMU's two host-backed NV windows (patch 0034: EFS_RO at 0x06000000, the other three at
#      0x05000000; 256 KiB units) under the SDK's devf-ram as arrays 9 and 10 (/dev/fs9*, /dev/fsa*: never /dev/fs0*); devf mounts them by their stored names.  EFS_RO is then made read-only
#      (car state: writes need mount -uw / mount -ur).  The IFS's /mnt/EFS_RO (HMI ro data) stays visible underneath (union).
#   2. HDD (car: devb-eide-hbfpga + srv-hddmgr, /etc/hddmgr.conf): the SDK's devb-eide on the patch-0034 ATA channel with the
#      car's io-blk/cam-disk/fs-qnx6 modules and the car's blk options; six qnx6 partitions hd0t77[.1-.5] mounted at the car's
#      paths, ro/rw as hddmgr.conf says.  UNIT_FACTORY=1 (first boot of a fresh unit only): mkqnx6fs every partition and
#      unpack the profile's seed tar from the slave disk /dev/hd1 first.
#   3. io-net + tcpip + NIC early (car: io-net, then mount devn-*.so), lo0.
#   4. /etc/cic.sh (HMI).
#   5. late, as on the car (NETINIT ~24 s after HMIReady; here NETDELAY s after the HMI launch): the car's own
#      /EFS_RO/netinit.sh -i en0 -d -a 169.254.199.99 (if_up, dhcp.client alias, nfm-autoip), devc-pty, inetd (car inetd.conf).
# Console markers: UNIT-*.  Env: NETDELAY (s, default 45), UNIT_FACTORY=1.
export PATH=/proc/boot:/bin:/usr/bin:/sbin:/usr/sbin:/usr/Hmi/bin:/mnt/EFS_RO/bin:/mnt/EFS_RO/opt/bin
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib:/usr/Hmi/otf
# EMULATOR ONLY: same guard as cic.sh.  On the car /dev/fs0p0 is the boot loader (CLAUDE.md H1): this script never names /dev/fs0*,
# and it refuses to run where /dev/fs9 already exists (second run) or /dev/fs0p0 exists before cic.sh created it.
[ -e /dev/fs0p0 ] && { echo "UNIT-ABORT: /dev/fs0p0 exists; not a fresh emulator boot. Nothing done."; exit 1; }
[ -e /dev/fs9 ] && { echo "UNIT-ABORT: /dev/fs9 exists; second run. Nothing done."; exit 1; }
echo UNIT-START
[ -e /dev/pipe ] || { /sbin/pipe & /usr/bin/waitfor /dev/pipe 5; }    # car: starter process (pipe manager), needed by ksh $(...) and |
# ---- 1. flash ----
/sbin/devf-ram -i9 -s0x06000000,32m,,,256k &        # EFS_RO window (devf-ram: one power-of-two chip per array)
/sbin/devf-ram -i10 -s0x05000000,16m,,,256k &       # equalizing + HBpersistence + logistics window
/usr/bin/waitfor /dev/fs9p0 20 && echo UNIT-FLASH-UP || echo UNIT-FLASH-NODEV
i=0; while [ $i -lt 40 ]; do /bin/mount | /mnt/EFS_RO/opt/bin/grep -q " on /mnt/logistics " && /bin/mount | /mnt/EFS_RO/opt/bin/grep -q " on /mnt/EFS_RO " && break; /mnt/EFS_RO/bin/sleep 1; i=$((i+1)); done
for m in /mnt/equalizing /mnt/EFS_RO /mnt/HBpersistence /mnt/logistics; do      # (the IFS has /mnt/EFS_RO too: ask mount, not the path)
    /bin/mount | /mnt/EFS_RO/opt/bin/grep -q " on $m " && echo "UNIT-FLASH-MOUNTED $m" || echo "UNIT-FLASH-ABSENT $m"
done
/bin/mount -ur /mnt/EFS_RO && echo UNIT-FLASH-EFSRO-RO || echo UNIT-FLASH-EFSRO-RO-FAILED
# ---- 2. HDD ----
/sbin/devb-eide eide ioport=0x04900000:0x04900206,irq=2 blk cache=8m,vnode=128,delwri=1,marking=none,noatime cam quiet &
/usr/bin/waitfor /dev/hd0 90 && echo UNIT-HDD-UP || echo UNIT-HDD-NODEV
if [ -n "$UNIT_FACTORY" ]; then
    for p in hd0t77 hd0t77.1 hd0t77.2 hd0t77.3 hd0t77.4 hd0t77.5; do
        /usr/bin/waitfor /dev/$p 30
        /mnt/EFS_RO/opt/bin/mkqnx6fs -q /dev/$p && echo "UNIT-FACTORY-MKFS $p" || echo "UNIT-FACTORY-MKFS-FAILED $p"
    done
fi
HDDOK=1
while read -r opt dev mp; do      # hddmgr.conf mount lines:  -r|-w -Z -t qnx6 -C {..} /dev/hd0t77.N /mnt/X   (-Z/-C are hddmgr's)
    /usr/bin/waitfor $dev 10
    /bin/mount $opt -t qnx6 $dev $mp && echo "UNIT-HDD-MOUNTED $mp" || { echo "UNIT-HDD-MOUNT-FAILED $mp"; HDDOK=0; }
done <<EOF
-r /dev/hd0t77 /mnt/hbnavi
-r /dev/hd0t77.1 /mnt/hbcddb
-r /dev/hd0t77.2 /mnt/hbdata
-w /dev/hd0t77.3 /mnt/hbuser
-w /dev/hd0t77.4 /mnt/hbmedia
-w /dev/hd0t77.5 /mnt/hbdebug
EOF
if [ -n "$UNIT_FACTORY" ] && [ -e /dev/hd1 ]; then     # profile seed: one tar on the slave disk (built by the host, first boot only)
    for d in hbdata; do /bin/mount -uw /mnt/$d; done
    cd /mnt && /mnt/EFS_RO/opt/bin/tar -xf /dev/hd1 && echo UNIT-FACTORY-SEEDED || echo UNIT-FACTORY-SEED-FAILED
    cd /
    for d in hbdata; do /bin/mount -ur /mnt/$d; done
fi
if [ -n "$UNIT_FACTORY" ]; then
    /bin/sync
    [ $HDDOK = 1 ] && echo UNIT-FACTORY-DONE || echo "UNIT-FACTORY-FAILED (HDD partitions not mountable after mkqnx6fs)"
fi
# ---- 3. network (early part) ----
/sbin/io-net -v -ptcpip-v4 forward &
/usr/bin/waitfor /dev/io-net/ip0 10
/bin/mount -T io-net -o ioport=0x04800000,irq=1 /lib/dll/devn-smc9000.so && echo UNIT-NET-NIC || echo UNIT-NET-NIC-FAILED
/sbin/ifconfig lo0 127.0.0.1
/usr/sbin/unit-trip &                             # tripwires (emulator only, unit-trip.c): EFS_RO rw windows (5 ms poll), coding-store writes
# ---- 4. HMI ----
ksh /etc/cic.sh
# ---- 5. late network, as the car's NETINIT ----
( /mnt/EFS_RO/bin/sleep ${NETDELAY:-45}
  ksh /EFS_RO/netinit.sh -i en0 -d -a 169.254.199.99
  i=0; while [ $i -lt 30 ]; do /sbin/ifconfig en0 | /mnt/EFS_RO/opt/bin/grep -q 169.254.199.99 && break; /mnt/EFS_RO/bin/sleep 1; i=$((i+1)); done
  # EMULATOR: QEMU's user network answers DHCP (the car's link has none), dhcp.client takes 169.254.199.100 and nfm-autoip does not
  # add the car's 169.254.199.99 then (seen 2026-12-19); the car ends with 0.0.0.0 + alias .99.  Add the alias the car ends up with.
  /sbin/ifconfig en0 | /mnt/EFS_RO/opt/bin/grep -q 169.254.199.99 || { /sbin/ifconfig en0 169.254.199.99 netmask 255.255.0.0 alias; echo UNIT-NET-EN0-ALIAS-ADDED; }
  /sbin/ifconfig en0 | /mnt/EFS_RO/opt/bin/grep -q 169.254.199.99 && echo UNIT-NET-EN0-UP || echo UNIT-NET-EN0-NOADDR
  /sbin/devc-pty &
  /usr/bin/waitfor /dev/ptyp0 10
  /usr/bin/inetd &
  /mnt/EFS_RO/bin/sleep 3
  echo UNIT-INETD-UP ) &
