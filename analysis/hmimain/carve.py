#!/usr/bin/env python3
"""Carve and verify HmiMain from the fs0p2 flash image.

Target: private/dumps/flash-20261215/fs0p2.img (78,643,200 B, read-only input)
Offset 0x02989000, exact ELF extent 0x12b23a0 = 19,604,384 B.

Verification checks performed (all must pass):
  * ELF32 LE, e_machine=42 (SH-4), e_type=2 (EXEC), e_shnum=0
  * e_entry = 0x081f3a40 (immediately past the PLT)
  * DT_NEEDED list = the 10 entries in docs/HMIMAIN-VIDEO-PATH.md §1.2
  * the 7,264 B tail after the extent is all zero
  * sha256 of the 19,611,648 B 16-KiB-rounded read = 1fcecdc9...a976
    (the figure quoted in docs/HMIMAIN-VIDEO-PATH.md §1.1)

Usage: python3 carve.py [OUT]      (default OUT = HmiMain.elf)
"""
import hashlib
import os
import struct
import sys

SRC = '../../private/dumps/flash-20261215/fs0p2.img'
OFF = 0x02989000
EXTENT = 0x12B23A0
ROUNDED = 0x12B4000
TAIL = ROUNDED - EXTENT
EXPECT_ROUNDED_SHA = '1fcecdc9c62cfaffe6b9d22ee72fe5d9c44a38e7f238fb1c08a080d740b9a976'
EXPECT_NEEDED = ['libBMWOTFapi.so.2',
                 'libproject_qnxapp_collect_srvlayermanager_client.so',
                 'libCoreFramework.A.so',
                 'libAppFramework.A.so',
                 'libhmibidi.so',
                 'libsocket.so.2',
                 'libm.so.2',
                 'libgf.so.1',
                 'libecpp-ne.so.4',
                 'libc.so.2']


def main(out='HmiMain.elf'):
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), SRC)
    with open(src, 'rb') as f:
        f.seek(OFF)
        blob = f.read(EXTENT)
        f.seek(OFF + EXTENT)
        tail = f.read(TAIL)
    with open(src, 'rb') as f:                     # rounded read, for the doc's sha
        f.seek(OFF)
        rblob = f.read(ROUNDED)
    with open(out, 'wb') as f:
        f.write(blob)

    ok = True
    def chk(cond, msg):
        nonlocal ok
        ok = ok and cond
        print(('  PASS  ' if cond else '  FAIL  ') + msg)

    print('carve: %s -> %s (%d B)' % (src, out, len(blob)))
    chk(len(blob) == EXTENT, 'extent == 0x%x (%d)' % (EXTENT, EXTENT))
    chk(blob[:4] == b'\x7fELF' and blob[4] == 1 and blob[5] == 1, 'ELF32 little-endian')
    chk(struct.unpack_from('<H', blob, 16)[0] == 2, 'e_type = EXEC')
    chk(struct.unpack_from('<H', blob, 18)[0] == 42, 'e_machine = 42 (SH-4)')
    chk(struct.unpack_from('<H', blob, 48)[0] == 0, 'e_shnum = 0 (no section headers)')
    chk(struct.unpack_from('<I', blob, 24)[0] == 0x081f3a40, 'e_entry = 0x081f3a40')
    chk(sum(1 for b in tail if b) == 0, 'tail (%d B) all zero' % TAIL)
    chk(hashlib.sha256(rblob).hexdigest() == EXPECT_ROUNDED_SHA,
        'sha256(19,611,648 B) matches HMIMAIN-VIDEO-PATH.md §1.1')
    print('  info  sha256(%d B carve) = %s' % (len(blob), hashlib.sha256(blob).hexdigest()))

    # DT_NEEDED, read straight from PT_DYNAMIC (no section headers available)
    phoff = struct.unpack_from('<I', blob, 0x1C)[0]
    phnum = struct.unpack_from('<H', blob, 0x2A)[0]
    ph = [struct.unpack_from('<8I', blob, phoff + i * 32) for i in range(phnum)]
    load = [p for p in ph if p[0] == 1]
    dyn = [p for p in ph if p[0] == 2][0]

    def v2o(va):
        for p in load:
            if p[2] <= va < p[2] + p[4]:
                return p[1] + (va - p[2])
    tags = {}
    for i in range(dyn[4] // 8):
        t, v = struct.unpack_from('<iI', blob, dyn[1] + i * 8)
        if t == 0:
            break
        tags.setdefault(t, []).append(v)
    strtab = v2o(tags[5][0])
    needed = []
    for off in tags.get(1, []):
        e = blob.find(b'\0', strtab + off)
        needed.append(blob[strtab + off:e].decode())
    chk(needed == EXPECT_NEEDED, 'DT_NEEDED = the 10 entries of §1.2 (%d found)' % len(needed))

    print('\n%s' % ('ALL CHECKS PASSED' if ok else 'CHECKS FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
