#!/bin/sh
# usage: m4/try.sh TAG fb inst fkt hexpayload ...   rebuild queue + image, run 40 s, print OTF lines after 'Configuration OK'
cd "$(dirname "$0")/.." || exit 1
T=$1; shift
python3 m4/setextra.py carfs/hmi/mtp-queue.txt "$@" && (cd ifs && python3 -I mkifs.py m4.json out/m4.ifs >/dev/null) && \
python3 run/m4-run.py --secs 45 --shots 40 --tag $T --otf --eep --mtpargs='-q /etc/mtp-queue.txt' --post 'ls -lR /hbp/rw;while read -r l; do echo "$l"; done < /dev/shmem/otf.log;echo MTPLOG-END' >/dev/null 2>&1
python3 run/otftxt.py run/m4-console$T.log | sed -n '/Configuration OK/,$p' | grep -v "MT_HEARTBEAT\|Registered STUB\|setActive\|^w[0-9]* M\|^w[0-9]* \[$" | head -${LINES_MAX:-60}
