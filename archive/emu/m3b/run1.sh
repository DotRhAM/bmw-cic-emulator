#!/bin/sh
# quick probe run: emu/m3b/run1.sh [script-args]
cd "$(dirname "$0")/.." && (cd ifs && python3 -I mkifs.py m3b.json out/m3b.ifs >/dev/null) && python3 run/m3-run.py --probe --no-check --ifs ifs/out/m3b.ifs --cmd "LMARGS=\"$*\" ksh /etc/m3b.sh lm" --out ${OUT:-$TMPDIR/opencode/m3b/r} $EXTRA --timeout ${TMO:-200} | tail -2; sed -n '/M3B-START/,$p' ${OUT:-$TMPDIR/opencode/m3b/r}/m3-console.log
