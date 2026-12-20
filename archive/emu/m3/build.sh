#!/bin/sh
# emu/m3/build.sh -- (devg-qsm501 and qidle moved to emulator/guest/drivers/build.sh) build m3gf (libgf client) and smfb with the SDK toolchain (no licence; plain gcc driver).
# Links against a LINK-ONLY stub whose SONAME is libgf.so.1 (same trick as out/build-gfx.sh);
# at runtime the car's real libgf.so.1 (firmware/local/f13-us/carfs/ifs/libgf.so.1) is loaded from the IFS.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../emulator/paths.sh"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
SYMS=$(grep -ohE "\bgf_[a-z0-9_]+\b" ../m3gf.c | sort -u)
{ echo ".text"; echo ".align 2"
  for s in $SYMS; do echo ".global $s"; echo ".type $s,@function"; echo "$s:"; echo "  .long 0"; done
} > stub.s
$X-as -little -o stub.o stub.s
$X-ld -EL -shared -soname libgf.so.1 -o libgf.so.1 stub.o
$X-gcc -m4 -O2 -Wall -o m3gf ../m3gf.c ./libgf.so.1 -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib
$X-gcc -m4 -O2 -Wall -o smfb ../smfb.c
$X-readelf -d m3gf | grep NEEDED
ls -l m3gf smfb
'
