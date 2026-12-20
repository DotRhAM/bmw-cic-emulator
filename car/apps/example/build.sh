#!/bin/sh
# car/apps/example/build.sh -- the minimal platform app (example.c), SH-4 QNX 6.3.2 SDK container: build/example
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$CAR_PLATFORM:/plat:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
$X-gcc -m4 -O2 -Wall -I/plat -o example ../example.c
$X-strip example
ls -l example
'
