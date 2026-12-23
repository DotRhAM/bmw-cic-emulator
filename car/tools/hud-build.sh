#!/bin/sh
# Builds hudread, hudsend and hudtest for the CIC (SH-4) in the SDK container -> var/NAME/NAME
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/emulator/paths.sh"
mkdir -p "$ROOT/var/hudread" "$ROOT/var/hudsend" "$ROOT/var/hudtest"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$ROOT/car/tools:/s:ro" -v "$ROOT/var:/o" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
X=sh-unknown-nto-qnx6.3.0
for p in hudread hudsend hudtest; do $X-gcc -m4 -O2 -Wall -o /o/$p/$p /s/$p.c; $X-strip /o/$p/$p; done'
ls -l "$ROOT/var/hudread/hudread" "$ROOT/var/hudsend/hudsend" "$ROOT/var/hudtest/hudtest"
