#!/bin/sh
# usage: mkimg.sh NAME [coding-dir]   -> var/images/m4v-NAME.ifs (m4v image, optionally with another coding dir)
set -e
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../paths.sh"
C=""; [ -n "$2" ] && C="$(cd "$2" && pwd)"
mkdir -p "$IMAGES" "$SPECS"
if [ -n "$C" ]; then M4V_CODING="$C" python3 -I "$HERE/mk-m4v-spec.py" > "$SPECS/m4v-$1.json"; else python3 -I "$HERE/mk-m4v-spec.py" > "$SPECS/m4v-$1.json"; fi
python3 -I "$HERE/mkifs.py" "$SPECS/m4v-$1.json" "$IMAGES/m4v-$1.ifs"
