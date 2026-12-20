#!/bin/ksh
# doom-run.ksh -- one guarded, time-capped Doom session on the unit.
# Run via bench/cic-capture.sh (pushes binaries, keeps the transcript on the Mac).
#
#   Doom stops itself after DOOM_MAX_MS (3 min); SIGALRM backstop at +30 s;
#   this script SIGTERMs at 240 s and SIGKILLs 3 s later; p_guard restores the
#   HMI if the process ever dies without doing it itself.
# Presentation (v5): two canvases; a present thread blits/updates frame N while
# the main thread renders N+1. DOOM_SCALE=aspect (640x480 centred) unless the
# file doom-scale.txt here says "fill". DOOM_REASSERT_MS re-shows our
# displayable every 500 ms (the HMI takes over on hard keys). Holding BACK for
# 1 s quits Doom cleanly; hard keys are logged as "DOOM hardkey ...".
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
S=/mnt/EFS_RO/bin/sleep
$C 755 doomgeneric_cic p_guard

SCALE=aspect
[ -f ./doom-scale.txt ] && SCALE=$(/bin/cat ./doom-scale.txt)

# 3 s of colour bars first: expect RED | GREEN | BLUE left to right.
DOOM_CALIB=3000 DOOM_MAX_MS=180000 DOOM_STATS=1 DOOM_SCALE=$SCALE DOOM_REASSERT_MS=500 \
    ./doomgeneric_cic -iwad ./doom2.wad > ./doom.out 2>&1 &
D=$!
./p_guard --cid 301 --pid $D --timeout 260 > ./doomguard.out 2>&1 &
G=$!
echo "doom pid=$D  guard pid=$G  scale=$SCALE"

i=0
while [ $i -lt 240 ]; do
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
echo "=== doom.out (engine banner trimmed) ==="
/mnt/EFS_RO/opt/bin/grep -E "^(DOOM|canvas|VFB|GF |unregister|staging)" ./doom.out
echo "=== guard ==="
/bin/cat ./doomguard.out
