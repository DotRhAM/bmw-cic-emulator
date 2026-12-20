# usage: ksh /etc/m3b.sh [lm|draw]   -- [lm|draw|diag] io-display + our driver + the car's layermanager (+ client test in draw mode)
# env: LMARGS = extra layermanager arguments (e.g. "-v 3 -s 3")
MODE=${1:-draw}
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot
echo M3B-START
/proc/boot/slogger &
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
echo M3B-IODISPLAY-RC=$?
/usr/bin/waitfor /dev/io-display 10
/proc/boot/layermanager -c /etc/layermanager.cfg $LMARGS &
/usr/bin/waitfor /dev/layermanager 40
echo M3B-LMWAIT-RC=$?
if [ "$MODE" = lm ]; then
  /usr/bin/sloginfo
  echo M3B-SLOG-END
  /usr/bin/pidin
  echo ---drvlog
  while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log
  echo M3B-DONE; echo M3-DONE
elif [ "$MODE" = diag ]; then
  /usr/bin/m3bd
  echo M3B-DIAG-END
  echo ---drvlog
  while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log
  echo M3B-DONE; echo M3-DONE
else
  /usr/bin/m3bc ${HOLD:-60} &
fi
