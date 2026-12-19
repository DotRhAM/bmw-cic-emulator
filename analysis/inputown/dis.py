#!/usr/bin/env python3
"""Annotated SH-4 disassembly of a carved device driver (dev-ipc, dev-videoctrl, ...).

The QNX objdump refuses these ELFs (their e_flags are QNX 6.3 flavoured), so the
whole PT_LOAD[0] is sliced out and disassembled as a raw SH-4 binary with
`--adjust-vma`. `bsrf`/`jsr` targets that land on a PLT stub are resolved to the
import name; `mov.l` literals that point into .rodata are resolved to the string.

Usage:
    python3 dis.py <elf> <start_va> <end_va>
    python3 dis.py <elf> all                # whole file, default per-PT_LOAD

Requires the `sh4qnx` container with /work/<name> copied in (see README.md).
"""
import re
import struct
import subprocess
import sys

from elf import Elf

CONTAINER = 'sh4qnx'
OBJDUMP = '/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump'


def build_maps(e):
    # PLT stub addresses: the JMPREL sym values are the stub VAs, 12 bytes apart from
    # the lowest one (verified against every JMPREL entry; see README.md).
    jmprel = e.v2o(e.tags[23][0])
    syms = e.symbols()
    stubs = {}
    for i in range(e.tags[2][0] // 12):
        _o, info, _a = struct.unpack_from('<IIi', e.data, jmprel + i * 12)
        sv = syms[info >> 8][0]
        if sv:
            stubs[sv] = syms[info >> 8][5]
    got = {}
    for i in range(e.nsyms):
        v, sz, info, oth, shn, nm = syms[i]
        if info & 0xF == 2 and e.v2o(v) is not None and nm and shn == 0:
            pass
    # address -> defined name (only `main` and a handful exist)
    names = {}
    for v, sz, info, oth, shn, nm in syms:
        if nm and shn != 0:
            names.setdefault(v, nm)
            if v:
                for k in range(0, 12, 4):
                    stubs.setdefault(v + k, nm)
    return stubs, names


def cstr(e, va):
    o = e.v2o(va)
    if o is None:
        return None
    end = e.data.find(b'\0', o, o + 120)
    if end <= o:
        return None
    b = e.data[o:end]
    if len(b) >= 4 and all(32 <= c < 127 for c in b):
        return b.decode()
    return None


def main(argv):
    path = argv[0]
    e = Elf(path)
    stubs, names = build_maps(e)
    loads = [(p[1], p[2], p[4]) for p in e.loads]

    if argv[1] == 'all':
        ranges = [(va, va + fs) for off, va, fs in loads if fs]
    else:
        s, t = int(argv[1], 0), int(argv[2], 0)
        ranges = [(s, t)]

    for start, end in ranges:
        off = e.v2o(start)
        subprocess.run(['docker', 'cp', path, CONTAINER + ':/work/drv.elf'], check=True)
        out = subprocess.run(
            ['docker', 'exec', CONTAINER, 'sh', '-c',
             'dd if=/work/drv.elf bs=1 skip=%d count=%d 2>/dev/null > /work/range.bin && '
             '%s -D -b binary -m sh4 --adjust-vma=0x%08x /work/range.bin'
             % (off, end - start, OBJDUMP, start)],
            capture_output=True, text=True)
        lit, last_r12 = {}, None
        for line in out.stdout.splitlines():
            m = re.match(r'\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)$', line)
            if not m:
                continue
            addr, insn = int(m.group(1), 16), m.group(3).strip()
            note = ''
            ml = re.match(r'mov\.l\s+0x([0-9a-f]+),r(\d+)', insn)
            if ml:
                la, reg = int(ml.group(1), 16), int(ml.group(2))
                o = e.v2o(la)
                val = struct.unpack_from('<I', e.data, o)[0] if o is not None else None
                lit[reg] = (val, addr)
                if val is not None:
                    nm = names.get(val) or stubs.get(val)
                    s = cstr(e, val)
                    if nm:
                        note = '  ; =%s' % nm
                    elif s:
                        note = '  ; str=%r' % s
            mb = re.match(r'bsrf\s+r(\d+)', insn)
            if mb:
                v = lit.get(int(mb.group(1)))
                if v and v[0] is not None and v[1] >= addr - 12:
                    t = (addr + 4 + v[0]) & 0xffffffff
                    note = '  => CALL ' + (stubs.get(t) or names.get(t) or '0x%08x' % t)
            mj = re.match(r'jsr\s+@r(\d+)', insn)
            if mj:
                v = lit.get(int(mj.group(1)))
                if v and v[0] is not None and v[1] >= addr - 12:
                    t = v[0]
                    note = '  => CALL ' + (stubs.get(t) or names.get(t) or '0x%08x' % t)
            mb2 = re.search(r'\b(bra|bsr|bt|bf)\s+(0x[0-9a-f]+)', insn)
            if mb2:
                t = int(mb2.group(2), 16)
                if t in stubs or t in names:
                    note += '  => ' + (names.get(t) or stubs.get(t))
            print('%08x:  %s%s' % (addr, insn, note))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
