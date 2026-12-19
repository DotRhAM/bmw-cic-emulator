#!/usr/bin/env python3
"""Heuristic function-entry finder for the HmiMain carve.

The OTF build puts a GOT prologue
    mova A,r0 ; mov.l A,r12 ; add r0,r12
near the top of almost every non-leaf function, preceded by the register-save
sequence `mov.l rN,@-r15 ...`. Walking back from any address to that pattern
gives the entry without needing section headers or a symbol table.

Usage: python3 funcstart.py 0x8d61466 [0x...]
"""
import struct
import sys

import elf

sym_by_addr = sorted((v, n) for i, n, v, sz, info, sh in elf.symbols() if sh != 0)


def owner(va):
    best = None
    for v, n in sym_by_addr:
        if v <= va:
            best = n
        else:
            break
    return best or '?'


def word(va):
    return elf.mem16(va)


def is_got_prologue(va):
    w0, w1, w2 = word(va), word(va + 2), word(va + 4)
    if w0 is None or w1 is None or w2 is None:
        return False
    if not ((w0 & 0xFF00) == 0xC700 and (w1 & 0xF000) == 0xD000):
        return False
    if ((w1 >> 8) & 0xF) != 12 or w2 != 0x3C0C:
        return False
    lit0 = ((va + 4) & ~3) + (w0 & 0xFF) * 4
    lit1 = ((va + 6) & ~3) + (w1 & 0xFF) * 4
    return lit0 == lit1


for arg in sys.argv[1:]:
    va = int(arg, 0)
    found = None
    pro = [a for a in range(va - 0x600, va + 0x60, 2) if is_got_prologue(a)]
    for a in reversed(pro) if pro else []:
        if True:
            # entry = start of the mov.l rN,@-r15 save run immediately before
            e = a
            while True:
                w = word(e - 2)
                if w is not None and (w & 0xF00F) in (0x2006, 0x200A, 0xF00A, 0xF00B):
                    e -= 2
                    continue
                w2 = word(e - 4)
                if w is not None and (w & 0xFF00) == 0x4F00:   # sts.l pr,@-r15 is 0x4F22
                    e -= 2
                    continue
                break
            if e <= va:
                found = (a, e)
                break
    if found:
        a, e = found
        print('%08x  got-prologue@%08x  entry@%08x  (symbol %s)' % (va, a, e, owner(e)))
    else:
        print('%08x  no got-prologue within 0x600  (symbol %s)' % (va, owner(va)))
