#!/bin/sh
# emulator/guest/tools/p_ch4/build.sh -- builds p_ch4 (read-only ch4 input reader / framing checker; the mirror test runs it in the guest
# against fake-ch4) with the SH-4 QNX 6.3.2 SDK container (SDK read-only).  Output: build/p_ch4
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../paths.sh"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu; sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -o p_ch4 ../p_ch4.c -L"$QNX_TARGET/shle/lib" -L"$QNX_TARGET/shle/usr/lib" -lsocket -lm
ls -l p_ch4'
