#!/usr/bin/env python3
"""Find every 'IPluginAppConnector vtable dispatch' in libAppFramework.A.so.

Both shapes in this build start by loading the connector pointer from this+68 (this = bmw::PluginApp;
see docs/FRAMEWORK-LIB-ROLES.md §4):

  A  add #64,r4 | mov.l @(4,r4),r4 | mov.l @r4,r1 | add #imm,r1 | mov.l @r1,r0 | jsr @r0
  B  add #64,r4 | mov.l @(4,r4),r4 | mov.l @r4,r1 | mov.l @(disp,r1),r0 | jsr @r0

`imm` (shape A) or `disp*4` (shape B) is the BYTE offset into the IPluginAppConnector vtable,
i.e. slot = offset / 4, with vtable+0x08 the first destructor.

Usage: ./scan_connector_slots.py libAppFramework.A.so libAppFramework.A.so.syms.txt
"""
import sys

path, syms_path = sys.argv[1], sys.argv[2]
d = open(path, 'rb').read()

syms = []
for line in open(syms_path):
    t = line.split()
    if len(t) == 3 and t[1] in ('FUNC', 'OBJ') and t[0] != '0x00000000':
        syms.append((int(t[0], 16), t[2]))
syms.sort()


def nearest(addr):
    best = None
    for value, name in syms:
        if value <= addr:
            best = (value, name)
        else:
            break
    return best[1] if best else '?'

HEAD = b'\x40\x74\x41\x54\x42\x61'          # add #64,r4 ; mov.l @(4,r4),r4 ; mov.l @r4,r1
JSR = b'\x0b\x40'                            # jsr @r0
for off in range(0, len(d) - 12, 2):
    if d[off:off + 6] != HEAD:
        continue
    site = off + 6
    if d[site + 1] == 0x71 and d[site + 2:site + 6] == b'\x12\x60' + JSR:
        vt = d[site]                          # add #imm,r1
    elif d[site + 1] == 0x50 and d[site + 2:site + 4] == JSR:
        vt = (d[site] & 0x0f) * 4             # mov.l @(disp,r1),r0   (0x50n1, disp = low nibble)
    else:
        continue
    print(f"0x{off:05x} vtable+0x{vt:03x} slot {vt // 4:3d} {nearest(off)}")
