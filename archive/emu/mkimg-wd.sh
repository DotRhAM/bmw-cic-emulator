#!/bin/sh
# emulator/image/mkimg-wd.sh crash|nop -> var/images/cic-wdplug.ifs : the G2 boot-loop rehearsal image for cic test watchdog crash
# (docs: HMI watchdog model): the cic image + Plugins/NOP, the crash-on-create NopPlugin (crash) or the no-op plugin (nop) from archive/emu/plugin;
# the profile's coding has REMOTE_HMI=- (plugins allowed).  The watchdog model tests that need no plugin boot cic-plain.ifs (mkimg-plain.sh).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
case "$1" in crash) SO=NopPluginCrash.so;; nop) SO=NopPlugin.so;; *) echo "usage: mkimg-wd.sh crash|nop"; exit 2;; esac
C=$IMAGE_WORK/coding-wd; mkcoding "$C"
P=mnt/EFS_RO/Hmi/data/ro/Plugins/NOP
mkspec "$C" "$P/NopPlugin.manifest=$EMU_PLUGIN/NopPlugin.manifest,$P/NopPlugin.xml=$EMU_PLUGIN/NopPlugin.xml,$P/NopPlugin.so=$EMU_PLUGIN/build/$SO" "$SPECS/cic-wdplug.json"
python3 -I "$HERE/mkifs.py" "$SPECS/cic-wdplug.json" "$IMAGES/cic-wdplug.ifs" > /dev/null
echo "image var/images/cic-wdplug.ifs ($1, $(wc -c < "$IMAGES/cic-wdplug.ifs") B)"
