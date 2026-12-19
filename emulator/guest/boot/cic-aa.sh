# usage: ksh /etc/cic-aa.sh   -- /etc/cic.sh + Android Auto staging (emu/aa-notes/aa-route.md): AAPlugin helper files in /mnt/hbdebug/aap
#   (RAM), libcicaa over the cic-hostpipe to the phone, the emulator cicaalive stand-in installed where AAPlugin looks for it.
#   Nothing touches a DSP.  Original header of cic.sh:
# full CIC stack (= m4v.sh) + fake-ch4 with the host key serial channel (/dev/ser2) feeding BOTH ch4 and fake-mtp's inject file.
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
# --- Android Auto staging (EMULATOR ONLY; RAM only; see emu/m4/etc/aa.sh for the probe variant) ---
# /dev/shmem has no mkdir (ENOSYS, proven): files with '/' in their names create implicit dirs
/bin/ln -sP /dev/shmem/hbdebug /mnt/hbdebug
/bin/cp /etc/aa/libcicaa.so /etc/aa/hu.crt /etc/aa/hu.key /mnt/hbdebug/aap/
/bin/cp /usr/bin/cicaalive-tap /mnt/hbdebug/aap/cicaalive   # (cp keeps 0555) AAPlugin spawns it at "show layer26"
/bin/touch /mnt/hbdebug/aap/logs.on /mnt/hbdebug/aap/transport.pipe
[ -z "$AA_NOAUTO" ] && /bin/touch /mnt/hbdebug/aap/autoconnect.on
/sbin/io-usb $IOUSBARGS &
/usr/bin/waitfor /dev/io-usb/io-usb 10
echo AA-STAGED
/usr/Hmi/bin/HmiMain -c=MTP,mtp00-out,mtp00-in -ro=/usr/Hmi/data/ro -rw=/hbp/rw ${CPARG:--cp=/hbp/coding} -mp=11 -p1=11 -z=2 -p5=9 $HMIARGS &
echo HMIPID=$!
/usr/bin/fake-ch4 -S /dev/ser2 -M ${INJ:-/dev/shmem/inj} $CH4OPTS &
/usr/bin/waitfor /dev/ipc/ioc/ch4 10
echo CIC-CH4-UP
echo M4-HMI-LAUNCHED
