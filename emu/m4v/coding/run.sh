#!/bin/sh
# run.sh NAME [extra mkcod args...]   -- build cod-NAME from us-best.args (override with ARGS=file) and run it, screenshot at 45 s -> emu/run/m4-shotcod-NAME-45.png
set -e
N=$1; shift
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../emulator/paths.sh"; cd "$HERE"
python3 mkcod.py "$N" "${ARGS:-us-best.args}" "$@"
cd ../../run
python3 m4v-run.py --ifs "$IMAGES/cod-$N.ifs" --script 'ksh /etc/m4v.sh' --secs ${SECS:-85} --shots ${SHOTS:-45,80} --otf --eep --mtpargs="-q /etc/${QUEUEFILE:-mtp-queue.txt}" --tag cod-$N --post 'ls /hbp/rw;while read -r l; do echo "$l"; done < /dev/shmem/otf.log;echo OTFLOG-END' > cod-$N.res 2>&1
cat cod-$N.res | tail -1
