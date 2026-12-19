#!/usr/bin/env python3
"""Decode the live declaration-node records in nodes.bin and print the three ids.

Node = 16 B, native **little-endian** words (the carve is `EI_DATA=1`):
  +0   u32  const char* project key        (builder 0x806ff28: mov.l r5,@r4)
  +4   u32  const char* method/class name  (builder 0x806ff24: mov.l r6,@(4,r4))
  +8   u8   flag 0   (builder zeroes it 0x806ff0a; live 0x22/0x62 -> rewritten later)
  +9   u8   flag 1   (builder writes 1  0x806ff16)
  +10  u8   flag 2   (builder writes 0  0x806ff1e)
  +11  u8   flag 3   (never written)
  +12  u16  id       (0x808c6cc: (u16)(count-1); stored by 0x806ff36)
  +14  u16  never written (reads 0)

Records are 16-byte strided but NOT 16-byte aligned: nodes.bin starts 8 B before the
first record, so the scan is done at every 4-aligned offset and filtered.

Reads only local files. Prints nothing to disk; `nodes.bin` is the live dump of
VA 0x084BD900 (0x600 B) taken with `p_mem dump 14 0x84bd900 0x600 /tmp/nodes.bin`.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E  # noqa: E402

BASE = 0x084BD900
NODES = os.path.join(HERE, 'nodes.bin')
TARGETS = {
    0x084BDA64: ('startVideoGrabbing', 0x084281F4),
    0x084BDA24: ('requestStartVideoSource', 0x08428234),
    0x084BDD20: ('buildVideoConnection', 0x0842AF78),
}


def printable(s):
    return bool(s) and all(32 <= ord(c) < 127 for c in s)


def main():
    raw = open(NODES, 'rb').read()
    u32 = lambda o: struct.unpack_from('<I', raw, o)[0]
    rows, seen = [], set()
    for off in range(0, len(raw) - 16):
        key, name, flags, ident = (u32(off + 4 * i) for i in range(4))
        ks, ns = E.cstr(key, 120), E.cstr(name, 120)
        if not (ks and ns and printable(ks) and printable(ns)):
            continue
        fb = raw[off + 8:off + 12]
        if fb[1] != 1 or fb[2] or fb[3] or ident > 0x7BF:
            continue
        if BASE + off in seen:
            continue
        seen.add(BASE + off)
        rows.append((BASE + off, ks, ns, fb[0], ident))

    rows.sort()
    print('%-10s %-6s %s' % ('node VA', 'id', 'name'))
    for va, ks, ns, f0, ident in rows:
        print('%-10s %-6d %-34s f8=%02x  %s' % (hex(va), ident, ns, f0, ks[:56]))
    print('\n%d records, %d distinct ids, range %d..%d'
          % (len(rows), len({r[4] for r in rows}), min(r[4] for r in rows),
             max(r[4] for r in rows)))

    ok = True
    print('\n[the three operations]')
    for va, (want_name, want_str) in TARGETS.items():
        row = [r for r in rows if r[0] == va]
        if not row:
            print('  %s: MISSING' % hex(va))
            ok = False
            continue
        _, ks, ns, f0, ident = row[0]
        # the name record must agree with the name string the pool literal feeds in
        good = ns == want_name and raw[va - BASE + 4:va - BASE + 8] == \
            struct.pack('<I', want_str)
        print('  %s  id=%-5d (0x%03X)  name=%-28s f8=%02x  %s'
              % (hex(va), ident, ident, ns, f0, 'PROVEN match' if good else 'MISMATCH'))
        ok &= good
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
