#!/bin/ksh
# doom-snap.ksh -- 45 s unattended Doom (title + attract demo) with DOOM_SNAP
# captures at three frames, for the colour investigation. No input needed.
# Writes snapN_{src,canvas,vfb}.raw into /mnt/hbuser/tmp (PERSISTENT, ~8 MB).
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
S=/mnt/EFS_RO/bin/sleep
$C 755 doomgeneric_cic p_guard

DOOM_MAX_MS=45000 DOOM_STATS=1 DOOM_SNAP=40,300,600 \
    ./doomgeneric_cic -iwad ./doom2.wad > ./doomsnap.out 2>&1 &
D=$!
./p_guard --cid 301 --pid $D --timeout 120 > ./doomsnapguard.out 2>&1 &
G=$!
echo "doom pid=$D  guard pid=$G"
i=0
while [ $i -lt 100 ]; do
    kill -0 $D 2>/dev/null || break
    $S 1
    i=$((i+1))
done
if kill -0 $D 2>/dev/null; then
    echo "STILL RUNNING after ${i}s -> SIGTERM"
    kill -TERM $D 2>/dev/null
    $S 3
    kill -0 $D 2>/dev/null && { echo "SIGKILL (guard must restore)"; kill -9 $D 2>/dev/null; }
fi
$S 2
kill $G 2>/dev/null
echo "elapsed_s=$i"
/mnt/EFS_RO/opt/bin/grep -E "^(DOOM|canvas|VFB|GF )" ./doomsnap.out
/bin/ls -l snap*.raw
