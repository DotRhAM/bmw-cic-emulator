# usage: ksh /etc/m3c.sh <mode>     env: CFG (layermanager cfg, default /etc/layermanager.cfg), LMARGS, HOLD
#   blit   : io-display + driver, run m3cb (blit matrix), dump driver trace
#   layers : io-display + driver, run m3cl (direct libgf multi-layer test, holds the picture)
#   lm     : + the car's layermanager, then m3cc two clients (cids 301/302 on different layers), holds
MODE=${1:-blit}
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot
echo M3C-START
/proc/boot/slogger &
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
echo M3C-IODISPLAY-RC=$?
/usr/bin/waitfor /dev/io-display 10
case $MODE in
blit)
  /usr/bin/m3cb
  echo ---drvlog
  while read -r l; do echo "$l"; done < /dev/shmem/qsm501.log
  echo M3C-DONE ;;
layers)
  /usr/bin/m3cl ${HOLD:-60} ${LMASK:-ff} ${LSKIP:-0} $LIDENT & ;;
lm)
  /proc/boot/layermanager -c ${CFG:-/etc/layermanager.cfg} $LMARGS &
  /usr/bin/waitfor /dev/layermanager 40
  echo M3C-LMWAIT-RC=$?
  # client A: cid 301, 900x480 at (0,0), host-surface blit (HmiMain style); client B: cid 302, 400x200 at (600,100) overlapping A, direct VFB writes;
  # B shows both cids.  Car cfg: A lands on gf layer 2 (top of layersOrder), B on layer 7 (below), layer 0 = the server black background.
  /usr/bin/m3cc 301 900 480 0 0 host 0xFF204060 ${HOLD:-60} &
  /usr/bin/waitfor /dev/shmem/cc301.done 120
  /usr/bin/m3cc 302 400 200 600 100 direct 0xFFFF8000 ${HOLD:-60} ${SHOW2:-301,302} &
  /usr/bin/waitfor /dev/shmem/cc302.done 120
  echo M3CC-ALLDRAWN ;;
esac
