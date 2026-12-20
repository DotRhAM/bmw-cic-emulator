#!/bin/ksh
# plock-viewport-run.ksh -- p_lock --viewport --hold 10 under p_guard. Run via bench/cic-capture.sh.
# Takes the display (cid 301) for ~10-25 s, then gives it back.
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
S=/mnt/EFS_RO/bin/sleep
$C 755 p_lock p_guard
./p_lock --plan --viewport --hold 10

./p_lock --viewport --hold 10 > ./plock.out 2>&1 &
P=$!
./p_guard --cid 301 --pid $P --timeout 60 > ./plockguard.out 2>&1 &
G=$!
echo "p_lock pid=$P  guard pid=$G"

i=0
while [ $i -lt 70 ]; do
    kill -0 $P 2>/dev/null || break
    $S 1
    i=$((i+1))
done
if kill -0 $P 2>/dev/null; then
    echo "STILL RUNNING after ${i}s -> SIGTERM"
    kill -TERM $P 2>/dev/null
    $S 3
    kill -0 $P 2>/dev/null && { echo "SIGKILL (guard must restore)"; kill -9 $P 2>/dev/null; }
fi
$S 2
# p_guard restores 301/256 but does NOT unlock: do it here if p_lock died locked.
if [ -f /tmp/p_lock.locked ]; then
    echo "LOCK MARKER LEFT -> p_lock --unlock-only"
    ./p_lock --unlock-only
fi
kill $G 2>/dev/null
echo "elapsed_s=$i"
echo "=== plock.out ==="
/bin/cat ./plock.out
echo "=== guard ==="
/bin/cat ./plockguard.out
