# usage: ksh /etc/cic-doom.sh   -- start Doom over the running HMI (as bench/doom-run.ksh on the car: DOOM_REASSERT_MS=500, BACK held 1 s quits).
# EMULATOR ONLY.  Never touches flash; the /dev/fs0p0 guard of the other scripts does not apply (devf-ram's fs0p0 exists here), so none is needed.
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot:/lib:/usr/lib
/usr/bin/qidle &          # B33: idle hook executing sleep, so an idle guest does not hold a host core at 100 % (emu/m3/qidle.c)
export MALLOC_MMAP_NOZERO=1 SYSNAME=nto
/bin/mkdir /dev/shmem/doom
cd /dev/shmem/doom
echo CIC-DOOM-LAUNCH
DOOM_STATS=1 DOOM_MAX_MS=${DOOMMS:-1800000} DOOM_SCALE=${DOOMSCALE:-aspect} DOOM_REASSERT_MS=500 /usr/bin/doomgeneric_cic -iwad /usr/share/doom/doom2.wad $DOOMARGS &
echo CIC-DOOMPID=$!
