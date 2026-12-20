#!/usr/bin/env python3
"""pv.py <value> ... : find pool slots holding value, and the literal loads that read them."""
import struct, sys
import elf as E

d = E.d
LITS = []
for b, o, f in E.LOADS:
    for i in range(0, f - 4, 2):
        w = struct.unpack_from('<H', d, o + i)[0]
        if (w & 0xF000) != 0xD000:
            continue
        addr = b + i
        slot = ((addr + 4) & ~3) + (w & 0xFF) * 4
        LITS.append((addr, (w >> 8) & 0xF, slot))

def slots_holding(val):
    out = []
    for b, o, f in E.LOADS:
        for i in range(0, f - 4, 4):
            if struct.unpack_from('<I', d, o + i)[0] == val:
                out.append(b + i)
    return out

def rng(lo, hi):
    out = []
    for b, o, f in E.LOADS:
        for i in range(0, f - 4, 4):
            v = struct.unpack_from('<I', d, o + i)[0]
            if lo <= v <= hi:
                out.append((b + i, v))
    return out

for a in sys.argv[1:]:
    if '-' in a:
        lo, hi = [int(x, 0) for x in a.split('-')]
        print('=== range', hex(lo), hex(hi))
        for va, v in rng(lo, hi):
            loads = [x for x in LITS if x[2] == va]
            print('  slot 0x%x -> 0x%x  loads=%s' % (va, v, ','.join(hex(x[0]) for x in loads[:6])))
        continue
    v = int(a, 0)
    print('=== value 0x%x' % v)
    for s in slots_holding(v):
        loads = [x for x in LITS if x[2] == s]
        print('  slot 0x%x loads=%s' % (s, ' '.join('%s:r%d' % (hex(x[0]), x[1]) for x in loads[:10])))
