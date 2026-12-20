#!/bin/ksh
# A26 idle sweep: which /dev/ipc/ioc channels carry traffic when nothing is pressed.
# Read-only on every channel. No writes, no display calls.
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
G=/mnt/EFS_RO/opt/bin/grep
$C 755 p_ch4
for D in ch2 ch3 ch5 ch6 ch7 ch8; do
    ./p_ch4 --dev /dev/ipc/ioc/$D --seconds 4 --hexall > ./sw-$D.out 2>&1
    echo "=== $D rc=$?"
    $G -E "summary|open|fail" ./sw-$D.out
    echo "    hex_lines=$($G -c "PCH4 hex " ./sw-$D.out)"
    $G -m 4 "PCH4 hex " ./sw-$D.out
done
