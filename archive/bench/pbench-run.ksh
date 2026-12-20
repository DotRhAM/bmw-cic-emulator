#!/bin/ksh
# pbench-run.ksh -- p_bench under p_guard. Run via bench/cic-capture.sh, which
# pushes the binaries and keeps the transcript on the Mac.
# Takes the display (exclusive overlay cid 301) for ~20-40 s, then gives it back.
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
S=/mnt/EFS_RO/bin/sleep
$C 755 p_bench p_guard

./p_bench > ./pbench.out 2>&1 &
P=$!
./p_guard --cid 301 --pid $P --timeout 120 > ./pbenchguard.out 2>&1 &
G=$!
echo "p_bench pid=$P  guard pid=$G"

i=0
while [ $i -lt 150 ]; do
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
kill $G 2>/dev/null
echo "elapsed_s=$i"
echo "=== pbench.out ==="
/bin/cat ./pbench.out
echo "=== guard ==="
/bin/cat ./pbenchguard.out
