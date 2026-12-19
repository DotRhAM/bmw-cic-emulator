#!/bin/sh
# emu/fakes/mtp/build.sh -- build fake-mtp + mtp-client for QNX 6.3.2 SH4 (SDK container, as fakes/ch4/build.sh).
# Output: build/fake-mtp build/mtp-client
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../.." && pwd)
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
mkdir -p /w/build && cd /w/build
for p in fake-mtp mtp-client; do
  sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o $p ../$p.c
  sh-unknown-nto-qnx6.3.0-readelf -d $p | grep NEEDED
  ls -l $p
done
'
