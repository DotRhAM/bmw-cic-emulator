#!/usr/bin/env python3
"""pcmap.py SPEC.json IFS A.txt [B.txt] [--top N] [--alt=proc/boot/x.so=/host/x.so] -- rank guest time (executed instructions) by module/function from pcprof
snapshots (B - A when two are given).  Physical keys inside the IFS map to (file, ELF vaddr); functions come from the ELF
symbol tables (.symtab, else .dynsym) of the host copy named in the spec.  Weight = insns * execs (guest instructions)."""
import json, os, struct, sys, subprocess, bisect, collections
ALT = dict(x[6:].split('=', 1) for x in sys.argv[1:] if x.startswith('--alt='))   # --alt=path/in/ifs=host-file
args = [x for x in sys.argv[1:] if not x.startswith('--')]
top = int(sys.argv[sys.argv.index('--top') + 1]) if '--top' in sys.argv else 25
if '--top' in sys.argv: args.remove(str(top))
spec_p, ifs_p = args[0], args[1]; snaps = args[2:]
spec = json.load(open(spec_p)); base_dir = os.path.dirname(os.path.abspath(spec_p))
img = open(ifs_p, 'rb').read(); fs0 = struct.unpack_from('<I', img, 0x20)[0]; assert img[fs0:fs0 + 7] == b'imagefs'; PH0 = 0x08010000 + fs0
# file table parsed from the image's own imagefs directory (S_IFREG dirents: offset, size, path)
src = {f['path']: (f['src'] if os.path.isabs(f['src']) else os.path.join(base_dir, f['src'])) for f in spec['files'] if 'src' in f}
src.update(ALT)
files = []
dir_off = struct.unpack_from('<I', img, fs0 + 16)[0]; hdr_dir = struct.unpack_from('<I', img, fs0 + 12)[0]; p = fs0 + dir_off
while p < fs0 + hdr_dir:
    size, ext, ino, mode = struct.unpack_from('<HHII', img, p)
    if size == 0: break
    if (mode & 0o170000) == 0o100000:
        off, fsz = struct.unpack_from('<II', img, p + 24); n0 = p + 32; name = img[n0:img.index(b'\0', n0)].decode('latin1')
        files.append((PH0 + off, PH0 + off + fsz, name))
    p += size
