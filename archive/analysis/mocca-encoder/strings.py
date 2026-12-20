#!/usr/bin/env python3
"""strings.py [substr] - printable ASCII strings in CicHighEceUsaRoot.elf with vaddrs."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E

MIN = 5
needle = sys.argv[1].lower() if len(sys.argv) > 1 else None
i, d = 0, E.d
while i < len(d):
    if 32 <= d[i] < 127:
        j = i
        while j < len(d) and 32 <= d[j] < 127:
            j += 1
        if j - i >= MIN:
            va = E.o2v(i)
            s = d[i:j].decode('latin-1')
            if va is not None and (needle is None or needle in s.lower()):
                print('%08x  %s' % (va, s))
        i = j
    else:
        i += 1
