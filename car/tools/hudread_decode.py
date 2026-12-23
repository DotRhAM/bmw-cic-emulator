#!/usr/bin/env python3
"""Explains the output of car/tools/hudread.c:  hudread_decode.py FILE [FILE2]   (with two files: also what changed)

Offsets into BMW's renderer object: docs/hud.md, "Finding the areas". Reads local files only."""
import re
import struct
import sys

AREAS = [("frame 1", 2988), ("street", 2992), ("distance", 2996), ("unit", 3000), ("arrow A", 3004), ("arrow B", 3008),
         ("frame 2", 3032), ("distance 2", 3036), ("unit 2", 3040), ("arrow 2A", 3044), ("arrow 2B", 3048)]


def load(path):
    parts, cur = {}, None
    for line in open(path, errors="replace"):
        m = re.match(r"\s+(\w+) at=", line)
        if m:
            cur = parts.setdefault(m[1], bytearray())
        elif cur is not None and re.fullmatch(r"\s+([0-9a-f]{8} ?)+\s*", line):
            for w in line.split():
                cur += struct.pack("<I", int(w, 16))
    if set(parts) != {"renderer", "drawer", "visible", "connection"} or len(parts["renderer"]) != 3684:
        sys.exit("%s: not a complete hudread output" % path)
    return parts


def show(p):
    r, c, word = p["renderer"], p["connection"], lambda b, o: struct.unpack_from("<I", b, o)[0]
    device = struct.unpack_from("<H", c, 18)[0]
    print("connected       %s" % ("yes" if word(r, 2848) else "NO"))
    print("terminal        block 0x%02x, instance 0x%02x, device 0x%04x%s" % (c[16], c[84], device, "  (none yet)" if device == 0x7FFF else ""))
    print("kind            %d" % r[2948])
    print("canvas          %d x %d" % (word(p["drawer"], 60), word(p["drawer"], 64)))
    print("BMW is guiding  %s" % ("yes" if word(r, 2804) or word(r, 2852) else "no"))
    print("errors          %s" % " ".join(str(v) for v in r[2977:2985]))
    print("areas           " + ", ".join("%s %d" % (n, word(r, o)) for n, o in AREAS))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    dumps = [load(f) for f in sys.argv[1:]]
    show(dumps[-1])
    if len(dumps) == 2:
        for k in dumps[0]:
            for o in range(0, len(dumps[0][k]) - 3, 4):
                a, b = (struct.unpack_from("<I", d[k], o)[0] for d in dumps)
                if a != b:
                    print("changed         %s+%d: %#x -> %#x" % (k, o, a, b))
