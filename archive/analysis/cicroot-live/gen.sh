#!/bin/sh
# Regenerate every derived file in analysis/cicroot-live/ (T12).
#   ./gen.sh          -- local reports + strings + disassembly excerpts
# The memory dumps (*.bin) can only be produced on the unit, read-only:
#   p_mem dump 14 0x08400000 0x000A7000 /tmp/ece-data-4m.bin
#   p_mem dump 14 0x08000000 0x0003D000 /tmp/ece-code-0m.bin
# (the probe writes raw bytes only: VA = base + file offset)
set -e
cd "$(dirname "$0")"
CID=cicroot

python3 map_dumps.py   > map-report.txt
python3 registry_decode.py > registry_decode.txt
python3 strings.py

# annotated SH-4 disassembly of the bodies quoted in docs/CICROOT-LIVE.md
# (d.py runs sh-unknown-nto-qnx6.3.0-objdump inside the running sh4qnx container)
D=../$CID/d.py
python3 "$D" 0x808c66c 0x40 > d_registry_getter.txt
python3 "$D" 0x808c630 0x40 > d_registry_ctor.txt
python3 "$D" 0x8066fa4 0x18 > d_vector_push_wrapper.txt
python3 "$D" 0x8066eb8 0x58 > d_vector_insert.txt
python3 "$D" 0x807bbcc 0x26 > d_vector_growth.txt
python3 "$D" 0x807bac4 0x30 > d_vector_bounds.txt
python3 "$D" 0x806fefc 0x60 > d_decl_builder.txt
python3 "$D" 0x80685a0 0x60 > d_vector_reserve.txt

echo "regenerated: map-report.txt registry_decode.txt strings.tsv d_*.txt"
