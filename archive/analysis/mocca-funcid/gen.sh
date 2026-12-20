#!/bin/sh
# Regenerate analysis/mocca-funcid/* from private/dumps/flash-20261215/fs0p2.img (read-only).
# The carve must already exist (python3 analysis/cicroot/carve.py); its sha256 is checked
# by docs/MOCCA-FUNCID.md §1. Needs the `sh4qnx` docker container with the QNX SDK.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
CIC="$HERE/../cicroot"
d() { python3 "$CIC/d.py" "$1" "$2"; }

{
  echo "### declaration builder, 3-arg: 0x806fefc (assigns node+12 = count-1)"
  d 0x806fefc 0x50
  echo "### declaration builder, 4-arg: 0x806ff4c (same id assignment)"
  d 0x806ff4c 0x50
  echo "### registry singleton accessor: 0x808c66c (slot 0x84ab06c)"
  d 0x808c66c 0x40
  echo "### insert + id=(u16)(count-1): 0x808c6cc"
  d 0x808c6cc 0x40
  echo "### vector push_back wrapper: 0x8066fa4 -> 0x8066eb8 (count+0, cap+4, data+8)"
  d 0x8066fa4 0x30
  d 0x8066eb8 0x70
  echo "### de-register (zero node+12, erase): 0x806ff9c -> 0x808c6ac"
  d 0x806ff9c 0x40
  d 0x808c6ac 0x30
  echo "### erase: 0x8072998 = find(0x8072864) + range-erase(0x8068894)"
  d 0x8072998 0x30
  d 0x8072864 0x30
  d 0x8068894 0x60
  echo "### implementation builder: 0x8072ac0 -> 0x80729f8 (second registry, NO id)"
  d 0x8072ac0 0x50
  d 0x80729f8 0x30
  echo "### parameter builder: 0x807203c (NO id)"
  d 0x807203c 0x50
  echo "### sender takes the id from *(classinfo+8): 0x806bc60"
  d 0x806bc60 0x40
} > "$HERE/registry.txt"

d 0x81b7b18 0x39a > "$HERE/taste_sink.txt"      # CPVideoSinkDevImpl collect, entry 0x81b7b18
d 0x81bfa80 0x3a0 > "$HERE/taste_master.txt"    # CPVideoConnectionMasterDevImpl collect, entry 0x81bfa80

python3 "$HERE/tables.py" > "$HERE/tables.tsv"
