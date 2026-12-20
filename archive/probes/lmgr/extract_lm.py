#!/usr/bin/env python3
"""Extract usr/bin/layermanager from the compressed boot IFS at the start of fs0p2.img.

Usage: extract_lm.py private/dumps/flash-20261215/fs0p2.img OUT.elf
Reads the image only (private/dumps/ is read-only); writes OUT.elf. Uses the pure-python
LZO1X decompressor from third_party/PCM-Forge/PCM4/tools/lzo1x.py (local clone, not committed).
IFS entry offset/size (4501240 / 237568) were found with probes/lmgr/ifs_list.py."""
import sys, struct, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'PCM-Forge', 'PCM4', 'tools'))
import lzo1x

img, outp = sys.argv[1], sys.argv[2]
data = open(img, 'rb').read()
SIG = b'\xEB\x7E\xFF\x00'
so = data.find(SIG)
assert so >= 0, "no startup header"
# startup header: <LHBBHHLLLLLLLLLH6sL
vals = struct.unpack_from('<LHBBHHLLLLLLLLLH6sL', data, so)
(sign, version, flags1, flags2, header_size, machine, startup_vaddr,
 paddr_bias, image_paddr, ram_paddr, ram_size, startup_size, stored_size,
 imagefs_paddr, imagefs_size, preboot_size, unk6, addr_off) = vals
compression = (flags1 >> 2) & 7
print(f"startup@{so:#x} version={version} machine={machine:#x} flags1={flags1:#x} "
      f"compression={compression} startup_size={startup_size:#x} stored_size={stored_size:#x} "
      f"imagefs_size={imagefs_size:#x}")

ptr = so + startup_size
decomp = bytearray()
nblocks = 0
while True:
    clen = struct.unpack_from('>H', data, ptr)[0]
    ptr += 2
    if clen == 0:
        break
    nblocks += 1
    out = bytearray()
    src = data[ptr:ptr+clen]
    # decode one self-terminating stream; rely on block length
    try:
        o, ip, reason = lzo1x.decompress_stream(src, 0, out)
        out = o
    except Exception as e:
        print(f"  lzo block {nblocks} error: {e}")
        break
    decomp += out
    ptr += clen
print(f"decompressed {len(decomp)} bytes from {nblocks} blocks")


import os
for nm,off,sz in ((b'layermanager',4501240,237568),):
    open(outp,'wb').write(decomp[off:off+sz])
    print('wrote', decomp[off:off+4])
