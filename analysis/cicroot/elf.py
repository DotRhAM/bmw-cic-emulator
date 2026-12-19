#!/usr/bin/env python3
"""ELF helpers for CicHighEceUsaRoot.elf (section-header-less SH4 ELF)."""
import struct, sys, os
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'CicHighEceUsaRoot.elf')
d = open(P, 'rb').read()

e_phoff, = struct.unpack_from('<I', d, 0x1C)
e_phnum, = struct.unpack_from('<H', d, 0x2A)
ph = [struct.unpack_from('<8I', d, e_phoff + i*32) for i in range(e_phnum)]
LOADS = [(p[2], p[1], p[4]) for p in ph if p[0] == 1]      # vaddr, off, filesz
DYNSEG = [p for p in ph if p[0] == 2][0]

dyn = {}
for i in range(DYNSEG[4] // 8):
    t, v = struct.unpack_from('<iI', d, DYNSEG[1] + i*8)
    if t == 0:
        break
    dyn.setdefault(t, []).append(v)

def v2o(va):
    for base, off, fsz in LOADS:
        if base <= va < base + fsz:
            return off + (va - base)
    return None

def o2v(o):
    for base, off, fsz in LOADS:
        if off <= o < off + fsz:
            return base + (o - off)
    return None

def u32(va):
    o = v2o(va)
    return None if o is None or o + 4 > len(d) else struct.unpack_from('<I', d, o)[0]

def u16(va):
    o = v2o(va)
    return None if o is None or o + 2 > len(d) else struct.unpack_from('<H', d, o)[0]

def cstr(va, lim=256):
    o = v2o(va)
    if o is None:
        return None
    e = d.find(b'\0', o, o+lim)
    if e < 0:
        return None
    return d[o:e].decode('latin-1')

# dynamic symbol tables
SYMTAB = {v2o(v): n for v, n in []}
strtab_off = v2o(dyn[5][0])
symtab_off = v2o(dyn[6][0])
syment = dyn[11][0] if 11 in dyn else 16

def symname(idx):
    n = struct.unpack_from('<I', d, symtab_off + idx*syment)[0]
    if n == 0:
        return '?'
    e = d.find(b'\0', strtab_off + n)
    return d[strtab_off+n:e].decode('latin-1')

def sym_entries():
    """yield (index, name, value, size, info, shndx) for .dynsym"""
    nhash = dyn.get(4)
    count = None
    if 4 in dyn:
        o = v2o(dyn[4][0])
        nbucket, nchain = struct.unpack_from('<II', d, o)
        count = nchain
    for i in range(count or 4096):
        name, value, size, info, other, shndx = struct.unpack_from('<IIIIHH', d, symtab_off + i*syment)
        if name == 0 and value == 0:
            continue
        yield i, symname(i), value, size, info, shndx

# JMPREL (PLT)
jmprel = v2o(dyn[23][0]) if 23 in dyn else None
pltrelsz = dyn[2][0] if 2 in dyn else 0
SLOT = {}
if jmprel:
    for i in range(pltrelsz // 12):
        off, info, add = struct.unpack_from('<III', d, jmprel + i*12)
        SLOT[off] = symname(info >> 8)

if __name__ == '__main__':
    print('LOADS', [(hex(b), hex(o), s) for b, o, s in LOADS])
    print('dyn tags', sorted(dyn))
    print('dynsym entries', len(list(sym_entries())))
    print('jmprel slots', len(SLOT))
    want = [s for s in sys.argv[1:]]
    for i, n, v, sz, info, sh in sym_entries():
        if any(w in n for w in want):
            print(i, n, hex(v), sz)
