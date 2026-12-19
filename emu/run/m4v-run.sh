#!/bin/sh
# usage: m4v-run.sh TAG [extra m4v-run.py args]
# rebuild image first: cd emu/ifs && python3 -I mk-m4v-spec.py > m4v.json && python3 -I mkifs.py m4v.json out/m4v.ifs
cd "$(dirname "$0")"
TAG=$1; shift
python3 m4v-run.py --ifs ../ifs/out/m4v.ifs --script 'ksh /etc/m4v.sh' --secs 70 --shots 30,60 --otf --eep --mtpargs='-q /etc/mtp-queue.txt' --tag "$TAG" \
 --post 'while read -r l; do echo "QSM $l"; done < /dev/shmem/qsm501.log;echo QSMEND;while read -r l; do echo "$l"; done < /dev/shmem/otf.log;echo OTFEND;/usr/bin/sloginfo;echo SLOG-END;while read -r l; do echo "$l"; done < /dev/shmem/mtp.log;echo MTPLOG-END' "$@"