files.sort(); starts = [f[0] for f in files]
def elf_info(p):
    d = open(p, 'rb').read()
    if d[:4] != b'\x7fELF': return [], []
    phoff, shoff = struct.unpack_from('<II', d, 0x1c); phent, phnum, shent, shnum, shstr = struct.unpack_from('<HHHHH', d, 0x2a)
    loads = []
    for i in range(phnum):
        t, o, va, pa, fsz, msz, fl, al = struct.unpack_from('<8I', d, phoff + i * phent)
        if t == 1: loads.append((o, va, fsz))
    syms = []
    secs = [struct.unpack_from('<10I', d, shoff + i * shent) for i in range(shnum)] if shoff else []
    for want in (2, 11):
        for s in secs:
            if s[1] == want:
                strtab = secs[s[6]]
                for k in range(s[5] // 16):
                    nm, val, sz, info, oth, shn = struct.unpack_from('<IIIBBH', d, s[4] + k * 16)
                    if (info & 15) == 2 and val:
                        n0 = strtab[4] + nm; n1 = d.index(b'\0', n0); syms.append((val & ~1, sz, d[n0:n1].decode('latin1')))
        if syms: break
    if not syms:                                   # stripped section headers: dynamic symbols via PT_DYNAMIC
        def v2o(v):
            for o, va, fsz in loads:
                if va <= v < va + fsz: return o + v - va
        dyn = None
        for i in range(phnum):
            t, o, va, pa, fsz, msz, fl, al = struct.unpack_from('<8I', d, phoff + i * phent)
            if t == 2: dyn = (o, fsz)
        if dyn:
            tags = {}
            for k in range(dyn[1] // 8):
                tg, vv = struct.unpack_from('<iI', d, dyn[0] + k * 8)
                if tg == 0: break
                tags[tg] = vv
            if 6 in tags and 5 in tags and 4 in tags:
                so, st, ho = v2o(tags[6]), v2o(tags[5]), v2o(tags[4])
                nsym = struct.unpack_from('<I', d, ho + 4)[0]
                for k in range(nsym):
                    nm, val, sz, info, oth, shn = struct.unpack_from('<IIIBBH', d, so + k * 16)
                    if (info & 15) == 2 and val and shn:
                        n0 = st + nm; n1 = d.index(b'\0', n0); syms.append((val & ~1, sz, d[n0:n1].decode('latin1')))
    syms.sort(); return loads, syms
cache = {}
def resolve(ph):
    i = bisect.bisect_right(starts, ph) - 1
    if i < 0 or ph >= files[i][1]: return ('?phys', None)
    a, b, name = files[i]; fo = ph - a
    if name not in cache:
        p = src.get(name); cache[name] = elf_info(p) if p and os.path.exists(p) else ([], [])
    loads, syms = cache[name]
    va = None
    for o, v, sz in loads:
        if o <= fo < o + sz: va = v + fo - o
    if va is None or not syms: return (name, None)
    j = bisect.bisect_right([s[0] for s in syms], va) - 1
    if j < 0: return (name, None)
    s = syms[j]
    return (name, s[2] if (s[1] and va < s[0] + s[1]) else '%s+0x%x?' % (s[2], va - s[0]))
CODE = {}
def load(p):
    r = {}
    for l in open(p):
        w = l.split(); k, va, n, c = w[:4]; r[(int(k, 16), int(n))] = (int(va, 16), int(n) * int(c))
        if len(w) > 4 and w[4] != '-': CODE[(int(k, 16), int(n))] = bytes.fromhex(w[4])
    return r
BLOB = None
def by_content(code):
    # find a code-byte pattern in the host copies of the image's files: unique hit -> (file, symbol)
    global BLOB
    if BLOB is None:
        parts, pos = [], 0; BLOB = [b'', []]
        for a0, a1, name in files:
            pth = src.get(name)
            if not pth or not os.path.exists(pth): continue
            d = open(pth, 'rb').read()
            if d[:4] != b'\x7fELF': continue
            BLOB[1].append((pos, pos + len(d), name)); parts.append(d); pos += len(d)
        BLOB[0] = b''.join(parts)
    if len(code) < 8: return None
    i = BLOB[0].find(code)
    if i < 0 or BLOB[0].find(code, i + 1) >= 0: return None
    for a, b, name in BLOB[1]:
        if a <= i < b:
            for fa, fb, fn in files:
                if fn == name: return resolve(fa + i - a)
    return None
A = load(snaps[0]); B = load(snaps[1]) if len(snaps) > 1 else None
if B is not None:
    D = {k: (v[0], v[1] - A.get(k, (0, 0))[1]) for k, v in B.items()}
else: D = A
tot = sum(v[1] for v in D.values()); mods = collections.Counter(); fns = collections.Counter()
thr = tot * 0.0005
for (k, n), (va, w) in D.items():
    if w <= 0: continue
    r = None
    if k >> 63:
        if w >= thr and (k, n) in CODE: r = by_content(CODE[(k, n)])
        m, f = r if r else (('kernel(vaddr)' if va >= 0x80000000 else 'user-nonIFS(vaddr)'), None)
        if r: m = m + ' [RAM copy]'
    else:
        m, f = resolve(k)
        if m == '?phys': m = 'startup/callouts (phys < image)' if k < 0x08010000 else '?phys'
    mods[m] += w; fns[(m, f or '0x%x' % (va & ~0xff))] += w
print('total guest insns %.3g' % tot)
print('%-44s %8s' % ('module', 'share'))
for m, w in mods.most_common(top): print('%-44s %7.2f%% %10.3g' % (m, 100.0 * w / tot, w))
print()
print('%-44s %-36s %8s' % ('module', 'function', 'share'))
for (m, f), w in fns.most_common(top): print('%-44s %-36s %7.2f%%' % (m[-44:], f[:36], 100.0 * w / tot))
