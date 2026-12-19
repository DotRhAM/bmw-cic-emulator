#!/bin/sh
# run.sh NAME [extra mkcod args...]   -- build cod-NAME from the profile coding.args (override with ARGS=file) and run it, screenshot at 45 s -> emu/run/m4-shotcod-NAME-45.png
set -e
N=$1; shift
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../emulator/paths.sh"; cd "$HERE"
python3 "$FW_TOOLS/mkcod.py" "$N" "${ARGS:-$PROFILE_DIR/coding.args}" "$@"
cd "$EMU/run"
python3 m4v-run.py --ifs "$IMAGES/cod-$N.ifs" --script 'ksh /etc/m4v.sh' --secs ${SECS:-85} --shots ${SHOTS:-45,80} --otf --eep --mtpargs="-q /etc/${QUEUEFILE:-mtp-queue.txt}" --tag cod-$N --post 'ls /hbp/rw;while read -r l; do echo "$l"; done < /dev/shmem/otf.log;echo OTFLOG-END' > cod-$N.res 2>&1
cat cod-$N.res | tail -1
