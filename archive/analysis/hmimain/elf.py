#!/usr/bin/env python3
"""Minimal section-header-less ELF32 LE SH-4 reader for the HmiMain carve.

HmiMain has e_shoff=0, so everything is read from PT_DYNAMIC:
DT_SYMTAB / DT_STRTAB / DT_HASH / DT_JMPREL(RELA) / DT_PLTGOT.

Usage:
  python3 elf.py syms     > syms.txt          # every dynsym entry
  python3 elf.py exports  > exports.txt       # defined FUNC/OBJ only
  python3 elf.py plt      > pltmap.txt        # index, stub vaddr, import name
  python3 elf.py needed                       # DT_NEEDED
  python3 elf.py dump 0x092284c0 12            # hex words at vaddr

No external dependencies. Reference file: HmiMain.elf (see carve.py).
"""
import struct
import sys

PATH = 'HmiMain.elf'
data = open(PATH, 'rb').read()

e_phoff, = struct.unpack_from('<I', data, 0x1C)
phnum, = struct.unpack_from('<H', data, 0x2A)
PH = [struct.unpack_from('<8I', data, e_phoff + i * 32) for i in range(phnum)]
LOADS = [p for p in PH if p[0] == 1]        # PT_LOAD: type,off,vaddr,paddr,filesz,memsz,flags,align
DYN = [p for p in PH if p[0] == 2][0]


def v2o(va):
    for p in LOADS:
        if p[2] <= va < p[2] + max(p[4], 1):
            return p[1] + (va - p[2])
    return None


def mem32(va):
    o = v2o(va)
    if o is None or o + 4 > len(data):
        return None
    return struct.unpack_from('<I', data, o)[0]


def mem16(va):
    o = v2o(va)
    if o is None or o + 2 > len(data):
        return None
    return struct.unpack_from('<H', data, o)[0]


dynoff, dynsz = DYN[1], DYN[4]
d = {}
for i in range(dynsz // 8):
    t, v = struct.unpack_from('<iI', data, dynoff + i * 8)
    if t == 0:
        break
    d.setdefault(t, []).append(v)

STRTAB = v2o(d[5][0])
SYMTAB = v2o(d[6][0])
HASH = v2o(d[4][0])
NSYM = struct.unpack_from('<I', data, HASH + 4)[0]
JMPREL, PLTRELSZ = v2o(d[23][0]), d[2][0]
PLTGOT = d[3][0]


def s_at(off):
    e = data.find(b'\0', off)
    return data[off:e].decode('latin-1')


def sym(i):
    nameoff, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', data, SYMTAB + i * 16)
    return s_at(STRTAB + nameoff) if nameoff else '', value, size, info, shndx


def typeof(info):
    t = info & 0xF
    return {0: 'NOTYPE', 1: 'OBJ', 2: 'FUNC', 3: 'SECT', 4: 'FILE'}.get(t, str(t))


def symbols():
    for i in range(1, NSYM):
        yield i, *sym(i)


def imports():
    """JMPREL R_SH_JMP_SLOT -> (slot vaddr, symbol name)."""
    out = []
    for i in range(PLTRELSZ // 12):
        off, info, addend = struct.unpack_from('<IIi', data, JMPREL + i * 12)
        idx = info >> 8
        out.append((off, sym(idx)[0]))
    return out




PLT_BASE = 0x81f0ee8      # first stub; entry i at PLT_BASE + i*0x1c (HMIMAIN-VIDEO-PATH §2.1)


def stub_addr(i):
    return PLT_BASE + i * 0x1c


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'syms'
    if cmd == 'syms':
        for i, name, value, size, info, shndx in symbols():
            print('  0x%08x %-5s %s' % (value, typeof(info), name))
    elif cmd == 'exports':
        for i, name, value, size, info, shndx in symbols():
            if shndx != 0:
                print('  0x%08x %-5s %-6d %s' % (value, typeof(info), size, name))
    elif cmd == 'plt':
        print('# DT_PLTGOT=%#x  DT_JMPREL=%#x  DT_PLTRELSZ=%d  stub_i = 0x81f0ee8+i*0x1c'
              % (PLTGOT, JMPREL, PLTRELSZ))
        for i, (slot, name) in enumerate(imports()):
            print('%3d  stub 0x%08x  slot 0x%08x  %s' % (i, stub_addr(i), slot, name))
    elif cmd == 'needed':
        for off in d.get(1, []):
            print('NEEDED:', s_at(STRTAB + off))
    elif cmd == 'dump':
        va = int(sys.argv[2], 0)
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 8
        for j in range(n):
            a = va + j * 4
            w = mem32(a)
            nm = ''
            for i, name, value, size, info, shndx in symbols():
                if value == w:
                    nm = name
                    break
            print('  %#010x  %08x  %s' % (a, w, nm))
    else:
        sys.exit('unknown cmd ' + cmd)
