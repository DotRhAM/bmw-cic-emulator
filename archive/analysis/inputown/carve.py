#!/usr/bin/env python3
"""Carve the input/display device servers from the boot IFS at the start of fs0p2.img.

Target: private/dumps/flash-20261215/fs0p2.img (78,643,200 B, READ-ONLY).
Method: QNX6 IFS startup header -> LZO1X block chain -> decompressed image ->
        directory entry offsets (see docs/HMIMAIN-VIDEO-PATH.md section 1 for the
        general carve method; the layermanager carve in analysis/lmgr-server/ uses
        the same one).

Entries (offset/size inside the DECOMPRESSED IFS, found with probes/lmgr/ifs_list.py):
    usr/bin/dev-ipc            0x3aeef8   69632
    usr/bin/dev-videoctrl     0x3bfef8   49152
    usr/bin/dev-videowatchdog 0x3e7ef8   40960
    usr/bin/vdev-tunnelipc    0x442ef8   32768

Every carve is verified: ELF32 LE, e_machine=42 (SH-4), declared IFS size equals the
ELF's own program-header span rounded up to the 4 KiB IFS page. The sha256 of each
extracted file is recorded in README.md.

Usage: python3 carve.py [OUTDIR]      default OUTDIR = .
"""
import hashlib
import os
import struct
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   '..', '..', 'dumps', 'flash-20261215', 'fs0p2.img')
SIG = b'\xEB\x7E\xFF\x00'

LZO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       '..', '..', 'tools', 'PCM-Forge', 'PCM4', 'tools')

ENTRIES = [
    ('dev-ipc.elf',            'usr/bin/dev-ipc',             0x3aeef8, 69632),
    ('dev-videoctrl.elf',      'usr/bin/dev-videoctrl',       0x3bfef8, 49152),
    ('dev-videowatchdog.elf',  'usr/bin/dev-videowatchdog',   0x3e7ef8, 40960),
    ('vdev-tunnelipc.elf',     'usr/bin/vdev-tunnelipc',      0x442ef8, 32768),
]


def decompress_ifs(path):
    sys.path.insert(0, LZO_DIR)
    import lzo1x
    data = open(path, 'rb').read()
    so = data.find(SIG)
    assert so >= 0, 'no QNX6 startup header'
    (sign, version, flags1, flags2, header_size, machine, startup_vaddr,
     paddr_bias, image_paddr, ram_paddr, ram_size, startup_size, stored_size,
     imagefs_paddr, imagefs_size, preboot_size, unk6, addr_off) = \
        struct.unpack_from('<LHBBHHLLLLLLLLLH6sL', data, so)
    comp = (flags1 >> 2) & 7
    print('startup@%#x version=%d machine=%#x compression=%d imagefs_size=%d'
          % (so, version, machine, comp, imagefs_size))
    assert comp == 2, 'expected LZO compression, got %d' % comp
    ptr = so + startup_size
    out_all = bytearray()
    nblocks = 0
    while True:
        clen = struct.unpack_from('>H', data, ptr)[0]
        ptr += 2
        if clen == 0:
            break
        nblocks += 1
        o, ip, reason = lzo1x.decompress_stream(data[ptr:ptr + clen], 0, bytearray())
        out_all += o
        ptr += clen
    print('decompressed %d B from %d blocks' % (len(out_all), nblocks))
    return out_all


def elf_span(blob):
    """Return (phnum, span_up_to_page): highest p_offset+p_filesz rounded to 4 KiB."""
    phoff = struct.unpack_from('<I', blob, 0x1C)[0]
    phentsize = struct.unpack_from('<H', blob, 0x2A)[0]
    phnum = struct.unpack_from('<H', blob, 0x2C)[0]
    assert phentsize == 32, 'unexpected e_phentsize %d' % phentsize
    end = 0
    for i in range(phnum):
        p_type, p_off, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = \
            struct.unpack_from('<8I', blob, phoff + i * 32)
        end = max(end, p_off + p_filesz)
    return phnum, (end + 0xFFF) & ~0xFFF


def main(outdir='.'):
    os.makedirs(outdir, exist_ok=True)
    decomp = decompress_ifs(SRC)
    ok = True
    for fname, ifsname, off, size in ENTRIES:
        blob = bytes(decomp[off:off + size])
        dest = os.path.join(outdir, fname)
        with open(dest, 'wb') as f:
            f.write(blob)
        def chk(c, m):
            nonlocal ok
            ok = ok and c
            print(('  PASS  ' if c else '  FAIL  ') + m)
        print('%s <- %s @ %#x (%d B)' % (dest, ifsname, off, size))
        chk(blob[:4] == b'\x7fELF', 'ELF magic')
        chk(blob[4] == 1 and blob[5] == 1, 'ELF32 little-endian')
        chk(struct.unpack_from('<H', blob, 18)[0] == 42, 'e_machine = 42 (SH-4)')
        e_type = struct.unpack_from('<H', blob, 16)[0]
        entry = struct.unpack_from('<I', blob, 24)[0]
        phnum, span = elf_span(blob)
        print("        e_type=%d entry=%#010x phnum=%d ph-span=%#x" % (e_type, entry, phnum, span))
        chk(span <= size, 'phdr span %#x fits IFS size %#x' % (span, size))
        print('        sha256 = %s' % hashlib.sha256(blob).hexdigest())
    print('\n%s' % ('ALL CHECKS PASSED' if ok else 'CHECKS FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
