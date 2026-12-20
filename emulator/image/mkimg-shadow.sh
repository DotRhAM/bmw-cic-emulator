#!/bin/sh
# emulator/image/mkimg-shadow.sh -> var/images/cic-shadow.ifs : the cic image with the profile's coding + the shadow mode guest end and
# the car-side tap for an in-emulator check (car/tools/mirror/notes/mirror.md): usr/bin/mirror-rx (host pipe -> fake-mtp / fake-ch4 inject
# files), usr/bin/p_mirror (the READ-ONLY car tap, run here against fake-ch4 only), usr/bin/p_ch4 (ch4 framing reader the test runs).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"; . "$HERE/common.sh"; mkdir -p "$SPECS" "$IMAGE_WORK" "$IMAGES"
C=$IMAGE_WORK/coding-shadow; mkcoding "$C"
mkspec "$C" "usr/bin/mirror-rx=$GUEST_MIRROR_RX/build/mirror-rx,usr/bin/p_mirror=$CAR_MIRROR/build/p_mirror,usr/bin/p_ch4=$GUEST_TOOLS/p_ch4/build/p_ch4" "$SPECS/cic-shadow.json"
python3 -I "$HERE/mkifs.py" "$SPECS/cic-shadow.json" "$IMAGES/cic-shadow.ifs" > /dev/null
echo "image var/images/cic-shadow.ifs ($(wc -c < "$IMAGES/cic-shadow.ifs") B)"
