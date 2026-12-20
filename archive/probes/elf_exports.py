#!/usr/bin/env python3
"""Dump the dynamic symbol table of a QNX/SH4 ELF32 object.

The unit's libraries are often shipped with **stripped section headers**
(e_shoff == 0), so `readelf -s` / `nm -D` cannot be used.  Everything needed
still lives in PT_DYNAMIC: DT_SYMTAB, DT_STRTAB, DT_HASH.  This walks those
directly, which is how the layermanager client API was recovered.

Usage:
    ./elf_exports.py FILE                # list exported symbols
    ./elf_exports.py FILE --grep PATTERN  # filter by regex
    ./elf_exports.py FILE --strings       # printable strings (min length 4)
    ./elf_exports.py FILE --needed        # DT_NEEDED / DT_SONAME

Read-only.  Never writes to the file.
"""
import re
import struct
import sys

DT_NAMES = {
    1: "NEEDED", 4: "HASH", 5: "STRTAB", 6: "SYMTAB", 10: "STRSZ",
    11: "SYMENT", 14: "SONAME", 0x6FFFFFFB: "FLAGS_1",
}


def load(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) < 52 or data[:4] != b"\x7fELF":
        raise SystemExit(f"{path}: not an ELF file")
    if data[4] != 1:
        raise SystemExit(f"{path}: not ELF32")
    return data


def segments(data):
    phoff = struct.unpack_from("<I", data, 0x1C)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 0x2A)
    out = []
    for i in range(phnum):
        off = phoff + i * phentsize
        p_type, p_offset, p_vaddr, _paddr, p_filesz, _memsz, _flags, _align = \
            struct.unpack_from("<8I", data, off)
        out.append((p_type, p_offset, p_vaddr, p_filesz))
    return out


def vaddr_map(data):
    """Return a vaddr -> file-offset mapping built from PT_LOAD segments."""
    loads = [(off, va, sz) for (t, off, va, sz) in segments(data) if t == 1]

    def to_off(vaddr):
        for off, va, sz in loads:
            if va <= vaddr < va + max(sz, 1):
                return off + (vaddr - va)
        return None

    return to_off, loads


def dynamic(data):
    to_off, _ = vaddr_map(data)
    for (t, off, _va, sz) in segments(data):
        if t != 2:
            continue
        dyn = {}
        for i in range(sz // 8):
            tag, val = struct.unpack_from("<iI", data, off + i * 8)
            if tag == 0:
                break
            dyn.setdefault(tag, []).append(val)
        return dyn, to_off
    raise SystemExit("no PT_DYNAMIC segment")


def cstr(data, off):
    end = data.find(b"\0", off)
    if end < 0:
        end = len(data)
    return data[off:end].decode("latin-1")


def symbols(data, dyn, to_off):
    strtab = to_off(dyn[5][0])
    symtab = to_off(dyn[6][0])
    syment = dyn.get(11, [16])[0]
    hashv = dyn.get(4, [None])[0]
    if hashv is None:
        return []
    nchain = struct.unpack_from("<I", data, to_off(hashv) + 4)[0]
    out = []
    for i in range(nchain):
        ent = symtab + i * syment
        st_name, st_value, st_size, st_info, _st_other, st_shndx = \
            struct.unpack_from("<IIIBBH", data, ent)
        if st_name == 0:
            continue
        out.append({
            "name": cstr(data, strtab + st_name),
            "value": st_value,
            "size": st_size,
            "bind": st_info >> 4,
            "type": st_info & 0xF,
            "shndx": st_shndx,
        })
    return out


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = argv[1]
    data = load(path)
    dyn, to_off = dynamic(data)

    if "--needed" in argv:
        strtab = to_off(dyn[5][0])
        soname = dyn.get(14, [None])[0]
        print(f"SONAME: {cstr(data, strtab + soname) if soname is not None else '(none)'}")
        for n in dyn.get(1, []):
            print(f"NEEDED: {cstr(data, strtab + n)}")
        return 0

    if "--strings" in argv:
        pattern = None
        if "--grep" in argv:
            pattern = re.compile(argv[argv.index("--grep") + 1], re.I)
        hits = 0
        for m in re.finditer(rb"[\x20-\x7e]{4,}", data):
            s = m.group().decode("latin-1")
            if pattern is None or pattern.search(s):
                heads = data[max(0, m.start() - 8):m.start()]
                refs = struct.unpack("<2I", heads.ljust(8, b"\0")) if len(heads) >= 8 else (0, 0)
                tag = "  [%08x]" % refs[1] if refs[1] else ""
                print(f"{m.start():8d}  {s}{tag}")
                hits += 1
        print(f"-- {hits} string(s)", file=sys.stderr)
        return 0

    syms = symbols(data, dyn, to_off)
    pattern = None
    if "--grep" in argv:
        pattern = re.compile(argv[argv.index("--grep") + 1], re.I)
    shown = [s for s in syms if pattern is None or pattern.search(s["name"])]
    print(f"{path}: {len(syms)} named symbols, {len(shown)} shown")
    for s in sorted(shown, key=lambda x: x["name"]):
        kind = {1: "OBJ ", 2: "FUNC", 3: "SECT"}.get(s["type"], f"t{s['type']}")
        und = " UND" if s["shndx"] == 0 else ""
        print(f"  0x{s['value']:08x} {kind}{und}  {s['name']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
