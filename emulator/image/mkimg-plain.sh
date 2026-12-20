#!/bin/sh
# emulator/image/mkimg-plain.sh -> var/images/cic-plain.ifs : the cic image (mk-cic-spec.py) with the profile's coding and nothing
# else: no unit stack (no flash, HDD, network), no AA.  The m5 test and the watchdog model tests (cic test watchdog) boot it.
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
C=$IMAGE_WORK/coding-plain; mkcoding "$C"
mkspec "$C" "" "$SPECS/cic-plain.json"
python3 -I "$HERE/mkifs.py" "$SPECS/cic-plain.json" "$IMAGES/cic-plain.ifs" > /dev/null
echo "image var/images/cic-plain.ifs ($(wc -c < "$IMAGES/cic-plain.ifs") B)"
