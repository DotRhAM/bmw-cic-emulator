# usage: ksh /etc/cic-naa.sh   -- /etc/cic.sh + NATIVE Android Auto staging (emu/naa-notes/native-aa-design.md): libcicaa (pipe
#   transport) + HU cert/key in /mnt/hbuser/naa, settings in /mnt/hbuser/naa/naa.conf (the image's commented default
#   /etc/naa/naa.conf, plus the lines cic-play --naa-conf/--naa-mode typed into /dev/shmem/naa.conf.host, which win).  The NAA
#   shim plugin is in the image (Plugins/NAA); naad/naasup in /usr/bin.  No AAPlugin, no io-usb, no DSP.  Original header of cic.sh:
# usage: ksh /etc/cic.sh   -- full CIC stack (= m4v.sh) + fake-ch4 with the host key serial channel (/dev/ser2) feeding BOTH ch4 and fake-mtp's inject file.
# EMULATOR ONLY (see the /dev/fs0p0 guard below).  Doom is started later by /etc/cic-doom.sh while the HMI runs.
export PATH=/proc/boot:/bin:/usr/bin:/usr/Hmi/bin
export LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib:/usr/Hmi/otf
export MALLOC_MMAP_NOZERO=1 SYSNAME=nto TERM=vt100
# EMULATOR ONLY.  This script erases /dev/fs0p0 (the RAM flash devf-ram creates below).  On the car /dev/fs0p0 is the boot
# loader (CLAUDE.md H1): if the device already exists we are not on a fresh emulator boot, so stop before doing anything.
[ -e /dev/fs0p0 ] && { echo "CIC-ABORT: /dev/fs0p0 exists before devf-ram was started; not the emulator (or second run). Nothing done."; exit 1; }
echo CIC-START
/proc/boot/slogger -s128 &
/usr/bin/qidle &          # B33: idle hook executing sleep, so an idle guest does not hold a host core at 100 % (emu/m3/qidle.c)
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
/usr/bin/waitfor /dev/io-display 10
/proc/boot/layermanager -c /etc/layermanager.cfg $LMARGS &
/usr/bin/waitfor /dev/layermanager 40
echo M4-LM-RC=$?
[ -n "$OTF" ] && { /usr/bin/fake-otf & /usr/bin/waitfor /dev/BMWOTFagent 10; }
/usr/bin/fake-mtp $MTPARGS -l /dev/shmem/mtp.log &
/usr/bin/waitfor /dev/name/local/mtp00-out 10
/usr/bin/waitfor /dev/name/local/mtp00-in 10
echo M4-MTP-UP
/sbin/devf-ram -s0,12m &
/usr/bin/waitfor /dev/fs0p0 10
/usr/bin/flashctl -p /dev/fs0p0 -e -f -n /hbp -m
echo M4-RAMFS-RC=$?
/bin/mkdir /hbp/rw /hbp/rw/RHMI-Cache /hbp/coding
/bin/cp /etc/coding/* /hbp/coding/
/bin/cp -R /etc/hmirw/. /hbp/rw/ && echo M4-RW-SEEDED
[ -n "$EEP" ] && { /usr/bin/fake-eeprom -l /dev/shmem/eeprom.log & /usr/bin/waitfor /dev/eeprom 10; CPARG=-cp=/dev/eeprom/Coding/Cod_Master; }
# --- native AA staging (EMULATOR ONLY; RAM only) ---
# /dev/shmem has no mkdir (ENOSYS, proven): files with '/' in their names create implicit dirs
[ -d /mnt/hbuser ] || /bin/ln -sP /dev/shmem/hbuser /mnt/hbuser   # RAM stand-in when the unit has no HDD
/bin/mkdir /mnt/hbuser/naa 2>/dev/null                              # real HDD; on /dev/shmem the dir is implicit
/bin/cp /etc/aa/libcicaa.so /etc/aa/hu.crt /etc/aa/hu.key /mnt/hbuser/naa/
/bin/touch /mnt/hbuser/naa/transport.pipe
# naa.conf: host lines given -> default + those lines (the last value of a key wins); none -> keep the unit's own file (a
# persistent HDD), or the default when there is none.  naad turns it into libcicaa's flag files at every session start.
if [ -e /dev/shmem/naa.conf.host ]; then /bin/cat /etc/naa/naa.conf /dev/shmem/naa.conf.host > /mnt/hbuser/naa/naa.conf
elif [ ! -e /mnt/hbuser/naa/naa.conf ]; then /bin/cp /etc/naa/naa.conf /mnt/hbuser/naa/naa.conf; fi
# the car's /dev/videoctrl (dev-videoctrl, started by srv-starter on the car): emulator fake with the car's devctls; the route
# module naaroute drives the video capture through it (emu/naa-notes/route-module.md)
/usr/bin/dev-videoctrl &
/usr/bin/waitfor /dev/videoctrl 10
echo NAA-STAGED
/usr/Hmi/bin/HmiMain -c=MTP,mtp00-out,mtp00-in -ro=/usr/Hmi/data/ro -rw=/hbp/rw ${CPARG:--cp=/hbp/coding} -mp=11 -p1=11 -z=2 -p5=9 $HMIARGS &
echo HMIPID=$!
/usr/bin/fake-ch4 -S /dev/ser2 -M ${INJ:-/dev/shmem/inj} $CH4OPTS &
/usr/bin/waitfor /dev/ipc/ioc/ch4 10
echo CIC-CH4-UP
echo M4-HMI-LAUNCHED
