#!/bin/sh
# car/coding/build.sh -- build codewrite for QNX 6.3.2 SH4 (SDK container): one file for the emulated units and the car
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../emulator/paths.sh"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -std=gnu99 -Wall -s -o codewrite ../codewrite.c
sh-unknown-nto-qnx6.3.0-nm -D codewrite | grep " U " || true
ls -l codewrite
'
