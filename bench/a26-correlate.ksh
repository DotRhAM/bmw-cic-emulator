#!/bin/ksh
# A26 correlated capture: ch5 (busy) then ch2 (light), while the user presses keys.
# Read-only. Nothing is sent, nothing is displayed.
export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib
cd /mnt/hbuser/tmp || exit 1
C=/mnt/EFS_RO/opt/bin/chmod
$C 755 p_ch4
echo "### window 1 (ch5) opens NOW for 20 s"
./p_ch4 --dev /dev/ipc/ioc/ch5 --seconds 20 --hexall > ./a26-ch5-act.out 2>&1
echo "### window 1 closed; window 2 (ch2) opens NOW for 12 s"
./p_ch4 --dev /dev/ipc/ioc/ch2 --seconds 12 --hexall > ./a26-ch2-act.out 2>&1
echo "### window 2 closed"
/mnt/EFS_RO/opt/bin/grep summary ./a26-ch5-act.out
/mnt/EFS_RO/opt/bin/grep summary ./a26-ch2-act.out
