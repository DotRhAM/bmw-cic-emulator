#!/usr/bin/env python3
"""F13 profile verification — every claim in docs/F13-PROFILE.md, re-derivable offline.

  python3 check.py            # prints the full evidence, exit 1 if any PROVEN claim fails

Reads (read-only): analysis/hmimain/HmiMain.elf, the plugin's src/plugin/{iba_firmware,iba_marshal,
iba_profiles}.h and AAPlugin.cpp, and profile.out next to this script (hmi_profile.py output).
"""
import hashlib
import re
import struct
import sys
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
BMW = HERE.parent.parent
CARVE = BMW / "analysis/hmimain/HmiMain.elf"
PROFILE_OUT = HERE / "profile.out"
PLUGIN = BMW / "third_party/bmw-cic-androidauto/src/plugin"
TOOL = BMW / "third_party/bmw-cic-androidauto/tools/hmi_profile.py"

spec = importlib.util.spec_from_file_location("hp", TOOL)
hp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hp)

fails = []


def check(label, cond, detail=""):
    print("%-5s %s%s" % ("PASS" if cond else "FAIL", label, (" — " + detail) if detail else ""))
    if not cond:
        fails.append(label)


# ---------------------------------------------------------------- 0. identity
data = CARVE.read_bytes()
sha = hashlib.sha256(data).hexdigest()
padded = hashlib.sha256(data + b"\0" * (0x12b4000 - len(data))).hexdigest()
print("carve %d B  sha256 %s" % (len(data), sha))
print("carve padded to 0x12b4000 (filesystem allocation size) sha256 %s" % padded)
check("carve size == exact ELF extent 19,604,384", len(data) == 19604384)
check("exact-extent sha256 == 6ce5033b…2ec92f", sha.startswith("6ce5033b") and sha.endswith("2ec92f"))
check("padded sha256 == 1fcecdc9… = the HmiMain kXlatF30 was generated from",
      padded.startswith("1fcecdc9"), padded)

img = hp.Image(data)
m = re.search(rb"CIC_L6_[ -~]{10,90}", img.d)
build = m.group().decode() if m else "none"
print("build string in carve: %s" % build)
check("build string == F30 profile's documented build",
      build.startswith("CIC_L6_1107_Release B1107-501-1123S Build 46 - Rev:76617"))

sigs, used = hp.plugin_inputs()
xhdr = (PLUGIN / "iba_profiles.h").read_text()


def xlat_table(txt, name):
    blk = re.search(r"static const IbaXlat %s\[\] = \{(.*?)\n\};" % name, txt, re.S).group(1)
    return [(int(a, 16), int(b, 16)) for a, b in
            re.findall(r"\{0x([0-9a-fA-F]+)UL,\s*0x([0-9a-fA-F]+)UL\}", blk)]


gen = xlat_table(PROFILE_OUT.read_text(), "kXlat_X")
f30 = xlat_table(xhdr, "kXlatF30")
extra = [r for r in gen if r not in f30]
missing = [r for r in f30 if r not in gen]
check("generated table reproduces kXlatF30 (%d common rows identical)" % (len(gen) - len(extra)),
      not missing and len(extra) == 2, "extra rows: %s" % [hex(a) for a, _ in extra])
check("the 2 extra rows are AAPlugin.cpp:1512 bounds constants, not HmiMain addresses",
      set(a for a, _ in extra) == {0x08040000, 0x09200000})


def sigfix(txt, name):
    blk = re.search(r"static const IbaSigFix %s\[\] = \{(.*?)\n\};" % name, txt, re.S).group(1)
    return [(int(a, 16), bytes(int(x, 16) for x in b.split(",")))
            for a, b in re.findall(r"\{0x([0-9a-fA-F]+)UL, \{([^}]*)\}\}", blk)]


check("generated SigFix byte-identical to kSigFixF30",
      sigfix(PROFILE_OUT.read_text(), "kSigFix_X") == sigfix(xhdr, "kSigFixF30"))

