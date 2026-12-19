#!/bin/sh
# emu/ifs/test_roundtrip.sh -- byte-exact round trip of the car's root IFS through ifsinfo.py + mkifs.py.
# Reads private/dumps/ (read-only); writes only to $TMPDIR/opencode/m1-ifs/rt/.  Python 3 stdlib only.
# Stage 2 (optional, needs docker image bmw-cic-sh4-sdk:qnx632): links our own startup with the SDK's ld
# (no licence needed) and builds a small image through the ELF-startup code path.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
CAR=$ROOT/private/dumps/flash-20261215/fs0p2.img
W=${TMPDIR:-/tmp}/opencode/m1-ifs/rt
rm -rf "$W"; mkdir -p "$W"
PY="python3 -I"

echo "== 1. decompress car image (pure-Python LZO) -> uncompressed image"
$PY "$HERE/ifsinfo.py" "$CAR" --decompress "$W/unc.img"
$PY "$HERE/ifsinfo.py" "$W/unc.img" > "$W/unc.dump"
grep -E "cksum" "$W/unc.dump"
grep -q "startup cksum.*OK" "$W/unc.dump" && grep -q "image cksum.*OK" "$W/unc.dump"

echo "== 2. extract -> spec.json + startup.raw + files/"
$PY "$HERE/ifsinfo.py" "$W/unc.img" --extract "$W/x"

echo "== 3. rebuild with mkifs.py (bootargs scrubbed from startup.raw first: builder must regenerate them)"
$PY - "$W" <<'PYEOF'
import json, sys
w = sys.argv[1]
spec = json.load(open(w + "/x/spec.json"))
raw = bytearray(open(w + "/x/startup.raw", "rb").read())
o = spec["startup"]["bootargs_addr"] - (spec["image_vaddr"] + 0x100)
n = raw[o] | raw[o + 1] << 8
raw[o:o + n + 4] = b"\0" * (n + 4)
open(w + "/x/startup.raw", "wb").write(raw)
print("scrubbed %d bootargs bytes at startup+%#x" % (n + 4, o))
PYEOF
$PY "$HERE/mkifs.py" "$W/x/spec.json" "$W/rebuilt.img"

