#!/bin/sh
# emu/startup/build.sh -- build startup-qemu-r2d (SH7785 board) with the QNX 6.3.2 SH SDK.
#
# Runs on the Mac; compiles inside the i386 SDK container (bmw-cic-sh4-sdk:qnx632,
# see out/Dockerfile). The SDK is mounted read-only; only emu/startup/build/ is written.
#
# Output: build/startup-qemu-r2d.elf, final-linked at 0x88010100 (code right after
#         the 0x100-byte startup header; rule proven from the car image, emu/ifs/README.md).
# Then: byte-compare of the car-copied callouts against private/dumps/flash-20261215/fs0p2.img.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)

docker run --rm --platform linux/386 \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" \
    -v "$HERE:/w" \
    --entrypoint sh bmw-cic-sh4-sdk:qnx632 -c '
set -eu
/usr/local/bin/setup-sdk.sh >/dev/null
T=$QNX_TARGET; X=sh-unknown-nto-qnx6.3.0
GCCLIB=$(dirname $($X-gcc -print-libgcc-file-name))
CF="-m4 -ml -O2 -Wall -fno-builtin -nostdinc -I$T/usr/include -I$GCCLIB/include"
mkdir -p /w/build && cd /w/build
set -x
$X-gcc $CF -c -o main.o ../main.c
$X-gcc $CF -c -o sh7785_board.o ../sh7785_board.c
$X-gcc -m4 -ml -nostdinc -c -o callouts_sh7785.o ../callouts_sh7785.S
$X-ld -r -u _start -o startup-qemu-r2d \
    main.o sh7785_board.o callouts_sh7785.o $T/shle/usr/lib/libstartup.a \
    -L$T/shle/lib -L$T/shle/usr/lib -lucl -llzo -lc $GCCLIB/libgcc.a
$X-nm -u startup-qemu-r2d > undefined.txt || true
$X-ld -Ttext=0x88010100 -e _start -o startup-qemu-r2d.elf startup-qemu-r2d
$X-nm -n callouts_sh7785.o > callouts.nm
$X-objcopy -O binary -j .text callouts_sh7785.o callouts_text.bin
$X-size startup-qemu-r2d.elf
'
echo "--- unresolved symbols (must be empty):"
cat "$HERE/build/undefined.txt"
echo "--- byte-compare of the car-copied callouts:"
python3 -I "$HERE/verify_callouts_sh7785.py" "$HERE/build/callouts.nm" "$HERE/build/callouts_text.bin"
