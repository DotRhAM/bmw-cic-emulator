#!/bin/sh
# emulator/build-all.sh -- builds every guest binary, then every live image, from the tracked sources plus the local inputs
# (third_party/, private/, firmware/local/).  Needs docker with the SDK container image bmw-cic-sh4-sdk:qnx632 (sdk/).
# Not part of it: the QEMU build (emulator/qemu/build.sh).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/paths.sh"
[ -f "$AA_CARFS/io-usb" ] || python3 -I "$FW_TOOLS/extract_aa_carfs.py"
for b in guest/startup guest/drivers guest/fakes/mtp guest/fakes/ch4 guest/fakes/otf guest/fakes/eeprom guest/fakes/videoctrl guest/unit guest/tools/p_ch4; do
    echo "== build $b"; sh "$HERE/$b/build.sh" > /dev/null
done
for b in $CAR_PLATFORM $CAR_AA $CAR_EXAMPLE $CAR_APPS/doom $CAR_APPS/status $CAR_MIRROR $GUEST_MIRROR_RX; do echo "== build ${b#$ROOT/}"; sh "$b/build.sh" > /dev/null; done
sh "$IMAGE_BUILDER/mkimg-unit.sh"; sh "$IMAGE_BUILDER/mkimg-unit.sh" --apps
for i in shadow plain; do sh "$IMAGE_BUILDER/mkimg-$i.sh"; done
