#!/usr/bin/env python3
"""Annotated SH-4 disassembly of an address range inside the HmiMain carve.

HmiMain has no section headers and its code is interleaved with data, so this
script never disassembles the whole file: it slices [start,end) out of the
carve and feeds only that range to the QNX sh4 objdump, then annotates:

  mov.l L,rN ; bsrf rN   -> target = addr+4+mem32(L)   (local fn or PLT stub)
  mov.l L,rN ; jsr  @rN  -> target = mem32(L)
  mova A,r0 / mov.l A,r12 -> GOT base, then mov.l @(r0,r12),rN -> import name
  mov.l L,rN where mem32(L) points into .rodata -> the C string it points at

Requires the `sh4qnx` container (image bmw-cic-sh4-sdk:qnx632) with the file
copied to /work/hm.elf:
    docker cp HmiMain.elf sh4qnx:/work/hm.elf

Usage: python3 dis.py 0x08d1bb84 0x08d1bc60
"""
import re
import struct
import subprocess
import sys

import elf
import reloc

BASE = 0x08040000
CONTAINER = 'sh4qnx'
OBJDUMP = '/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump'

slot2name, stub2name = {}, {}
for i, (slot, name) in enumerate(elf.imports()):
    slot2name[slot] = name
    stub2name[elf.stub_addr(i)] = name

import struct as _st
SLOT2SYM = {}
_o = elf.v2o(elf.d[7][0])
for _i in range(elf.d[8][0] // 12):
    _off, _info, _add = _st.unpack_from('<IIi', elf.data, _o + _i * 12)
    _s = _info >> 8
    if _s:
        SLOT2SYM[_off] = elf.sym(_s)[0]

addr2name = {}
for i, name, value, size, info, shndx in elf.symbols():
    addr2name.setdefault(value, name)


def cstr(va):
    o = elf.v2o(va)
    if o is None:
        return None
    e = elf.data.find(b'\0', o, o + 96)
    if e <= o:
        return None
    b = elf.data[o:e]
    if all(32 <= c < 127 for c in b):
        return b.decode()
    return None


def run(start, end):
    off = elf.v2o(start)
    if off is None:
        sys.exit('start not mapped')
    subprocess.run(['docker', 'exec', CONTAINER, 'sh', '-c',
                    'dd if=/work/hm.elf bs=1 skip=%d count=%d of=/work/range.bin 2>/dev/null'
                    % (off, end - start)], check=True)
    out = subprocess.run(['docker', 'exec', CONTAINER, 'sh', '-c',
                          '%s -D -b binary -m sh4 --adjust-vma=0x%08x /work/range.bin'
                          % (OBJDUMP, start)], capture_output=True, text=True)

    lit, r12, r0, mova_a = {}, None, None, None
    for line in out.stdout.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)$', line)
        if not m:
            continue
        addr = int(m.group(1), 16)
        insn = m.group(3).strip()
        note = ''
        ml = re.match(r'mov\.l\s+0x([0-9a-f]+),r(\d+)', insn)
        if ml:
            laddr, reg = int(ml.group(1), 16), int(ml.group(2))
            val = elf.mem32(laddr)
            lit[reg] = (val, addr)
            if reg == 0:
                r0 = val
            if reg == 12:
                r12 = val
            if val is not None:
                nm = addr2name.get(val)
                s = cstr(val)
                if nm:
                    note += '  ; =%s' % nm
                elif s:
                    note += '  ; str=%r' % s
        mm = re.match(r'mova\s+0x([0-9a-f]+),r0', insn)
        if mm:
            mova_a = int(mm.group(1), 16)
            r0 = mova_a
            v = elf.mem32(mova_a)
            if v is not None:
                r12 = v            # offset; completed by `add r0,r12`
        if insn == 'add\tr0,r12' or insn == 'add r0,r12':
            if mova_a is not None and r12 is not None:
                r12 = (mova_a + r12) & 0xffffffff
        mg = re.match(r'mov\.l\s+@\(r0,r12\),r(\d+)', insn)
        if mg and r12 is not None and r0 is not None:
            slot = (r12 + r0) & 0xffffffff
            nm = slot2name.get(slot) or SLOT2SYM.get(slot)
            note = '  => slot %s' % nm if nm else '  => slot 0x%08x = %08x' % (slot, reloc.val(slot) or 0)
        mb = re.match(r'bsrf\s+r(\d+)', insn)
        if mb:
            v = lit.get(int(mb.group(1)))
            if v and v[0] is not None and v[1] >= addr - 12:
                t = (addr + 4 + v[0]) & 0xffffffff
                note = '  => CALL ' + (stub2name.get(t) or addr2name.get(t) or '0x%08x' % t)
        mj = re.match(r'jsr\s+@r(\d+)', insn)
        if mj:
            v = lit.get(int(mj.group(1)))
            if v and v[0] is not None and v[1] >= addr - 12:
                t = v[0]
                note = '  => CALL ' + (stub2name.get(t) or addr2name.get(t) or '0x%08x' % t)
        mb2 = re.search(r'\b(bra|bsr|bt|bf)\s+(0x[0-9a-f]+)', insn)
        if mb2:
            t = int(mb2.group(2), 16)
            if t in addr2name:
                note += '  => %s' % addr2name[t]
        print('%08x:  %s%s' % (addr, insn, note))


if __name__ == '__main__':
    run(int(sys.argv[1], 0), int(sys.argv[2], 0))
