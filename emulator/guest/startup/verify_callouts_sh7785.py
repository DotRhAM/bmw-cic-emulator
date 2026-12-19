#!/usr/bin/env python3 -I
"""Compare the callout blobs assembled from callouts_sh7785.S with the car's
startup bytes (READ-ONLY read of private/dumps/flash-20261215/fs0p2.img).  Header words
are compared except `patcher`, which is a relocation (0 in the unlinked .o)."""
import struct, sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../..')); import paths
exec(open(os.path.join(os.path.dirname(__file__), 'gen_callouts_sh7785.py')).read().split('def main')[0].replace('#!/usr/bin/env python3 -I',''))
img = open(IMG, 'rb').read(0x20000)
txt = open(sys.argv[2], 'rb').read()
syms = {}
for l in open(sys.argv[1]):
    m = re.match(r'([0-9a-f]+) [Tt] (\w+)', l)
    if m: syms[m.group(2)] = int(m.group(1), 16)
bad = 0
for name, va, patcher, desc in BLOBS:
    o = syms[name]
    size = struct.unpack_from('<I', img, va + 8 - BASE)[0]
    car = img[va - BASE: va + 12 + size - BASE]
    mine = txt[o: o + 12 + size]
    # word 1 (patcher) is a relocation in the .o
    a = car[:4] + b'\0\0\0\0' + car[8:]
    ok = (a == mine)
    bad += not ok
    print('%-24s car 0x%08x  size 0x%03x  %s' % (name, va, size, 'IDENTICAL' if ok else 'MISMATCH'))
sys.exit(1 if bad else 0)
