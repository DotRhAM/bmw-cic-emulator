#!/usr/bin/env python3
"""List IFS entries (name, offset, size, mode) from a QNX6 IFS image using the
pure-python LZO1X decompressor from PCM4/tools/lzo1x.py."""
import sys, struct, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools', 'PCM-Forge', 'PCM4', 'tools'))
import lzo1x

img = sys.argv[1]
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

# image header: <7sBLLL4LLL40sL
(sig, iflags, image_size, hdr_dir_size, dir_offset, b1,b2,b3,b4, script_ino,
 chain_paddr, spare, mountflags) = struct.unpack_from('<7sBLLL4LLL40sL', decomp, 0)
print(f"image sig={sig!r} dir_offset={dir_offset:#x} hdr_dir_size={hdr_dir_size:#x} image_size={image_size}")

# dir entries: <HHLLLLL size,extattr,ino,mode,gid,uid,mtime
FILE, DIR, SYMLINK, DEVICE = 0x8000, 0x4000, 0xA000, 0x6000
entries = []
ptr = dir_offset
while True:
    size, extattr, ino, mode, gid, uid, mtime = struct.unpack_from('<HHLLLLL', decomp, ptr)
    if size == 0:
        break
    nxt = ptr + struct.calcsize('<HHLLLLL')
    typ = mode & 0xF000
    if typ == DIR:
        e = decomp.index(b'\0', nxt)
        name = decomp[nxt:e].decode('latin1')
        entries.append(('DIR', name, 0, 0, mode & 0xFFF))
    elif typ == FILE:
        off, sz = struct.unpack_from('<LL', decomp, nxt)
        nxt += 8
        e = decomp.index(b'\0', nxt)
        name = decomp[nxt:e].decode('latin1')
        entries.append(('FILE', name, off, sz, mode & 0xFFF))
    elif typ == SYMLINK:
        so2, ss = struct.unpack_from('<HH', decomp, nxt)
        nxt += 4
        src = decomp[nxt:nxt+so2].rstrip(b'\0').decode('latin1')
        dst = decomp[nxt+so2+1:nxt+so2+1+ss].rstrip(b'\0').decode('latin1')
        entries.append(('LINK', src, 0, 0, dst))
    else:
        e = decomp.index(b'\0', nxt)
        name = decomp[nxt:e].decode('latin1')
        entries.append(('OTHER', name, 0, 0, mode & 0xFFF))
    ptr += size

print(f"total entries: {len(entries)}")
out_tsv = os.environ.get('OUT_TSV')
if out_tsv:
    with open(out_tsv, 'w') as f:
        for t, name, off, sz, extra in entries:
            f.write(f"{t}\t{name}\t{off}\t{sz}\t{extra}\n")

# print ELF files
for t, name, off, sz, extra in entries:
    if t == 'FILE' and sz >= 52 and decomp[off:off+4] == b'\x7fELF':
        ident = decomp[off:off+16]
        e_type = struct.unpack_from('<H', decomp, off+16)[0]
        e_mach = struct.unpack_from('<H', decomp, off+18)[0]
        e_flags = struct.unpack_from('<I', decomp, off+36)[0]
        print(f"ELF {name:45s} off={off:#08x} size={sz:7d} type={e_type} mach={e_mach} flags={e_flags:#x}")
