#!/bin/sh
# emu/m4v/build.sh -- builds the main display driver (emu/m3/build.sh -> emulator/guest/drivers/build/devg-qsm501.so, which the m4v images use) and the gfalpha test
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
sh "$HERE/../../emulator/guest/drivers/build.sh" >/dev/null
. "$HERE/../../emulator/paths.sh"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
SYMS=$(grep -ohE "\bgf_[a-z0-9_]+\b" ../gfalpha.c | sort -u)
{ echo ".text"; echo ".align 2"; for s in $SYMS; do echo ".global $s"; echo ".type $s,@function"; echo "$s:"; echo "  .long 0"; done; } > stub.s
$X-as -little -o stub.o stub.s; $X-ld -EL -shared -soname libgf.so.1 -o libgf.so.1 stub.o
$X-gcc -m4 -O2 -Wall -o gfalpha ../gfalpha.c ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib
ls -l gfalpha
'
