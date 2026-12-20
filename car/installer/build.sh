#!/bin/sh
# car/installer/build.sh -- the binaries the base installer stages are the platform's (car/platform/build.sh: CicApps.so, cicsup,
# cicprobe; fault-injection shims for the emulator).  Apps are built by their own car/apps/NAME/build.sh and installed with
# `stage.py install-app NAME`.  The sshd bundle: build-sshd.sh.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
exec sh "$HERE/../platform/build.sh"
