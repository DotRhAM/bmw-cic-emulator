#!/bin/sh
# emu/fakes/ch4/build.sh -- build fake-ch4 for QNX 6.3.2 SH4 with the SDK container
# (plain gcc driver, no license check, SDK mounted read-only). Output: build/fake-ch4
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o fake-ch4 ../fake-ch4.c
sh-unknown-nto-qnx6.3.0-readelf -d fake-ch4 | grep NEEDED
ls -l fake-ch4
'
