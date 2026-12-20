#!/usr/bin/env python3
"""d <addr> [len] - annotated SH-4 disasm of CicHighEceUsaRoot.elf.
Annotates: literal-pool loads (code ptr / import / string / data), jsr/bsrf targets,
and pool-stored pointers."""
import re, struct, subprocess, sys, os
import elf as E

OBJ = '/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump'
SB = os.path.dirname(os.path.abspath(__file__))
DEC, IMP = {}, {}
for i, n, v, sz, info, sh in E.sym_entries():
    if sh == 0 and v:
        DEC[v] = n            # import name at PLT stub vaddr
        IMP.setdefault(n, v)
SYMS = {}
for i, n, v, sz, info, sh in E.sym_entries():
    if v and sh != 0:
        SYMS[v] = n

def note(val, depth=0):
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

def run(start, n):
    lo = E.v2o(start)
    if lo is None:
        raise SystemExit('not in a PT_LOAD: 0x%x' % start)
    open('/tmp/cr_slice.bin', 'wb').write(E.d[lo:lo+n])
    subprocess.run(['docker', 'cp', '/tmp/cr_slice.bin', 'sh4qnx:/work/cr_slice.bin'],
                   check=True, stdout=subprocess.DEVNULL)
    r = subprocess.run(['docker', 'exec', 'sh4qnx', OBJ, '-D', '-b', 'binary', '-m', 'sh4',
                        '--adjust-vma=0x%x' % start, '/work/cr_slice.bin'],
                       capture_output=True, text=True)
    return r.stdout

def dis(start, n=0x100):
    out = []
    for line in run(start & ~3, n).splitlines():
        m = re.search(r'mov\.[lw]\s+0x([0-9a-f]+),r(\d+)\s+!\s+0x([0-9a-f]+)', line)
        if m:
            val = int(m.group(3), 16)
            if val == 0:
                # pool may hold a real 0; show raw too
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
        # jsr @rN -> resolve pool
        m = re.search(r'(jsr|bsrf)\s+@?r(\d+)', line)
        if m:
            pass
        out.append(line)
    return '\n'.join(out)

if __name__ == '__main__':
    a = int(sys.argv[1], 0)
    n = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x100
    print(dis(a, n))
