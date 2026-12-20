#!/usr/bin/env python3
"""Section-header-less reader for the SH-4 QNX 6.3 device drivers carved from fs0p2.img.

Two jobs:
  syms  <elf>             every .dynsym entry: value, size, type, bind, name
  plt   <elf>             one row per JMPREL (R_SH_JMP_SLOT): name, GOT slot, PLT stub VA
  dump  <elf> <va> <n>    hex words at a virtual address

The drivers are stripped of section headers (only QNX_info + .shstrtab survive), and
the QNX objdump rejects their e_flags, so all ELF reading is done here and all
disassembly goes through `objdump -D -b binary -m sh4` on a raw slice.

Usage: python3 elf.py <cmd> <elf> [args]
"""
import struct
import sys


class Elf:
    def __init__(self, path):
        self.data = data = open(path, 'rb').read()
        self.phoff = struct.unpack_from('<I', data, 0x1C)[0]
        self.phnum = struct.unpack_from('<H', data, 0x2C)[0]
        self.entry = struct.unpack_from('<I', data, 0x18)[0]
        self.ph = [struct.unpack_from('<8I', data, self.phoff + i * 32)
                   for i in range(self.phnum)]
        self.loads = [p for p in self.ph if p[0] == 1]
        self.base = min(p[2] for p in self.loads) if self.loads else 0
        self.dyn = [p for p in self.ph if p[0] == 2][0]
        self.tags = {}
        for i in range(self.dyn[4] // 8):
            t, v = struct.unpack_from('<iI', data, self.dyn[1] + i * 8)
            if t == 0:
                break
            self.tags.setdefault(t, []).append(v)

    def v2o(self, va):
        for p in self.loads:
            if p[2] <= va < p[2] + max(p[4], 1):
                return p[1] + (va - p[2])
        return None

    def cstr(self, off):
        e = self.data.index(b'\0', off)
        return self.data[off:e].decode('latin1')

    @property
    def strtab(self):
        return self.v2o(self.tags[5][0])

    @property
    def symtab(self):
        return self.v2o(self.tags[6][0])

    @property
    def nsyms(self):
        h = self.v2o(self.tags[4][0])
        return struct.unpack_from('<I', self.data, h + 4)[0]

    def symbols(self):
        out = []
        for i in range(self.nsyms):
            name, value, size, info, other, shndx = \
                struct.unpack_from('<IIIBBH', self.data, self.symtab + i * 16)
            out.append((value, size, info & 0xF, info >> 4, shndx, self.cstr(self.strtab + name)))
        return out

    def needed(self):
        return [self.cstr(self.strtab + o) for o in self.tags.get(1, [])]


def main(argv):
    cmd, path = argv[0], argv[1]
    e = Elf(path)
    if cmd == 'syms':
        print('# %s entry=%#x base=%#x nsyms=%d' % (path, e.entry, e.base, e.nsyms))
        print('# value    size     typ bind shndx name')
        for value, size, typ, bind, shndx, name in e.symbols():
            t = {0: 'NOTYPE', 1: 'OBJ', 2: 'FUNC', 3: 'SECT'}.get(typ, str(typ))
            b = {0: 'LOCAL', 1: 'GLOBAL', 2: 'WEAK'}.get(bind, str(bind))
            print('%08x %8d %-6s %-6s %5d %s' % (value, size, t, b, shndx, name))
    elif cmd == 'plt':
        jmprel, jmprelsz = e.v2o(e.tags[23][0]), e.tags[2][0]
        got = e.tags[3][0]
        syms = e.symbols()
        print('# idx  got_slot   sym_value  name')
        for i in range(jmprelsz // 12):
            r_off, r_info, r_add = struct.unpack_from('<IIi', e.data, jmprel + i * 12)
            sym = r_info >> 8
            name = syms[sym][5]
            print('%3d  %08x  %08x   %s' % (i, got + r_off, syms[sym][0], name))
    elif cmd == 'dump':
        va, n = int(argv[2], 0), int(argv[3], 0)
        o = e.v2o(va)
        for i in range(n):
            print('%08x  %08x' % (va + i * 4,
                                  struct.unpack_from('<I', e.data, o + i * 4)[0]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
