#!/usr/bin/env python3
"""Synthesise the /dev/eeprom/Coding/Cod_Master files for the emulator (NOT car data: invented values).
Sizes are the car's (private/captures/syspage-20261217/dev-ls.txt); contents are zero except the HMI block, where the bytes
come from HmiMain's own feature table (descriptor words [offset, (value<<8)|mask, id]): see emu/m4-notes/hmimain-boot.md.
usage: mkcoding.py OUTDIR"""
import os, sys
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sizes = {'APIX': 100, 'APIX_CID': 100, 'Audio_System': 120, 'CAF_ID': 8, 'ExBox': 120, 'HMI': 120, 'System_Adjustment': 100, 'Telefon_Telematik_Online': 80}
files = {k: bytearray(v) for k, v in sizes.items()}
def setv(f, off, mask, val): files[f][off] = (files[f][off] & ~mask) | (val & mask)
setv('System_Adjustment', 7, 0xff, 0x0d)   # BAUREIHE = F13: table value 13 (0x0d); 0xdf was a misread, A/B-proven wrong (m4-notes/coding-experiments.md)
setv('System_Adjustment', 9, 0x07, 1)      # PRODUKTLINIE = l6_w (runtime VarMapEntry id 0x781, block System_Adjustment, offset 9, mask 7, value 1)
for k, v in files.items(): open(os.path.join(out, k), 'wb').write(bytes(v))
print('wrote', sorted(files), 'to', out)
