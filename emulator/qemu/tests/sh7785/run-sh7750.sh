#!/bin/sh
# run-sh7750.sh <cpu> [outdir] -- regression run of sh7750-regress.bin on an SH7750-family cpu (sh7750r, sh7751r)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; . "$HERE/../../../paths.sh"
CPU="$1"; OUT="${2:-${TMPDIR:-/tmp}/opencode/m1-sh7785/run-$CPU}"
mkdir -p "$OUT"; cd "$OUT"; rm -f scif.log qemu.log
"${QEMU:-$QEMU_BIN}" -M r2d -cpu "$CPU" -nographic -monitor none -serial null -serial file:scif.log \
  -d unimp,guest_errors -D qemu.log \
  -device loader,file="$HERE/sh7750-regress.bin",addr=0x08800000,force-raw=on \
  -device loader,addr=0xA8800000,cpu-num=0 2>/dev/null &
QPID=$!
sleep 4; kill $QPID 2>/dev/null || true; wait $QPID 2>/dev/null || true
echo "== $CPU scif.log"; cat scif.log; echo "== qemu.log"; cat qemu.log
