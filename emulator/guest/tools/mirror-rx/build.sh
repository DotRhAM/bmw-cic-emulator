#!/bin/sh
# emulator/guest/tools/mirror-rx/build.sh -- builds mirror-rx (EMULATOR-ONLY guest end of the shadow-mode host pipe) with the SH-4 QNX 6.3.2
# SDK container (SDK read-only).  Output: build/mirror-rx
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../paths.sh"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu; sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o mirror-rx ../mirror-rx.c
sh-unknown-nto-qnx6.3.0-readelf -d mirror-rx | grep NEEDED; ls -l mirror-rx'
