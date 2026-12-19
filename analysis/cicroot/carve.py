#!/usr/bin/env python3
"""Carve CicHighEceUsaRoot from the fs0p2 boot IFS. Read-only on private/dumps/."""
import struct, sys, os, hashlib
sys.path.insert(0, '/Users/isaacrivas10/Personal/bmw/third_party/PCM-Forge/PCM4/tools')
import lzo1x

IMG = '/Users/isaacrivas10/Personal/bmw/private/dumps/flash-20261215/fs0p2.img'
data = open(IMG, 'rb').read()

SIG = b'\xEB\x7E\xFF\x00'
so = data.find(SIG)
vals = struct.unpack_from('<LHBBHHLLLLLLLLLH6sL', data, so)
(sign, version, flags1, flags2, header_size, machine,
 sv, pb, ip, rp, rs, ss, stored, ifp, ifs, pre, unk6, ao) = vals
print('IFS at', hex(so), 'machine', machine, 'startup_script_off', ss)

ptr = so + ss
out = bytearray()
while True:
    clen = struct.unpack_from('>H', data, ptr)[0]
    ptr += 2
    if clen == 0:
        break
    blk, _, _ = lzo1x.decompress_stream(data[ptr:ptr+clen], 0, bytearray())
    out += blk
    ptr += clen
print('decompressed IFS image', len(out))

# Candidate at the established offset: verify ELF, extent, entry point.
OFF = 5025528
assert out[OFF:OFF+4] == b'\x7fELF', 'not ELF at 5025528'
e_type, e_mach = struct.unpack_from('<HH', out, OFF+16)
e_entry, = struct.unpack_from('<I', out, OFF+24)
phoff, = struct.unpack_from('<I', out, OFF+28)
phnum, = struct.unpack_from('<H', out, OFF+44)
print('type', e_type, 'machine', e_mach, 'entry', hex(e_entry), 'phnum', phnum)
ext = 0
for k in range(phnum):
    pt, poff, vaddr, paddr, filesz, memsz, flags, align = struct.unpack_from('<8I', out, OFF + phoff + k*32)
    if pt == 1:
        ext = max(ext, poff + filesz)
        print(' PT_LOAD off', poff, 'vaddr', hex(vaddr), 'filesz', filesz, 'memsz', memsz)
print('exact ELF extent', ext, hex(ext))
# IFS pads the file to a 4096 multiple: 4952064 = 1209*4096
padded = ext + (-ext % 4096)
print('padded size', padded, '(matches 4,952,064: %s)' % (padded == 4952064))
print('padding is zero:', not any(out[OFF+ext:OFF+padded]))

blob = bytes(out[OFF:OFF+ext])
dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CicHighEceUsaRoot.elf')
open(dst, 'wb').write(blob)
print('wrote', dst, len(blob))
print('sha256', hashlib.sha256(blob).hexdigest())
print('sha256(padded %d)' % padded, hashlib.sha256(bytes(out[OFF:OFF+padded])).hexdigest())
print('image offset', OFF, hex(OFF))
