#!/usr/bin/env python3
"""car/platform/audit_helpers.py -- no car binary of ours may import an SH-4 libgcc helper with a non-standard calling convention.

Why: __sdivsi3_i4, __udivsi3_i4, __movstr*/__movmem*, the SImode shift helpers and friends promise to keep registers intact that an
ordinary call may clobber. Imported from libc they are reached through a PLT stub (r1 clobbered in an executable, r0 in a PIC
library), and the caller's live register is silently destroyed (this broke Doom's sprite scaling). The rule the builds follow:
link libgcc BEFORE libc, so these helpers are linked into the binary and never imported. The 64-bit helpers __udivdi3_i4 /
__divdi3_i4 / __ashldi3 / __lshrdi3 ... are ordinary C functions (standard ABI) and are allowed.

Reads the final (stripped) ELF files directly: .dynsym undefined symbols and their relocation types (JMP_SLOT = through the PLT,
GLOB_DAT = through the GOT). No SDK needed.  Usage: audit_helpers.py [FILE...]  (default: every car binary the builds produce
that exists on disk).  Exit 0 = PASS."""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAR = os.path.dirname(HERE)
NONSTD = re.compile(r'^__(sdivsi3|udivsi3)(_i4i?)?$|^__movstr|^__movmem|^__(ashl|ashr|lshr)si3|^__ashiftrt_|^__shad|^__mulsi3$|'
                    r'^__ic_invalidate$')
R_SH_GLOB_DAT, R_SH_JMP_SLOT = 163, 164
DEFAULT = ['platform/build/' + n for n in ('CicApps.so', 'CicApps-emu.so', 'CicAppsCrash.so', 'CicAppsCrashHook.so', 'cicsup', 'cicprobe')] + \
          ['apps/aa/build/' + n for n in ('naad', 'naad-car', 'naaroute', 'naaroute-car', 'libcicaa-naa.so', 'libcicaa-naa-pipe.so')] + \
          ['apps/doom/build/doom', 'apps/example/build/example', 'apps/status/build/status', 'tools/mirror/build/p_mirror']


def imports(path):
    """-> {name: set of relocation kinds} for every undefined dynamic symbol of an ELF32 little-endian file"""
    data = open(path, 'rb').read()
    if data[:4] != b'\x7fELF' or data[4] != 1 or data[5] != 1:
        raise ValueError('not an ELF32 little-endian file')
    shoff, = struct.unpack_from('<I', data, 0x20)
    shentsize, shnum = struct.unpack_from('<HH', data, 0x2e)
    secs = [struct.unpack_from('<IIIIIIIIII', data, shoff + i * shentsize) for i in range(shnum)]
    dyn = [i for i, s in enumerate(secs) if s[1] == 11]              # SHT_DYNSYM
    if not dyn:
        return {}                                                     # static: imports nothing
    ds = secs[dyn[0]]
    strs = secs[ds[6]]

    def name(off):
        a = strs[4] + off
        return data[a:data.index(b'\0', a)].decode('latin1')
    syms = []
    for k in range(ds[5] // 16):
        st_name, _, _, _, _, shndx = struct.unpack_from('<IIIBBH', data, ds[4] + k * 16)
        syms.append((name(st_name), shndx))
    out = {n: set() for n, sh in syms if n and sh == 0}
    for s in secs:
        if s[1] == 4 and s[6] == dyn[0]:                              # SHT_RELA against .dynsym
            for k in range(s[5] // 12):
                _, info, _ = struct.unpack_from('<IIi', data, s[4] + k * 12)
                n = syms[info >> 8][0] if (info >> 8) < len(syms) else ''
                if n in out:
                    out[n].add({R_SH_JMP_SLOT: 'PLT', R_SH_GLOB_DAT: 'GOT'}.get(info & 0xff, 'rel%d' % (info & 0xff)))
    return out


def audit(paths):
    ok = True
    for p in paths:
        try:
            imp = imports(p)
        except (OSError, ValueError, struct.error) as e:
            print('FAIL %s: %s' % (p, e)); ok = False; continue
        bad = {n: k for n, k in imp.items() if NONSTD.search(n)}
        if bad:
            ok = False
            print('FAIL %s imports non-standard SH-4 helpers (link libgcc before libc): %s' %
                  (os.path.relpath(p, CAR), ', '.join('%s via %s' % (n, '/'.join(sorted(k)) or 'symbol') for n, k in sorted(bad.items()))))
        else:
            print('PASS %s: no non-standard helper imported (%d imports)' % (os.path.relpath(p, CAR), len(imp)))
    return ok


def main(argv):
    files = argv[1:] or [os.path.join(CAR, f) for f in DEFAULT if os.path.isfile(os.path.join(CAR, f))]
    if not files:
        print('FAIL no built car binary found (run the car builds first)'); return 1
    ok = audit(files)
    print('AUDIT %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
