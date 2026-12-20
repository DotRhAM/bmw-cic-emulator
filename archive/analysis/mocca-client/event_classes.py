#!/usr/bin/env python3
"""Dump the sorted 12-byte {char* className; u32 fn; u32 classId} event-class table.
Scan of the first PT_LOAD for entries whose word[0] points at an ASCII class name and
word[1] points into .text. Prints every entry in address order (the table is sorted by name)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cicroot'))
import elf as E

d = E.d
TEXT = (0x8040000, 0x84a7444)


def is_name(v):
    if not (TEXT[0] <= v < TEXT[1]):
        return None
    s = E.cstr(v, 90)
    if not s or len(s) < 6:
        return None
    if not all(32 <= ord(c) < 127 for c in s):
        return None
    # event class names only
    if not s.endswith('Event'):
        return None
    return s


def is_fn(v):
    return TEXT[0] <= v < TEXT[1]


for va in range(0x83a6000, 0x83ac000, 4):
    name = is_name(E.u32(va))
    if name and is_fn(E.u32(va + 4)):
        print('0x%06x  %-52s fn=0x%08x class=%#04x' % (va, name, E.u32(va + 4), E.u32(va + 8)))
