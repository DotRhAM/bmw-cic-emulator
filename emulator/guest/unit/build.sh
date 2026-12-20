#!/bin/sh
# emulator/guest/unit/build.sh -- builds unit-trip (EMULATOR ONLY tripwire) with the SH-4 QNX 6.3.2 SDK container (SDK read-only).
set -eu
G=$(cd "$(dirname "$0")" && pwd); . "$G/../../paths.sh"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$G:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu; sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; export PATH="$QNX_HOST/usr/bin:$PATH"; cd /w && mkdir -p build && cd build
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o unit-trip ../unit-trip.c && sh-unknown-nto-qnx6.3.0-strip unit-trip'
echo "built $G/build/unit-trip"
