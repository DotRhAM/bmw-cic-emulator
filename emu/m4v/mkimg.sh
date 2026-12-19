#!/bin/sh
# usage: mkimg.sh NAME [coding-dir]   -> var/images/m4v-NAME.ifs (m4v image, optionally with another coding dir)
set -e
. "$(cd "$(dirname "$0")" && pwd)/../../emulator/paths.sh"
C=""; [ -n "$2" ] && C="$(cd "$2" && pwd)"
cd "$(dirname "$0")/../ifs"
if [ -n "$C" ]; then M4V_CODING="$C" python3 -I mk-m4v-spec.py > "m4v-$1.json"; else python3 -I mk-m4v-spec.py > "m4v-$1.json"; fi
mkdir -p "$IMAGES"; python3 -I mkifs.py "m4v-$1.json" "$IMAGES/m4v-$1.ifs"
