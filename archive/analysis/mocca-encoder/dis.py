#!/usr/bin/env python3
"""dis.py <addr> [len] - race-free annotated SH-4 disasm of CicHighEceUsaRoot.elf.

Same output shape as analysis/cicroot/d.py, but uses a unique temp file per
invocation (the cicroot/d.py hard-codes /tmp/cr_slice.bin and /work/cr_slice.bin,
so two concurrent runs corrupt each other).
"""
import os, re, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E

OBJ = '/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump'
DEC, IMP = {}, {}
for i, n, v, sz, info, sh in E.sym_entries():
    if sh == 0 and v:
        DEC[v] = n
        IMP.setdefault(n, v)
SYMS = {}
for i, n, v, sz, info, sh in E.sym_entries():
    if v and sh != 0:
        SYMS[v] = n


def note(val):
    if val in DEC:
        return '   ; IMPORT %s' % DEC[val]
    if val in SYMS:
        return '   ; sym %s' % SYMS[val]
    if 0x8040000 <= val < 0x8550000:
        s = E.cstr(val, 90)
        if s and all(32 <= ord(c) < 127 for c in s) and len(s) > 2:
            return '   ; "%s"' % s
        if 0x8040000 <= val < 0x84a7444:
            return '   ; text? 0x%x' % val
        return '   ; data'
    return ''


def dis(start, n=0x100):
    lo = E.v2o(start)
    if lo is None:
        raise SystemExit('not in a PT_LOAD: 0x%x' % start)
    fd, path = tempfile.mkstemp(prefix='mocca_enc_', suffix='.bin')
    os.close(fd)
    remote = '/work/%s' % os.path.basename(path)
    try:
        with open(path, 'wb') as f:
            f.write(E.d[lo:lo + n])
        subprocess.run(['docker', 'cp', path, 'sh4qnx:%s' % remote],
                       check=True, stdout=subprocess.DEVNULL)
        r = subprocess.run(['docker', 'exec', 'sh4qnx', OBJ, '-D', '-b', 'binary', '-m', 'sh4',
                            '--adjust-vma=0x%x' % start, remote],
                           capture_output=True, text=True)
        out = r.stdout
        subprocess.run(['docker', 'exec', 'sh4qnx', 'rm', '-f', remote],
                       stdout=subprocess.DEVNULL)
    finally:
        os.unlink(path)

    lines = []
    for line in out.splitlines():
        m = re.search(r'mov\.[lw]\s+0x([0-9a-f]+),r(\d+)\s+!\s+0x([0-9a-f]+)', line)
        if m:
            val = int(m.group(3), 16)
            if val == 0:
                o = E.v2o(int(m.group(1), 16))
                if o is not None:
                    val = struct.unpack_from('<I', E.d, o)[0]
            line += note(val)
        else:
            m = re.search(r'mov\.[lw]\s+0x([0-9a-f]+),r(\d+)\s*$', line)
            if m:
                o = E.v2o(int(m.group(1), 16))
                if o is not None:
                    val = struct.unpack_from('<I', E.d, o)[0]
                    if val:
                        line += note(val)
        lines.append(line)
    return '\n'.join(lines)


if __name__ == '__main__':
    a = int(sys.argv[1], 0)
    n = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x100
    print(dis(a, n))
