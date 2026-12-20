#!/usr/bin/env python3
"""Call-site xref inside the HmiMain carve.

Scans both PT_LOAD ranges for the three SH-4 direct-call idioms this binary uses:
  mov.l L,rN ; bsrf rN     target = insn_addr + 4 + mem32(L)
  mov.l L,rN ; jsr  @rN    target = mem32(L)
  bsr/bra  rel             target = next_insn + disp*2
and reports every site whose target equals one of the given addresses.

Usage: python3 xref.py 0x8e5eff0 [0x...]
"""
import collections
import struct
import sys

import elf

WANT = {int(a, 0) for a in sys.argv[1:]}
res = collections.defaultdict(set)

for p in elf.LOADS:
    po, pv, fsz = p[1], p[2], p[4]
    blob = elf.data[po:po + fsz]
    for i in range(len(blob) // 2):
        w = struct.unpack_from('<H', blob, i * 2)[0]
        addr = pv + i * 2
        if (w & 0xF00F) == 0x0003:                                  # bsrf rN
            reg = (w >> 8) & 0xF
            for back in range(1, 5):
                wb = struct.unpack_from('<H', blob, (i - back) * 2)[0]
                if (wb & 0xF000) == 0xD000 and ((wb >> 8) & 0xF) == reg:
                    lit = ((pv + (i - back) * 2 + 4) & ~3) + (wb & 0xFF) * 4
                    val = elf.mem32(lit)
                    if val is not None:
                        t = (addr + 4 + val) & 0xffffffff
                        if t in WANT:
                            res[t].add(addr)
                    break
        elif (w & 0xF0FF) == 0x400B:                                # jsr @rN
            reg = (w >> 8) & 0xF
            for back in range(1, 5):
                wb = struct.unpack_from('<H', blob, (i - back) * 2)[0]
                if (wb & 0xF000) == 0xD000 and ((wb >> 8) & 0xF) == reg:
                    lit = ((pv + (i - back) * 2 + 4) & ~3) + (wb & 0xFF) * 4
                    v = elf.mem32(lit)
                    if v in WANT:
                        res[v].add(addr)
                    break
        elif (w & 0xF000) in (0xA000, 0xB000):                      # bra / bsr
            disp = w & 0xFFF
            if disp & 0x800:
                disp -= 0x1000
            t = (pv + (i + 2) * 2 + disp * 2) & 0xffffffff
            if t in WANT:
                res[t].add(addr)

for t in sorted(WANT):
    print('%08x: %d refs %s' % (t, len(res[t]), ' '.join('%08x' % x for x in sorted(res[t]))))
