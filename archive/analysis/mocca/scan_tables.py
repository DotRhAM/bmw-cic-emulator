#!/usr/bin/env python3
"""scan_tables.py — prove/deny that a static deserializer table exists in .data.

A deserializer table, as read by the receiver at 0x806c0c4/0x806c0ca, is a pair
{u32 count; void** fns;} where fns[i] is a code pointer. This scans every 4-byte
aligned word pair in the .data PT_LOAD for that shape.

Result on CicHighEceUsaRoot (sha256 a3eb30d3…c7d4a): 2 control pairs address .data,
0 pairs form {count, array-of-code-pointers} -> no static table, the table is runtime-only.
Basis of docs/MOCCA-TRANSFER.md §3.
"""
import struct, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'cicroot'))
import elf as E

d = E.d
DATA_BASE, DATA_SIZE = 0x84A7444, 333604
TEXT_LO, TEXT_HI = 0x8040000, 0x84A7444       # end of the code+rodata PT_LOAD
o0 = E.v2o(DATA_BASE); o1 = o0 + DATA_SIZE

ctrl, hits = 0, []
for o in range(o0, o1 - 8, 4):
    n, p = struct.unpack_from('<II', d, o)
    if not (1 <= n <= 600):
        continue
    po = E.v2o(p)
    if po is None or p < DATA_BASE or po >= o1:
        continue
    ctrl += 1
    ok = 0
    for k in range(n):
        if po + 4*k + 4 > o1:
            break
        v = struct.unpack_from('<I', d, po + 4*k)[0]
        if TEXT_LO <= v < TEXT_HI:
            ok += 1
        else:
            break
    if ok >= n and n >= 2:
        hits.append((DATA_BASE + (o - o0), n, p))

print('control pairs {count, ptr-into-.data}:', ctrl)
print('qualifying tables:', len(hits))
for a, n, p in hits:
    print('  desc 0x%x count=%d fns=0x%x' % (a, n, p))
