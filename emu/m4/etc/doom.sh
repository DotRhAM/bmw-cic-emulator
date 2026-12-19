# usage: ksh /etc/doom.sh   -- display stack (slogger, io-display(qsm501), layermanager with the car's 8-layer cfg) + fake-ch4 + Doom.
# EMULATOR ONLY.  Unlike m4v.sh this script does NOT start devf-ram / flashctl, so it never erases /dev/fs0p0.
# Guard kept anyway: on the car /dev/fs0p0 is the boot loader (CLAUDE.md H1); if it exists we are not on a fresh emulator boot.
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib
export MALLOC_MMAP_NOZERO=1 SYSNAME=nto TERM=vt100
[ -e /dev/fs0p0 ] && { echo "DOOM-ABORT: /dev/fs0p0 exists; not the emulator. Nothing done."; exit 1; }
echo DOOM-START
/proc/boot/slogger -s128 &
/usr/bin/qidle &          # B33: idle hook executing sleep, so an idle guest does not hold a host core at 100 % (emu/m3/qidle.c)
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
/usr/bin/waitfor /dev/io-display 10
/proc/boot/layermanager -c /etc/layermanager.cfg $LMARGS &
/usr/bin/waitfor /dev/layermanager 40
echo DOOM-LM-RC=$?
: > /dev/shmem/ch4.in
if [ -n "$CH4REPLAY" ]; then /usr/bin/fake-ch4 -f $CH4REPLAY -i 50 -L 0 &
else /usr/bin/fake-ch4 -I /dev/shmem/ch4.in -S /dev/ser2 $CH4OPTS &
fi
/usr/bin/waitfor /dev/ipc/ioc/ch4 10
echo DOOM-CH4-UP
/bin/mkdir /dev/shmem/doom
cd /dev/shmem/doom
echo DOOM-LAUNCH
DOOM_STATS=1 DOOM_MAX_MS=${DOOMMS:-120000} DOOM_SCALE=${DOOMSCALE:-aspect} $DOOMENV /usr/bin/doomgeneric_cic -iwad /usr/share/doom/doom2.wad $DOOMARGS &
echo DOOMPID=$!
echo DOOM-LAUNCHED
