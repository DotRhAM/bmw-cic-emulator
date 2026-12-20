#!/usr/bin/env python3
"""x.py <substr> ... : find string VAs and xrefs (pool entries holding the VA, then
literal-pool loads of those slots; also mova/mov.w-pool direct refs)."""
import struct, sys
import elf as E

d = E.d
base, off, fsz = E.LOADS[0]
LOADS = E.LOADS

def inload(va):
    return E.v2o(va) is not None

# enumerate all literal-pool loads in both loads: (insn_addr, reg, pool_slot)
LITS = []
for b, o, f in LOADS:
    for i in range(0, f - 4, 2):
        w = struct.unpack_from('<H', d, o + i)[0]
        if (w & 0xF000) != 0xD000:
            continue
        addr = b + i
        slot = ((addr + 4) & ~3) + (w & 0xFF) * 4
        LITS.append((addr, (w >> 8) & 0xF, slot))

def mem(va):
    o = E.v2o(va)
    return None if o is None or o + 4 > len(d) else struct.unpack_from('<I', d, o)[0]

def find_str(sub, maxn=40):
    out, s, i = [], sub.encode(), 0
    while len(out) < maxn:
        i = d.find(s, i)
        if i < 0:
            break
        va = E.o2v(i)
        if va is not None:
            out.append(va)
        i += 1
    return out

def refs(target, depth=2):
    """return list of (site_desc). level1: pool load whose slot constant == target.
    level2: pool slot holding target, then loads of that slot."""
    out = []
    for a, r, slot in LITS:
        if slot == target:
            out.append((a, 'direct-slot-load r%d' % r))
    # data words equal to target
    for b, o, f in LOADS:
        for i in range(0, f - 4, 2):
            v = struct.unpack_from('<I', d, o + i)[0]
            if v == target:
                va = b + i
                out.append((va, 'DATAWORD'))
                if depth > 1:
                    for a, r, slot in LITS:
                        if slot == va:
                            out.append((a, 'load-of-dataword 0x%x r%d' % (va, r)))
    return out

if __name__ == '__main__':
    for sub in sys.argv[1:]:
        print('=== %r' % sub)
        for va in find_str(sub):
            print('  str 0x%x %r' % (va, E.cstr(va, 100)))
            for a, k in refs(va)[:14]:
                tgt = E.u32(a)
                print('     ref@0x%x %s held=0x%x' % (a, k, tgt or 0))
