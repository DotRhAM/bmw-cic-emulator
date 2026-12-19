#!/usr/bin/env python3
"""T12 — verify that the live /proc/14/as dumps map linearly to virtual addresses,
and diff them against the static carve.

Rule being tested:  VA = DUMP_BASE + file_offset          (base is the address given to
`p_mem dump 14 <addr> <len> <file>`; the probe writes pure bytes, no header).

Outputs a report on stdout. Reads only local files:
  analysis/cicroot/CicHighEceUsaRoot.elf   (static carve, via analysis/cicroot/elf.py)
  analysis/cicroot-live/ece-data-4m.bin    (dump @ 0x08400000, 684032 B, truncated early)
  analysis/cicroot-live/ece-code-0m.bin    (dump @ 0x08000000, 249856 B, all zeros)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E  # noqa: E402  (carve reader: LOADS, v2o, d)

DATA = os.path.join(HERE, 'ece-data-4m.bin')
CODE = os.path.join(HERE, 'ece-code-0m.bin')
DATA_BASE = 0x08400000
CODE_BASE = 0x08000000


def seg(va):
    for base, off, fsz in E.LOADS:
        if base <= va < base + fsz:
            return base, base + fsz
    return None


def main():
    data = open(DATA, 'rb').read()
    code = open(CODE, 'rb').read()
    print(f'carve  : {len(E.d)} B, LOADS ' +
          ', '.join(f'{hex(b)}+{hex(s)}' for b, _o, s in E.LOADS))
    print(f'dump A : base {hex(DATA_BASE)} len {len(data)} B ({len(data)//4096} pages) '
          f'-> covers {hex(DATA_BASE)}..{hex(DATA_BASE+len(data))}')
    print(f'dump B : base {hex(CODE_BASE)} len {len(code)} B, nonzero bytes = '
          f'{sum(1 for b in code if b)}')

    # ---- anchor 1: a string whose carve address is known ----
    anchors = [0x08400000, 0x084281f4, 0x0842af78, 0x0845e044]
    print('\n[anchor check] VA = dump base + file offset')
    for va in anchors:
        off = va - DATA_BASE
        if off < 0 or off >= len(data):
            print(f'  {hex(va)}: outside dump')
            continue
        dmp = data[off:off + 48].split(b'\0')[0]
        car = E.cstr(va, 48)
        print(f'  {hex(va)}  dump_off {hex(off)}  dump={dmp[:44]!r}  carve={car!r}  '
              f'{"MATCH" if dmp.decode("latin-1") == car else "DIFFER"}')

    # ---- full byte diff over the carve-covered part of the dump ----
    print('\n[byte diff] dump A vs carve at the same VA')
    end = min(len(data), E.LOADS[0][0] + E.LOADS[0][2] - DATA_BASE)
    diff = [i for i in range(end) if data[i] != E.d[E.v2o(DATA_BASE + i)]]
    print(f'  compared {end} B ({hex(DATA_BASE)}..{hex(DATA_BASE+end)}): '
          f'{len(diff)} differing bytes' + (f', first at {hex(DATA_BASE+diff[0])}' if diff else ''))
    print(f'  carve segment 0 ends at {hex(E.LOADS[0][0]+E.LOADS[0][2])}; '
          f'dump continues {len(data)-end} B past it (live-only bytes)')

    # second segment region, if the dump reached it
    l1b, _l1o, l1s = E.LOADS[1]
    if DATA_BASE + len(data) > l1b:
        n = min(DATA_BASE + len(data), l1b + l1s) - l1b
        d2 = [i for i in range(n) if data[l1b - DATA_BASE + i] != E.d[E.v2o(l1b + i)]]
        print(f'  segment 1 region covered: {n} B, {len(d2)} differing')
    else:
        print(f'  segment 1 ({hex(l1b)}..{hex(l1b+l1s)}) NOT reached by this dump')

    # ---- where the truncation actually is ----
    first_unmapped = E.LOADS[0][0] + E.LOADS[0][2]          # 0x84a6444
    print(f'\n[truncation] dump A stops at {hex(DATA_BASE+len(data))} = '
          f'page {hex((DATA_BASE+len(data)) & ~0xfff)}; the gap between PT_LOADs is '
          f'{hex(first_unmapped)}..{hex(E.LOADS[1][0])}, so the read stopped on the '
          f'first gap page')

    # ---- dump B is entirely below the first PT_LOAD ----
    print(f'\n[dump B] {hex(CODE_BASE)}..{hex(CODE_BASE+len(code))} lies entirely below '
          f'the first PT_LOAD base {hex(E.LOADS[0][0])}: it holds no program bytes.')


if __name__ == '__main__':
    main()