# ---------------------------------------------------------------- 1. fingerprints
print("\n-- 47 fingerprints against the carve --")
chosen = {a: b for a, b in gen}
rows, verb_diff = [], []
for a in sorted(sigs):
    mask = hp.literal_mask(a, sigs[a])
    hits = hp.find_all(img, sigs[a], mask)
    n = chosen.get(a)
    nb = data[img.off(n):img.off(n) + 32] if n is not None else b""
    verb = nb == sigs[a]
    litonly = not verb and all(not mask[j] for j in range(32) if nb[j] != sigs[a][j])
    rows.append((a, len(hits), n, n - a if n is not None else None, verb, litonly))
    if not verb:
        verb_diff.append((a, litonly))
check("all 47 fingerprints present (0 missing)", all(r[1] > 0 for r in rows))
check("all 47 have a chosen translated address", all(r[2] is not None for r in rows))
check("every chosen address matches its fingerprint (literal words aside)",
      all(r[4] or r[5] for r in rows))
check("only the 2 SigFix anchors differ verbatim, and only in literal words",
      len(verb_diff) == 2 and all(l for _, l in verb_diff),
      str([hex(a) for a, _ in verb_diff]))
check("no fingerprint needed the by-order fallback (no hmi_profile warning)",
      (HERE / "profile.err").read_text().strip() == "" if (HERE / "profile.err").exists() else True)
regions = sorted(set(r[3] for r in rows))
print("deltas: %s  (hits==1: %d, disambiguated by region shift: %d)"
      % ([hex(d) for d in regions], sum(1 for r in rows if r[1] == 1),
         sum(1 for r in rows if r[1] > 1)))

# ---------------------------------------------------------------- 2. the six calls
print("\n-- the six IBA calls + busy flag --")
CALLS = [(0x08ce111c, "video connect", 1), (0x08ce135c, "video disconnect", 1),
         (0x08ce40e4, "start video", 1), (0x08ce42c0, "stop video", 1),
         (0x08b9d308, "audio acquire", 1), (0x08b9d460, "audio release", 1),
         (0x091fda28, "busy flag", 0)]
for a, what, is_code in CALLS:
    n = chosen.get(a)
    if is_code:
        hit = [r for r in rows if r[0] == a][0]
        nb = data[img.off(n):img.off(n) + 32]
        check("%#x %s -> %#x (delta %+d), 32 B match, real prologue" % (a, what, n, n - a),
              hit[4] and data[img.off(n):img.off(n) + 2] in (b"\x86\x2f", b"\xe6\x2f", b"\xc6\x2f"))
        print("      bytes: %s" % " ".join("%02x" % x for x in nb[:12]))
    else:
        in_data = img.data_seg[0] <= n < img.data_seg[0] + img.data_seg[2]
        check("%#x %s -> %#x (data shift +%#x, untyped static)" % (a, what, n, n - a), in_data)

# ---------------------------------------------------------------- 3. vtables by typeinfo
print("\n-- vtable rows verified by C++ type name --")


def word(va):
    o = img.off(va)
    return None if o is None else struct.unpack_from("<I", data, o)[0]


def cstr(va, ml=96):
    o = img.off(va)
    if o is None:
        return None
    e = data.find(b"\0", o, o + ml)
    s = data[o:e]
    return s.decode() if s and all(32 <= c < 127 for c in s) else None


VT = [(0x09207650, "N18CPxyAuxiliaryInput16CSelectVideoFileE"),
      (0x0920cbbc, "N20CPxyConnectionMaster24CBuildHighSyncConnectionE"),
      (0x0922767c, "N25CPxyVideoConnectionMaster22CRemoveVideoConnectionE"),
      (0x092276c0, "N25CPxyVideoConnectionMaster21CBuildVideoConnectionE"),
      (0x09227ab4, "N13CPxyVideoSink11CStartVideoE"),
      (0x0922d2b8, "16CHmiExecutorTask")]
ok_vt = 0
for a, want in VT:
    n = chosen[a]
    ti = word(n - 4)
    got = cstr(word(ti + 4)) if ti else None
    ok_vt += got == want
    print("      %#x -> %#x : %s" % (a, n, got))
check("all 6 vtables carry the right typeinfo name at the +0x7dc-shifted address", ok_vt == 6)

# ---------------------------------------------------------------- 4. non-circular: PTT hashes
print("\n-- plugin's hand-written byte hashes (independent of any shift table) --")


def fnv1a(b):
    h = 0x811c9dc5
    for c in b:
        h = ((h ^ c) * 0x01000193) & 0xffffffff
    return h


def at(va, n):
    o = img.off(va)
    return data[o:o + n] if o is not None else b""


