# usage: ksh /etc/m3.sh [probe|draw]   (typed on the console by emu/run/m3-run.py)
MODE=${1:-draw}
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot
echo M3-START
/proc/boot/slogger &
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
echo M3-IODISPLAY-RC=$?
/usr/bin/waitfor /dev/io-display 10
echo M3-WAITFOR-RC=$?
if [ "$MODE" = probe ]; then
  /usr/bin/m3gf probe
  echo M3-PROBE-RC=$?
  /usr/bin/sloginfo
  echo ---drvlog
  while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log
  echo M3-DONE
else
  /usr/bin/m3gf draw &
fi
