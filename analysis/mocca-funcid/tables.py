#!/usr/bin/env python3
"""tables.py - emit the ordered declaration list of the two video taste/collect
functions as TSV: ordinal, call-site, node address, method name (r6), builder.

This is the machine-checkable source of the numbered tables in docs/MOCCA-FUNCID.md.
It re-decodes the instruction stream itself (no objdump), so it is independent of
the annotated disassembly in taste_*.txt.
"""
import struct, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E

DECL = 0x806fefc      # declaration builder  (assigns an id)
IMPL = 0x8072ac0      # implementation builder (does not)
PARAM = 0x807203c     # parameter builder     (does not)
ZERO = 0x81b20f0      # node initialiser, not a taste declaration

def dec(v):
    o = E.v2o(v)
    return E.cstr(v, 120) if o is not None else None

def walk(start, n):
    o = E.v2o(start)
    regs = {}
    for i in range(0, n, 2):
        a = start + i
        w = struct.unpack_from('<H', E.d, o + i)[0]
        if (w & 0xF000) == 0xD000:
            regs[(w >> 8) & 0xF] = E.u32(((a + 4) & ~3) + (w & 0xFF) * 4)
        elif (w & 0xF0FF) == 0x400B:          # jsr @rN
            yield a, regs
            continue

if __name__ == '__main__':
    print('file\tordinal\tsite\tnode\tname\tbuilder')
    for f, entry, ln in (('sink', 0x81b7b18, 0x39a), ('master', 0x81bfa80, 0x3a0)):
        n = 0
        seen = set()
        for a, regs in walk(entry, ln):
            if a in seen:
                continue
            seen.add(a)
            fn = regs.get(1)
            if fn not in (DECL, IMPL, PARAM, ZERO) and fn != 0x806ff9c:
                continue
            tag = {DECL: 'DECL(id)', IMPL: 'impl(no id)', PARAM: 'param(no id)',
                   ZERO: 'zero-init', 0x806ff9c: 'DE-REGISTER'}[fn]
            node = regs.get(4)
            name = (dec(regs.get(6)) or '') if fn in (DECL, IMPL, PARAM) else ''
            ordn = ''
            if fn == DECL:
                n += 1
                ordn = str(n)
            print('%s\t%s\t0x%x\t0x%x\t%s\t%s'
                  % (f, ordn, a, node or 0, name, tag))
