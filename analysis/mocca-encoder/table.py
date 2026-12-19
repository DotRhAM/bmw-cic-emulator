#!/usr/bin/env python3
"""table.py - dump the sorted {char* name; void* transferFn; u32 classId} event-class table
at 0x83a7cec (82 entries) as TSV.  Used by docs/MOCCA-ENCODER.md."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E

TEXT = (0x8040000, 0x84a7444)


def u32(a):
    o = E.v2o(a)
    return None if o is None else int.from_bytes(E.d[o:o+4], 'little')


def is_name(v):
    if v is None or not (0x83a0000 <= v < 0x84a7444):
        return False
    s = E.cstr(v, 96)
    return bool(s) and len(s) > 3 and all(32 <= ord(c) < 127 for c in s)


def entry(a):
    n, f, c = u32(a), u32(a + 4), u32(a + 8)
    if is_name(n) and f and TEXT[0] <= f < TEXT[1] and c is not None and c < 0x2000:
        return n, f, c
    return None


a = 0x83a7cec
while entry(a - 12):
    a -= 12
print('# addr\tname\ttransferFn\tclassId')
while True:
    e = entry(a)
    if not e:
        break
    print('0x%08x\t%s\t0x%08x\t0x%02x' % (a, E.cstr(e[0], 96), e[1], e[2]))
    a += 12