syms = img.dynsym()
vt = syms.get("_ZTVN22CPxyControlElementsMFL11CPTTButton1E")
check("_ZTVN22CPxyControlElementsMFL11CPTTButton1E in the dynamic symbols", vt is not None)
fn = word(vt + 0x20)          # unsigned long* + 8 == +0x20 bytes = vtable slot 8
ct = lambda b, l: (fn + b + 4 + word(fn + l)) & 0xffffffff
valid, dec, notify = ct(0x3e, 0xa0), ct(0x4a, 0xa4), ct(0x62, 0xac)
check("fnv1a(handler, 0x9c) == 0xe48a3b07", fnv1a(at(fn, 0x9c)) == 0xe48a3b07,
      "handler %#x" % fn)
check("call_target relations (valid==0x58/0xa8, notify==0x6c/0xb0)",
      valid == ct(0x58, 0xa8) and notify == ct(0x6c, 0xb0))
check("fnv1a(valid,16)==0xe29bb935", fnv1a(at(valid, 16)) == 0xe29bb935)
check("fnv1a(notify,16)==0x0d76613c", fnv1a(at(notify, 16)) == 0x0d76613c)
check("fnv1a(dec,16)==0xd73400f9", fnv1a(at(dec, 16)) == 0xd73400f9)

# key hooks, exactly as AAPlugin.cpp does it: handler = vtable slot 8 of the symbol,
# getter moves with the handler (same delta), then the getter's words must equal kKeyGetterSig.
src = (PLUGIN / "AAPlugin.cpp").read_text()
kget = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]+)",
        re.search(r"kKeyGetterSig\[\d*\]\s*=\s*\{([^}]*)\}", src).group(1))]
hooks = [(c, int(h, 16), int(g, 16)) for c, h, g in
         re.findall(r'\{"(_ZTV\w+)",\s*0x([0-9a-fA-F]+)UL,\s*0x([0-9a-fA-F]+)UL', src)]
check("AAplugin declares the 2 KeyHooks", len(hooks) == 2)
for cls, base_h, base_g in hooks:
    v = syms.get(cls)
    new_h = word(v + 0x20) if v else None
    new_g = base_g + (new_h - base_h) if new_h else None
    g = [word(new_g + 4 * k) for k in range(len(kget))] if new_g else []
    check("key hook %s: slot8==%#x and getter %#x matches kKeyGetterSig"
          % (cls.split("_ZTV")[1][:24], new_h or 0, new_g or 0),
          bool(new_h) and g == kget and word(v + 0x20) == new_h)
    print("      handler %s getter %s sig %s" % (hex(new_h) if new_h else "?", hex(new_g) if new_g else "?",
          [hex(x) for x in g]))

# ---------------------------------------------------------------- 5. VIDEO-PATH 1.5 explained
print("\n-- HMIMAIN-VIDEO-PATH.md 1.5: untranslated base addresses read raw in a +0x408 build --")
for a, n, want in [(0x08ce48e0, 0x08ce4ce8, "d1 13 03 01"), (0x08d1ae64, 0x08d1b26c, "0b 00"),
                   (0x08ae34e4, 0x08ae38ec, None)]:
    raw = " ".join("%02x" % x for x in at(a, 4))
    new = " ".join("%02x" % x for x in at(n, 6))
    check("%#x is the shifted copy of %#x" % (n, a), new.split()[:2] ==
          [x for x in (" ".join("%02x" % c for c in sigs[a][:2])).split()],
          "raw@%#x=%s  @%#x=%s" % (a, raw, n, new))
def hw(va):   # SH-4 half-word (little-endian) at va
    return struct.unpack_from("<H", data, img.off(va))[0]
check("untranslated 0x08ce48e0 reproduces VIDEO-PATH's 'd113 … 0103' (mov.l @(pc),r1; bsrf r1)",
      hw(0x08ce48e0) == 0xd113 and hw(0x08ce48e0 + 2) == 0x0103)
check("untranslated 0x08d1ae64 holds the rts (0b 00) of the preceding function",
      " ".join("%02x" % x for x in at(0x08d1ae64, 2)) == "0b 00")

print("\n%s" % ("ALL CHECKS PASSED" if not fails else "FAILED: %s" % fails))
sys.exit(1 if fails else 0)
