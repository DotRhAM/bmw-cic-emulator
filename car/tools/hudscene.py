#!/usr/bin/env python3
"""Drawing scripts for car/tools/hudsend.c, and a picture of what they should look like.

  hudscene.py positions|boost OUT.txt [PREVIEW.svg]

positions: eight labelled shapes at different places. boost: an animated gauge with a made-up value.

Icons are filled convex polygons on a 126 x 126 canvas (x to the right, y down). Text only goes into the fixed places
street, distance and unit. Areas: docs/research/HUD.md. Writes local files only; nothing here talks to the car."""
import math
import sys

STREET, DIST, UNIT, BUF = 2, 3, 4, (5, 6)
SIZE = 126


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def arrow(cx, cy, r, way="up"):
    """an arrow of radius r around cx, cy"""
    w = max(2, r // 5)
    shaft, head = rect(-w, -r // 4, w, r), [(0, -r), (r * 7 // 10, 0), (-r * 7 // 10, 0)]
    turn = {"up": lambda x, y: (x, y), "right": lambda x, y: (-y, x), "left": lambda x, y: (y, -x), "down": lambda x, y: (-x, -y)}[way]
    return [[(cx + a, cy + b) for a, b in (turn(x, y) for x, y in p)] for p in (shaft, head)]


def bend(side, x0=31, x1=95, y0=31, y1=95):
    """a turn: up, then to one side; side -1 left, 1 right"""
    m = lambda p: [(x if side > 0 else SIZE - x, y) for x, y in p]
    y = y0 + 20
    return [m(rect(x0 + 8, y - 6, x0 + 20, y1)), m(rect(x0 + 8, y - 6, x1 - 22, y + 6)), m([(x1 - 24, y0), (x1, y), (x1 - 24, y + 20)])]


SCENES = [
    ("1 MIDDLE", arrow(63, 63, 32), "", ""),
    ("2 TOP LEFT", arrow(20, 20, 18), "", ""),
    ("3 TOP RIGHT", arrow(105, 20, 18), "", ""),
    ("4 LOW LEFT", arrow(20, 105, 18), "", ""),
    ("5 LOW RIGHT", arrow(105, 105, 18), "", ""),
    ("6 TURN LEFT", bend(-1), "200", "m"),
    ("7 TURN RIGHT", bend(1), "1.5", "km"),
    ("8 EDGES", [rect(0, 0, 125, 4), rect(0, 121, 125, 125), rect(0, 0, 4, 125), rect(121, 0, 125, 125)], "", ""),
]


def polar(r, deg, cx=63, cy=74):
    """deg: 0 up, clockwise"""
    return round(cx + r * math.sin(math.radians(deg))), round(cy - r * math.cos(math.radians(deg)))


def gauge(part, n=8, lo=-110, hi=110):
    """a dial filled to part (0..1): lit segments, a needle, its hub"""
    step, polys = (hi - lo) / n, []
    for i in range(round(part * n)):
        a, b = lo + i * step + 3, lo + (i + 1) * step - 3
        polys.append([polar(44, a), polar(60, a), polar(60, b), polar(44, b)])
    a = lo + part * (hi - lo)
    polys.append([polar(5, a - 90), polar(39, a), polar(5, a + 90)])
    polys.append([polar(7, d) for d in range(0, 360, 45)])
    return polys


def boost(peak=1.6, n=8):
    ups = [i / n for i in range(n + 1)]
    return [("TURBO BOOST", gauge(p, n), "%.1f" % (p * peak), "bar") for p in ups + ups[-2::-1] + [0.5, 1.0]]


def text(area, s):
    return "s 210 %x 00 %s 00 00" % (area, " ".join("%02x" % b for b in s.encode("utf-16-be")))


def script(scenes, ms=8000):
    out = ["s 220 5", "s 220 6", "s 204 5 00", "s 204 6 01"] + ["s 204 %x 01" % a for a in (STREET, DIST, UNIT)]
    shown, now = BUF[1], {}
    for i, (label, polys, dist, unit) in enumerate(scenes):
        new = BUF[0] if shown == BUF[1] else BUF[1]
        out += ["# " + label + " " + dist, "s 220 %x" % new, "s 21b %x 04" % new]
        for k, p in enumerate(polys, 1):
            assert 3 <= len(p) <= 15 and all(0 <= v < SIZE for xy in p for v in xy), (label, p)
            out.append("s 21d %x 00 %02x 03 %02x %s" % (new, k, len(p), " ".join("%02x %02x %02x %02x" % (x >> 8, x & 255, y >> 8, y & 255) for x, y in p)))
        out.append("s 20e %x 00 %02x" % (shown, new))
        for area, t in ((STREET, label), (DIST, dist), (UNIT, unit)):
            if now.get(area) != t:                          # only what changed
                out.append(text(area, t)); now[area] = t
        if i == 0:
            out.append("s 204 1 01")
        if ms:
            out.append("w %d" % ms)
        shown = new
    out.append("w 6000")
    s = "\n".join(x.replace("  ", " ") for x in out) + "\nend\n"
    assert s.count("\n") <= 600 and len(s) < 32000         # hudsend's limits
    return s


def preview(scenes, path):
    w, o = SIZE + 14, ['<rect width="100%" height="100%" fill="black"/>']
    for i, (label, polys, dist, unit) in enumerate(scenes):
        o.append('<g transform="translate(%d %d)"><text y="-3" font-size="8" fill="orange">%s %s %s</text>' % (i % 4 * w + 7, i // 4 * (w + 8) + 14, label, dist, unit)
                 + '<rect width="126" height="126" fill="none" stroke="gray"/>'
                 + "".join('<polygon fill="white" points="%s"/>' % " ".join("%d,%d" % xy for xy in p) for p in polys) + "</g>")
    open(path, "w").write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="1120" height="600">%s</svg>' % (4 * w, 2 * (w + 8) + 8, "".join(o)))


KINDS = {"positions": (SCENES, 8000), "boost": (boost(), 0)}

if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in KINDS:
        sys.exit(__doc__)
    scenes, ms = KINDS[sys.argv[1]]
    s = script(scenes, ms)
    open(sys.argv[2], "w").write(s)
    if len(sys.argv) > 3:
        preview(scenes[:8] if len(scenes) > 8 else scenes, sys.argv[3])
    n = sum(l.startswith("s ") for l in s.splitlines())
    print("%d commands, about %d s" % (n, n * 0.125 + sum(int(l[2:]) for l in s.splitlines() if l.startswith("w ")) / 1000))
