#!/usr/bin/env python3
"""Find every 4-byte little-endian occurrence of an address inside the carve
(i.e. vtable slots, function-pointer tables, literal pools that hold it), and
name the enclosing exported symbol.

Usage: python3 dataref.py 0x8e5eff0 [0x...]
"""
import struct
import sys

import elf

sym_by_addr = sorted((v, n) for i, n, v, sz, info, sh in elf.symbols() if sh != 0)
NAMES = [n for v, n in sym_by_addr]
ADDRS = [v for v, n in sym_by_addr]


def owner(va):
    lo, hi = 0, len(ADDRS) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if ADDRS[mid] <= va:
            best = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        return '?'
    return '%s+0x%x' % (NAMES[best], va - ADDRS[best])


for arg in sys.argv[1:]:
    want = int(arg, 0)
    pat = struct.pack('<I', want)
    print('== %08x' % want)
    hits = 0
    for p in elf.LOADS:
        po, pv, fsz = p[1], p[2], p[4]
        blob = elf.data[po:po + fsz]
        i = blob.find(pat)
        while i != -1:
            if i % 4 == 0:
                va = pv + i
                print('   data %08x  in %s' % (va, owner(va)))
                hits += 1
            i = blob.find(pat, i + 1)
    if not hits:
        print('   (no data reference)')
