#!/usr/bin/env python3
"""rows.py SHOT.png [ref.png ref_y] -- crude menu-row detector for the 1280x480 main menu (wide display layout).
Prints, per 50 px row band, a text signature hash; with a reference (png + the y centre of its row) prints True/False whether any band is pixel-identical (text compare)."""
import sys, hashlib
from pngamp import read
X0, X1 = 270, 560
def band(rows, bpp, yc): return b''.join(bytes(r[X0 * bpp:X1 * bpp]) for r in rows[yc - 18:yc + 18])
def bands(p):
    w, h, bpp, rows = read(p); return [band(rows, bpp, 144 + 50 * k) for k in range(7)]
if __name__ == '__main__':
    b = bands(sys.argv[1])
    if len(sys.argv) > 2:
        w, h, bpp, rows = read(sys.argv[2]); ref = band(rows, bpp, int(sys.argv[3]))
        print(any(x == ref for x in b))
    else:
        for k, x in enumerate(b): print(k, hashlib.md5(x).hexdigest()[:8], sum(1 for v in x if v > 200))
