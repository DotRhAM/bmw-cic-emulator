#!/bin/sh
# emulator/guest/drivers/build.sh -- build the guest drivers with the SDK toolchain (no licence; plain gcc driver):
#   build/devg-qsm501.so  the SM501 display driver (the car's io-display loads it as its display driver)
#   build/qidle           idle hook that executes sleep, so an idle guest does not hold a host core at 100 %
# (the prototype clients m3gf and smfb are built by emu/m3/build.sh)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../paths.sh"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
X=sh-unknown-nto-qnx6.3.0
$X-gcc -m4 -O2 -Wall -o qidle ../qidle.c
$X-gcc -m4 -O2 -Wall -shared -fPIC -Wl,-soname,devg-qsm501.so -o devg-qsm501.so ../devg-qsm501.c -L$QNX_TARGET/shle/usr/lib -lffb
$X-readelf -d devg-qsm501.so | grep -E "NEEDED|SONAME"
ls -l devg-qsm501.so qidle
'
