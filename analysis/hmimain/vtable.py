#!/usr/bin/env python3
"""Dump a C++ vtable from the HmiMain carve, slot by slot.

Slot numbering: word 0 = offset-to-top, word 1 = typeinfo, so the first virtual
function is slot 0 at vtable+8.

Usage: python3 vtable.py 0x09236df4 [0x...]
"""
import sys

import elf

addr2name = {}
for i, name, value, size, info, shndx in elf.symbols():
    addr2name.setdefault(value, name)


def dump(va, n=14):
    print('vtable 0x%08x  (offset-to-top=%d, typeinfo=%s)' % (
        va, elf.mem32(va), addr2name.get(elf.mem32(va + 4), '0x%08x' % (elf.mem32(va + 4) or 0))))
    for s in range(n):
        a = va + 8 + s * 4
        v = elf.mem32(a)
        if v is None:
            break
        if v == 0:
            print('  slot %-2d  (+0x%02x)  0x00000000' % (s, 8 + s * 4))
        else:
            nm = addr2name.get(v, '')
            print('  slot %-2d  (+0x%02x)  0x%08x  %s' % (s, 8 + s * 4, v, nm))


if __name__ == '__main__':
    for a in sys.argv[1:]:
        dump(int(a, 0))
        print()
