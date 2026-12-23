#!/bin/sh
# car/apps/aa/hd/build-decoder.sh -- build/h264blob.bin: the c64avc decoder for the video DSP (bmw-cic-androidauto src/c64avc, GPL-3.0) with
# c64avc-argb1555.patch (GPL-3.0 as well).  Needs TI's C6000 compiler 7.4.24 (var/ti-cgt/c6000_7.4.24, docker image cic-ti-cgt:base).  1 to 2 minutes.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../../emulator/paths.sh"
T=$VAR/ti-cgt; O=$T/hd; S=$O/src; IMAGE=2363004
[ -x "$T/c6000_7.4.24/bin/cl6x" ] || { echo "no TI compiler in $T/c6000_7.4.24"; exit 2; }
rm -rf "$S"; mkdir -p "$S"
git -C "$AA_SOURCES" archive dea2e07 src/c64avc | tar -x -C "$S"
patch -s -p1 -d "$S" < "$HERE/c64avc-argb1555.patch"
docker run --rm --platform linux/amd64 -v "$T/c6000_7.4.24:/cgt:ro" -v "$S/src/c64avc:/src:ro" -v "$O:/out" -e TI_CGT=/cgt -e IMAGE=$IMAGE -e BUILD=/out \
    -e EXTRA_CFLAGS=-DC64AVC_TEST_720P cic-ti-cgt:base bash /src/scripts/dsp_build.sh > "$O/build.log" 2>&1 || { tail -20 "$O/build.log"; exit 1; }
python3 -I - "$O/dsp-$IMAGE-c64avc/blob.bin" "$HERE/../build/h264blob.bin" <<'P'
import struct, sys
d = open(sys.argv[1], 'rb').read(); h = 0x811c9dc5
for x in d: h = ((h ^ x) * 0x01000193) & 0xffffffff
w = lambda o: struct.unpack_from('<I', d, o)[0]
assert w(0) == 0x42435641 and len(d) % 4 == 0, 'no blob header'
open(sys.argv[2], 'wb').write(struct.pack('<5I', 0x42504141, 1, w(0x1c) - len(d), len(d), h) + d)
print('h264blob.bin: %d bytes at 0x%08x' % (len(d), w(0x1c) - len(d)))
P
