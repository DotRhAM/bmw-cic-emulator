#!/bin/sh
# emu/plugin/run.sh NAME VARIANT [extra mkcod args...]
#   VARIANT: nop   -> Plugins/NOP/{NopPlugin.manifest,NopPlugin.xml,NopPlugin.so}
#            crash -> same files, NopPlugin.so = the crash-on-create build
#            none  -> no plugin (baseline)
# Builds image cod-plug-NAME from emu/m4v/coding/us-best.args (+ extra args, e.g. --set REMOTE_HMI=-), boots it once
# (one QEMU) and writes emu/run/cod-plug-NAME.res + the console log / screenshots of m4v-run.py.
set -e
N=plug-$1; V=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../emulator/paths.sh"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/NOP
case $V in
  nop)   SO=NopPlugin.so ;;
  crash) SO=NopPluginCrash.so ;;
  none)  SO= ;;
  *) echo "variant?"; exit 2 ;;
esac
[ -n "$SO" ] && export M4V_EXTRA="$P/NopPlugin.manifest=../plugin/NopPlugin.manifest,$P/NopPlugin.xml=../plugin/NopPlugin.xml,$P/NopPlugin.so=../plugin/build/$SO"
cd "$HERE/../m4v/coding"
python3 mkcod.py "$N" us-best.args "$@"
cd ../../run
python3 m4v-run.py --ifs "$IMAGES/cod-$N.ifs" --script 'ksh /etc/m4v.sh' --secs ${SECS:-85} --shots ${SHOTS:-45,80} --otf --eep \
  --mtpargs="-q /etc/mtp-queue.txt" --tag cod-$N \
  --post 'ls -l /usr/Hmi/data/ro/Plugins /usr/Hmi/data/ro/Plugins/NOP;echo NOPLOG-BEGIN;cat /dev/shmem/nop-plugin.log;echo NOPLOG-END;pidin -p HmiMain;echo PIDIN-END;/usr/bin/sloginfo;echo SLOG-END;cat /dev/shmem/otf.log;echo OTFLOG-END' > cod-$N.res 2>&1
tail -1 cod-$N.res
