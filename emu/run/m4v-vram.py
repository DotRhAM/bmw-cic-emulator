#!/usr/bin/env python3
"""Decode a VRAM dump (m4v-run.py --vram) surface: m4v-vram.py dump.bin OFFSET W H [fmt=argb|a1555] [out-prefix]
Writes <prefix>-rgb.png (alpha ignored), <prefix>-alpha.png, <prefix>-over.png (alpha-over black) and prints colour/alpha stats.
Pure stdlib."""
import sys, zlib, struct, collections
def png(path, w, h, rows):
    raw = b''.join(b'\0' + bytes(r) for r in rows)
    def ch(t, d): c = struct.pack('>I', len(d)) + t + d; return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + ch(b'IDAT', zlib.compress(raw, 6)) + ch(b'IEND', b''))
def main():
    f, off, w, h = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3]), int(sys.argv[4])
    fmt = sys.argv[5] if len(sys.argv) > 5 else 'argb'; pre = sys.argv[6] if len(sys.argv) > 6 else f + '-%x' % off
    bpp = 4 if fmt in ('argb', 'argb-bytes', 'abgr-bytes') else 2
    d = open(f, 'rb').read()[off:off + w * h * bpp]
    rgb, al, ov = [], [], []; cnt = collections.Counter(); acnt = collections.Counter()
    for y in range(h):
        r1, r2, r3 = bytearray(), bytearray(), bytearray()
        for x in range(w):
            i = (y * w + x) * bpp
            if fmt == 'argb-bytes': a, r, g, b = d[i], d[i + 1], d[i + 2], d[i + 3]   # memory order A,R,G,B
            elif fmt == 'abgr-bytes': a, b, g, r = d[i], d[i + 1], d[i + 2], d[i + 3]
            elif bpp == 4: b, g, r, a = d[i], d[i + 1], d[i + 2], d[i + 3]
            else:
                v = d[i] | d[i + 1] << 8; a = 255 if v & 0x8000 else 0; r = (v >> 10 & 31) * 255 // 31; g = (v >> 5 & 31) * 255 // 31; b = (v & 31) * 255 // 31
            r1 += bytes((r, g, b)); r2 += bytes((a, a, a)); r3 += bytes((r * a // 255, g * a // 255, b * a // 255))
            cnt[(a, r, g, b)] += 1; acnt[a] += 1
        rgb.append(r1); al.append(r2); ov.append(r3)
    png(pre + '-rgb.png', w, h, rgb); png(pre + '-alpha.png', w, h, al); png(pre + '-over.png', w, h, ov)
    print('alpha histogram (top):', acnt.most_common(8))
    print('top ARGB:', [('%02x%02x%02x%02x' % k, n) for k, n in cnt.most_common(14)])
main()
