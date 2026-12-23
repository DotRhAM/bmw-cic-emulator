#!/bin/sh
# emulator/guest/fakes/moip/build.sh -> build/fake-moip, build/moip-relay (SDK container, as fakes/mtp/build.sh)
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../paths.sh"
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o /w/build/fake-moip /w/fake-moip.c -lsocket -lm
sh-unknown-nto-qnx6.3.0-gcc -m4 -O2 -Wall -o /w/build/moip-relay /w/moip-relay.c -lsocket; ls -l /w/build/*'
