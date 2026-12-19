#!/usr/bin/env python3
"""Emit the full 47-row fingerprint record for the F13 carve, using profile.out's chosen map."""
import re, sys, importlib.util
from pathlib import Path
TP = Path("/Users/isaacrivas10/Personal/bmw/third_party/bmw-cic-androidauto/tools/hmi_profile.py")
spec = importlib.util.spec_from_file_location("hp", TP); hp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hp)
img = hp.Image(Path("/Users/isaacrivas10/Personal/bmw/analysis/hmimain/HmiMain.elf").read_bytes())
sigs, _ = hp.plugin_inputs()
out = Path(sys.argv[1]).read_text()
XL = {int(a,16): int(b,16) for a,b in re.findall(r"\{0x([0-9a-f]+)UL, 0x([0-9a-f]+)UL\}", out)}
hdr_f = (Path("/Users/isaacrivas10/Personal/bmw/third_party/bmw-cic-androidauto/src/plugin/iba_firmware.h").read_text())
mar_f = (Path("/Users/isaacrivas10/Personal/bmw/third_party/bmw-cic-androidauto/src/plugin/iba_marshal.h").read_text())
def src_of(a):
    pat = "0x%07xUL" % a if a >= 0x09000000 else "0x%07xUL" % a
    return "anchor" if ("0x%xUL" % a) in hdr_f.replace("UL,{","UL,{") else "marshal"
def in_hdr(a):
    return re.search(r"\{0x%xUL" % a, hdr_f) is not None
rows = []
for a in sorted(sigs):
    mask = hp.literal_mask(a, sigs[a])
    h = hp.find_all(img, sigs[a], mask)
    n = XL.get(a)
    d = (n - a) if n is not None else None
    nb = img.d[img.off(n):img.off(n)+32] if n is not None else b""
    verb = (nb == sigs[a])
    litonly = (not verb) and all(not mask[j] for j in range(32) if nb[j] != sigs[a][j])
    rows.append((a, "anchor" if in_hdr(a) else "marshal", len(h), n, d, verb, litonly))
print("# fingerprint addr | table     | hits in image | chosen  | delta  | bytes verbatim | only literal words differ")
for a, t, h, n, d, v, l in rows:
    print("%#010x | %-7s | %4d | %s | %+6s | %-5s | %s" % (a, t, h, ("%#010x"%n) if n is not None else "NONE",
          ("%d" % d) if d is not None else "-", v, l))
from collections import Counter
c = Counter(d for _,_,_,_,d,_,_ in rows if d is not None)
print("\n# delta histogram (47 fingerprints): %s" % {hex(k): v for k, v in sorted(c.items())})
print("# unique-string fingerprints (hits==1): %d ; disambiguated by region shift: %d"
      % (sum(1 for r in rows if r[2]==1), sum(1 for r in rows if r[2]>1)))
print("# resolved at all: %d/47 ; SigFix needed: %d"
      % (sum(1 for r in rows if r[3] is not None), sum(1 for r in rows if not r[5])))
# delta by address band, to show constant-shift regions
print("\n# delta by address band:")
for lo,hi in [(0x08000000,0x08900000),(0x08900000,0x08a00000),(0x08a00000,0x08b00000),
              (0x08b00000,0x08c00000),(0x08c00000,0x08d00000),(0x08d00000,0x08e00000),
              (0x09000000,0x0a000000)]:
    ds = sorted(set(d for a,_,_,_,d,_,_ in rows if d is not None and lo <= a < hi))
    print("  %#010x..%#010x : %s" % (lo, hi, [hex(x) for x in ds]))
