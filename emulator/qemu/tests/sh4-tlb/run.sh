#!/bin/sh
# run.sh [QEMU] [OUT]  -- bare-metal SH-4A TLB/ASID test (patch 0027); compare OUT with expected.txt
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../paths.sh"; cd "$HERE"
Q="${1:-$QEMU_BIN}"; O="${2:-${TMPDIR:-/tmp}/sh4-tlb-out.txt}"; rm -f "$O"
"$Q" -M r2d -cpu sh7785 -display none -nic none -monitor none -serial null -serial file:"$O" \
  -device loader,file=tlbtest.bin,addr=0x08800000,force-raw=on -device loader,addr=0xA8800000,cpu-num=0 &
P=$!
for i in 1 2 3 4 5 6 7 8 9 10; do sleep 1; grep -q DONE "$O" 2>/dev/null && break; done
kill $P
cmp "$O" expected.txt && echo "sh4-tlb PASS" || { echo "sh4-tlb FAIL"; diff expected.txt "$O"; }
