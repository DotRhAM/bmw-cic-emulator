#!/bin/sh
# emu/unit/guest/build.sh -- builds unit-trip (EMULATOR ONLY tripwire) with the SH-4 QNX 6.3.2 SDK container (SDK read-only).
set -eu
G=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$G/../../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$G:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu; sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; export PATH="$QNX_HOST/usr/bin:$PATH"; cd /w
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o unit-trip unit-trip.c && sh-unknown-nto-qnx6.3.0-strip unit-trip'
echo "built $G/unit-trip"
