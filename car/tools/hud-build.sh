#!/bin/sh
# Builds hudread and hudsend for the CIC (SH-4) in the SDK container -> var/hudread/hudread, var/hudsend/hudsend
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/emulator/paths.sh"
mkdir -p "$ROOT/var/hudread" "$ROOT/var/hudsend"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$ROOT/car/tools:/s:ro" -v "$ROOT/var:/o" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
X=sh-unknown-nto-qnx6.3.0
for p in hudread hudsend; do $X-gcc -m4 -O2 -Wall -o /o/$p/$p /s/$p.c; $X-strip /o/$p/$p; done'
ls -l "$ROOT/var/hudread/hudread" "$ROOT/var/hudsend/hudsend"
