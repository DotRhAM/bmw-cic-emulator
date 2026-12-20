#!/usr/bin/env python3
"""Coding generator for m4v experiments.  Reads HmiMain's OWN static coding-feature table (1985 descriptors, 630 features; 36-byte records
{featname*, (off<<16)|blockidx, off, (value<<8)|mask, id, valuealias*, 0,0,0}; blockidx 0x3000 HMI, 0x3001 ExBox, 0x3002 Audio_System,
0x3003 Telefon_Telematik_Online, 0x3004 System_Adjustment, 0x3005 APIX) from the car's HmiMain (firmware/local/<profile>/carfs/hmi/HmiMain) and builds Cod_Master files.
NOT car data: every value other than BAUREIHE=F13 / PRODUKTLINIE=l6_w is an experiment.
usage: mkcoding_v.py OUTDIR [--active] [--set FEATURE=alias_suffix ...] [--clear FEATURE ...] [--list]
  --active  every 2-valued feature whose alias is not 'nicht_aktiv'... set to its active alias (the one that is not 'nicht_aktiv')
  --set F=suffix   set feature F to alias va_F_suffix (or 'va_F' when suffix is '-')"""
import os, struct, sys, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../emulator')); import paths
ELF = os.path.join(paths.CARFS, 'hmi/HmiMain')
d = open(ELF, 'rb').read()
phoff, = struct.unpack_from('<I', d, 0x1c); n, = struct.unpack_from('<H', d, 0x2a)
LO = [p for p in (struct.unpack_from('<8I', d, phoff + i * 32) for i in range(n)) if p[0] == 1]
def v2o(v):
    for t, o, va, pa, fs, ms, fl, al in LO:
        if va <= v < va + fs: return o + v - va
def cstr(v):
    o = v2o(v)
    if o is None: return None
    return d[o:d.index(b'\0', o)].decode('latin1')
def ent(a): return struct.unpack_from('<9I', d, v2o(a))
def ok(w): return 0x9000000 < w[0] < 0x9300000 and 0x9000000 < w[5] < 0x9300000 and cstr(w[0]) and cstr(w[5]) and cstr(w[5]).startswith('va_')
START = 0x91bca70; END = 0x91ce194
BLK = {0x3000: 'HMI', 0x3001: 'ExBox', 0x3002: 'Audio_System', 0x3003: 'Telefon_Telematik_Online', 0x3004: 'System_Adjustment', 0x3005: 'APIX'}
SIZES = {'APIX': 100, 'APIX_CID': 100, 'Audio_System': 120, 'CAF_ID': 8, 'ExBox': 120, 'HMI': 120, 'System_Adjustment': 100, 'Telefon_Telematik_Online': 80}
feats = collections.OrderedDict()
for a in range(START, END, 36):
    w = ent(a)
    if not ok(w): continue
    blk = BLK.get(w[1] & 0xffff); name = cstr(w[0]); off = w[1] >> 16; val = (w[3] >> 8) & 0xff; mask = w[3] & 0xff  # off = first byte, as HmiMain reads it (coding-review G3)
    alias = cstr(w[5])[len('va_' + name):].lstrip('_') or '-'
    feats.setdefault((blk, name, off, mask), []).append((val, alias, w[4]))
def build(args):
    files = {k: bytearray(v) for k, v in SIZES.items()}
    def ctz(m):
        n = 0
        while m and not m & 1: m >>= 1; n += 1
        return n
    # HmiMain compares (byte & mask) >> ctz(mask) with the value (0x08907e14, coding-review G1)
    def setv(blk, off, mask, val): files[blk][off] = (files[blk][off] & ~mask & 255) | ((val << ctz(mask)) & mask)
    def put(key, val): setv(key[0], key[2], key[3], val)
    byname = {k[1]: k for k in feats}
    # baseline = the m4 synthetic coding
    setv('System_Adjustment', 7, 0xff, 0x0d); setv('System_Adjustment', 9, 0x07, 1)
    if '--active' in args:
        for k, vals in feats.items():
            if k[0] is None or k[1] in ('BAUREIHE', 'PRODUKTLINIE'): continue
            if len(vals) == 2:
                act = [v for v in vals if v[1] != 'nicht_aktiv']
                if len(act) == 1 and any(v[1] == 'nicht_aktiv' for v in vals): put(k, act[0][0])
    i = 0
    while i < len(args):
        if args[i] == '--set':
            f, _, sfx = args[i + 1].partition('='); k = byname[f]
            v = [v for v in feats[k] if v[1] == sfx or (sfx == '-' and v[1] == '-')]
            if not v: sys.exit('no alias %s for %s: %s' % (sfx, f, [x[1] for x in feats[k]]))
            put(k, v[0][0]); i += 2
        elif args[i] == '--clear':
            k = byname[args[i + 1]]; put(k, 0); i += 2
        else: i += 1
    return files
if __name__ == '__main__':
    a = sys.argv[1:]
    if '--list' in a:
        for k, v in feats.items(): print(k[0], k[2], hex(k[3]), k[1], [(hex(x[0]), x[1]) for x in v])
        sys.exit(0)
    out = a[0]; os.makedirs(out, exist_ok=True)
    files = build(a[1:])
    for k, v in files.items(): open(os.path.join(out, k), 'wb').write(bytes(v))
    print('wrote', sorted(files), 'to', out)