echo "== 4. compare"
$PY - "$W" "$CAR" <<'PYEOF'
import struct, sys
w, car = sys.argv[1], sys.argv[2]
a = open(w + "/unc.img", "rb").read()
b = open(w + "/rebuilt.img", "rb").read()
orig = open(car, "rb").read()
S = struct.unpack_from("<I", a, 32)[0]            # startup_size
def cks(x): return (-sum(struct.unpack("<%dI" % (len(x)//4), x))) & 0xFFFFFFFF
def diff(x, y):
    r, i = [], 0
    while i < len(x):
        if x[i] != y[i]:
            j = i
            while j < len(x) and x[j] != y[j]: j += 1
            r.append((i, j)); i = j
        else: i += 1
    return r

# (a) documented header changes: compressed car image -> uncompressed reference
d = diff(orig[:S], a[:S])
print("car header+startup vs uncompressed reference, differing ranges (file offsets):", [(hex(i), hex(j)) for i, j in d])
allowed = [(6, 7), (36, 40), (S-4, S)]          # flags1, stored_size, startup trailer cksum only
assert len(d) == 3 and all(a0 >= b0 and a1 <= b1 for (a0, a1), (b0, b1) in zip(d, allowed)), d

# (b) uncompressed reference vs our rebuild
assert len(a) == len(b), (len(a), len(b))
assert a[:S-4] == b[:S-4] and a[S-4:S] == b[S-4:S], "startup region differs"
d = diff(a, b)
print("reference vs rebuilt, differing ranges (offsets relative to imagefs header @%#x):" % S)
for i, j in d:
    print("   %#x..%#x (%d bytes): car=%s ours=%s" % (i-S, j-S, j-i, a[i:j].hex(), b[i:j].hex()))
ref = d
# classify: every difference must be a padding byte (dirent / mountpoint alignment padding) or the trailer cksum
ifs_a = a[S:]
hdir = struct.unpack_from("<I", ifs_a, 12)[0]
diroff = struct.unpack_from("<I", ifs_a, 16)[0]
pad_ok = []
for i, j in ref[:-1]:
    assert S + 88 <= i and j <= S + hdir, "difference outside header/dirent area"
    pad_ok.append((i - S, j - S))
assert ref[-1][0] >= len(a) - 4, "last diff must be the image trailer checksum"
# (c) prove: car's padding bytes + our layout => car's checksum  (checksum algorithm is exact)
c = bytearray(b)
for i, j in ref[:-1]: c[i:j] = a[i:j]
struct.pack_into("<I", c, len(c) - 4, cks(bytes(c[S:len(c)-4])))
assert bytes(c) == a, "after copying the car's padding garbage, image is not identical"
print("PROVEN: rebuilt == car imagefs except %d padding range(s) holding uninitialised bytes + the trailer cksum" % len(pad_ok))
print("        copying those %d bytes and recomputing the checksum yields a byte-identical image" % sum(j-i for i, j in ref[:-1]))
# (d) when padding is zeroed on the car side too, the images are identical
z = bytearray(a)
for i, j in ref[:-1]: z[i:j] = b"\0" * (j - i)
struct.pack_into("<I", z, len(z) - 4, cks(bytes(z[S:len(z)-4])))
assert bytes(z) == b, "zero-padded car image != rebuilt"
print("PROVEN: car image with those padding bytes zeroed + cksum recomputed == rebuilt, byte-identical (%d bytes)" % len(b))
PYEOF

echo "== 5. negative tests"
$PY - "$HERE" "$W" <<'PYEOF'
import importlib.util, json, sys, copy
here, w = sys.argv[1:3]
sp = importlib.util.spec_from_file_location("mkifs", here + "/mkifs.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
spec = json.load(open(w + "/x/spec.json"))
# bootstrap that cannot be placed (big file first -> procnto's fixed address already passed)
bad = copy.deepcopy(spec)
ents = bad["entries"]
i = next(k for k, e in enumerate(ents) if e.get("bootstrap"))
pad = {"type": "file", "path": "pad", "data_hex": "00" * 0x20000}
ents.insert(i, pad)
try:
    m.build(bad, w + "/x"); raise SystemExit("FAIL: overlap not detected")
except m.IfsError as e:
    print("overlap rejected OK:", str(e)[:90])
bad = copy.deepcopy(spec); bad["flags1"] = 0x09
try:
    m.build(bad, w + "/x"); raise SystemExit("FAIL: compression flag accepted")
except m.IfsError as e:
    print("compressed flags rejected OK")
PYEOF

echo "== 6. (optional) own startup: link with SDK ld, build through the ELF path"
if command -v docker >/dev/null 2>&1 && docker image inspect bmw-cic-sh4-sdk:qnx632 >/dev/null 2>&1 \
   && [ -f "$ROOT/emu/startup/build/startup-qemu-r2d" ]; then
  mkdir -p "$W/st"; cp "$ROOT/emu/startup/build/startup-qemu-r2d" "$W/st/"
  docker run --rm --platform linux/386 -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$W/st:/o" \
    --entrypoint sh bmw-cic-sh4-sdk:qnx632 -c '/usr/local/bin/setup-sdk.sh >/dev/null;
      sh-unknown-nto-qnx6.3.0-ld -Ttext=0x88010100 -e _start -o /o/startup.elf /o/startup-qemu-r2d' 2>&1 | grep -v "requested image" || true
  $PY - "$HERE" "$W" <<'PYEOF'
import json, subprocess, sys, struct
here, w = sys.argv[1:3]
x = json.load(open(w + "/x/spec.json"))
ents = [e for e in x["entries"] if e["path"] in ("", "proc/boot/procnto-instr", "proc/boot/libc.so.2", "proc/boot/.script")]
spec = {"image_vaddr": 0x88010000, "paddr_bias": -0x80000000, "machine": 42, "flags1": 1,
        "startup": {"elf": "../st/startup.elf"},
        "bootargs": {"argv": ["startup-qemu-r2d", "-vvv"]},
        "entries": [{"type": "dir", "path": ""}] + [dict(e, src="../x/" + e["src"]) if "src" in e else e for e in ents if e["path"]],
        "script": [{"type": "display_msg", "msg": "CIC-EMU: hello\n"}]}
for e in spec["entries"]:
    if e.get("script"): e["script"] = True
json.dump(spec, open(w + "/st/spec.json", "w"), indent=1)
PYEOF
  $PY "$HERE/mkifs.py" "$W/st/spec.json" "$W/st/own.img" -v 2>&1 | grep -E "startup:|procnto|wrote|script"
  $PY "$HERE/ifsinfo.py" "$W/st/own.img" | grep -E "cksum|bootargs|startup_vaddr|boot_ino|procnto|image vaddr"
else
  echo "   (skipped: docker/SDK image/startup object not available)"
fi
echo "ALL OK"
