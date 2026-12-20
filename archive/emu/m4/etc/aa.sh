# usage: ksh /etc/aa.sh   -- m4v.sh + Android Auto probe staging (emu/aa/run.sh): /mnt/hbdebug -> /dev/shmem/hbdebug,
#   AAPlugin helper files from /etc/aa, logs.on + autoconnect.on, car io-usb started with NO host controller, then HmiMain.
#   Nothing here touches a DSP (no cicaalive, no dspload in the image).
export PATH=/proc/boot:/bin:/usr/bin:/usr/Hmi/bin
export LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib:/usr/Hmi/otf
export MALLOC_MMAP_NOZERO=1 SYSNAME=nto TERM=vt100
# EMULATOR ONLY.  This script erases /dev/fs0p0 (the RAM flash devf-ram creates below).  On the car /dev/fs0p0 is the boot
# loader (CLAUDE.md H1): if the device already exists we are not on a fresh emulator boot, so stop before doing anything.
[ -e /dev/fs0p0 ] && { echo "M4-ABORT: /dev/fs0p0 exists before devf-ram was started; not the emulator (or second run). Nothing done."; exit 1; }
echo M4-START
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
# --- AA probe staging (EMULATOR ONLY; RAM only) ---
# /dev/shmem has no mkdir (ENOSYS, proven): files with '/' in their names create implicit dirs
/bin/ln -sP /dev/shmem/hbdebug /mnt/hbdebug
/bin/cp /etc/aa/libcicaa.so /etc/aa/hu.crt /etc/aa/hu.key /mnt/hbdebug/aap/
/bin/touch /mnt/hbdebug/aap/logs.on
[ -n "$AA_PIPE" ] && /bin/touch /mnt/hbdebug/aap/transport.pipe   # AA_PIPE=1: libcicaa-pipe uses the QEMU cic-hostpipe (emu/aa/aa_pipe_qnx.c)
[ -z "$AA_NOAUTO" ] && /bin/touch /mnt/hbdebug/aap/autoconnect.on   # AA_NOAUTO=1: no autoconnect (no Connect, no key hooks)
/bin/ls -l /mnt/hbdebug/aap
/sbin/io-usb $IOUSBARGS &
/usr/bin/waitfor /dev/io-usb/io-usb 10
echo AA-IOUSB-RC=$?
echo AA-STAGED
# AA_VTAP=1: emulator stand-in for cicaalive's video side (emu/aa/cicaalive-tap.c): /cicaa_live ring -> cic-hostpipe 0x06200000 -> host
[ -n "$AA_VTAP" ] && { /usr/bin/cicaalive-tap 06200000 & echo AA-VTAP=$!; }
/usr/Hmi/bin/HmiMain -c=MTP,mtp00-out,mtp00-in -ro=/usr/Hmi/data/ro -rw=/hbp/rw ${CPARG:--cp=/hbp/coding} -mp=11 -p1=11 -z=2 -p5=9 $HMIARGS &
echo HMIPID=$!
echo M4-HMI-LAUNCHED
# AA_VFEED=1 (plumbing test, no phone): upstream aa_video producer plays a test stream into /cicaa_live 30 s after HmiMain
[ -n "$AA_VFEED" ] && { (/bin/sleep 30; /usr/bin/vtapfeed /etc/aa/vtest.h264 30 60) & }
