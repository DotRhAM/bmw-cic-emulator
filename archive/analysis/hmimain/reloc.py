#!/usr/bin/env python3
"""Relocation-resolved memory reads for the HmiMain carve.

The image carries 19,558 entries in DT_RELA (`0x81b670c`, size `0x394c8`):
  * type 163, 19,540 of them with a *defined* dynsym -> the loader writes that symbol's address
  * type 163, 9 with an *undefined* symbol (imports) -> resolved by the dynamic linker, not offline
  * type 162, 9 entries (`errno`, `_Tolytab`, `_Ctype`) -> writes the symbol address too
The file itself still contains 0 in those GOT slots, so anything that reads a GOT slot, vtable
pointer or function-pointer literal must consult this map first.

  val(addr)  -> symbol address for a relocated word, else the word in the file
  relocs()   -> (addr, value_or_None) for every relocated word
"""
import struct

import elf

_rel = {}


def _load():
    o = elf.v2o(elf.d[7][0])
    sz = elf.d[8][0]
    for i in range(sz // 12):
        off, info, _add = struct.unpack_from('<IIi', elf.data, o + i * 12)
        s = info >> 8
        name, value, size, info2, shndx = elf.sym(s)
        _rel[off] = value if shndx != 0 else None   # None = import, resolved at load time


_load()


def val(addr):
    if addr in _rel:
        return _rel[addr]
    return elf.mem32(addr)


def relocs():
    return sorted(_rel.items())


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        for a in sys.argv[1:]:
            v = val(int(a, 0))
            print('%08x -> %s' % (int(a, 0), 'import' if v is None else '%08x' % v))
    else:
        print('%d relocated words (%d unresolved imports)'
              % (len(_rel), sum(1 for v in _rel.values() if v is None)))
