#!/usr/bin/env python3
"""emulator/aahost/carvideo.py -- reference (pure Python) of the car's AA picture chain after the H.264 decoder, the same model QEMU's
SM501 host overlay implements in C (emulator/qemu/patches/0026, docs/research/emulator/aa-notes/aa-video-fidelity.md):
  DM642 PAL video port (720-pixel raster, 4:2:0 -> 4:2:2 by chroma line repetition, interlaced fields)
  -> Carmine video capture (input viewport, BOB (default) / WEAVE / ODD ONLY, devg-carmine 11-bit step factors, horizontal 2-tap
     linear, vertical line repeat)
  -> Carmine L1 layer (BT.601 limited-range matrix 299/408/-100/-209/516 per 256, chroma pair repeated).
Used by cic run (picture-in-the-window check) and for side-by-side images.

  carvideo.py side OVERLAY_FILE OUT.ppm [--shot SCREENDUMP.ppm]
      OUT = [old emulator path | car model (this file)] for the newest frame in OVERLAY_FILE (Normal-mode geometry);
      with --shot a third panel: that region of a QEMU screendump (what 0026 really showed)."""
import os, shutil, struct, subprocess, sys

FF = os.environ.get('CIC_FFMPEG') or shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg'

RASTER_W, RASTER_H = 720, 576
GEO_NORMAL = (0, 0, 720, 360, 256, 0, 960, 480)          # AAPlugin AAP_GEOM_NORMAL: capture viewport -> panel rectangle

def frame(path):
    """(w, h, stride, Y, U, V) of the newest decoded frame in a version-2 overlay file, or None"""
    with open(path, 'rb') as f: d = f.read()
    if d[:4] != b'QOVL' or struct.unpack_from('<I', d, 4)[0] != 2: return None
    _, _, _, cur, w, h, st, _, fcc, slot = struct.unpack_from('<10I', d, 0)
    if not w or fcc != 0x30323449: return None
    o = 4096 + cur * slot; ys = st * h; cs = (st // 2) * ((h + 1) // 2)
    return w, h, st, d[o:o + ys], d[o + ys:o + ys + cs], d[o + ys + cs:o + ys + 2 * cs]

def factors(sw, sh, dw, dh):
    h, v = (sw - 2) * 0x800 // dw, sh * 0x800 // dh
    if v == 0x800 and h != v: v = 0x801 if h > 0x7ff else 0x7ff
    if h == 0x800 and h != v: h = 0x801 if v > 0x7ff else 0x7ff
    return h, v

def rgb(yv, cb, cr):
    c = lambda v: 0 if v < 0 else 255 if v > 255 else v
    yy = 299 * (yv - 16)
    return c((yy + 408 * cr + 128) >> 8), c((yy - 100 * cb - 209 * cr + 128) >> 8), c((yy + 516 * cb + 128) >> 8)

WEAVE, BOB, ODD_ONLY = 0, 1, 2          # capture modes (QEMU QO_CTRL flags: WEAVE if flag 1, else ODD ONLY if flag 4, else BOB)

class Car:
    """the car model for one frame and one geometry; px(X, Y) = RGB of output pixel (X, Y) of the dw x dh picture.
    mode: BOB is what the car does when no client set a deinterlace mode (dev-videoctrl default mode 0); parity = the field BOB
    shows (0 first, 1 second; it alternates every 20 ms)"""
    def __init__(s, f, geo=GEO_NORMAL, mode=BOB, parity=0):
        s.w, s.h, s.st, s.Y, s.U, s.V = f
        s.sx, s.sy, s.sw, s.sh, s.dx, s.dy, s.dw, s.dh = geo
        s.hf, s.vf = factors(s.sw, s.sh, s.dw, s.dh); s.mode = mode; s.parity = parity if mode == BOB else 0
        s.vw, s.vh = min(s.w, RASTER_W), min(s.h, RASTER_H)
    def line(s, Y):
        if s.mode != WEAVE: return 2 * (s.sy // 2 + ((Y * s.vf // 2) >> 11)) + s.parity
        return 2 * (s.sy // 2 + (((Y >> 1) * s.vf) >> 11)) + (Y & 1)
    def px(s, X, Y):
        ln = s.line(Y); inn = ln < s.vh; p = X * s.hf; i = s.sx + (p >> 11); fr = p & 0x7ff
        y0 = s.Y[ln * s.st + i] if inn and i < s.vw else 16
        y1 = s.Y[ln * s.st + i + 1] if inn and i + 1 < s.vw else 16
        yv = (y0 * (0x800 - fr) + y1 * fr + 0x400) >> 11
        pe = (X & ~1) * s.hf; cp = ((s.sx & ~1) * 0x800 + pe) >> 1; c = cp >> 11; cf = cp & 0x7ff; cs = s.st // 2; r = (ln >> 1) * cs
        u0, v0 = (s.U[r + c], s.V[r + c]) if inn and 2 * c < s.vw else (128, 128)
        u1, v1 = (s.U[r + c + 1], s.V[r + c + 1]) if inn and 2 * (c + 1) < s.vw else (128, 128)
        cb = ((u0 * (0x800 - cf) + u1 * cf + 0x400) >> 11) - 128
        cr = ((v0 * (0x800 - cf) + v1 * cf + 0x400) >> 11) - 128
        return rgb(yv, cb, cr)

def old_path(f, geo=GEO_NORMAL):
    """the emulator before 0026: ffmpeg's yuv420p -> bgra (swscale defaults) on the host, QEMU bilinear RGB scaling with pixel
    centres (patch 0025 qo_row); returns a px(X, Y) function"""
    w, h, st, Y, U, V = f
    i420 = b''.join(Y[r * st:r * st + w] for r in range(h)) + b''.join(
        P[r * (st // 2):r * (st // 2) + (w + 1) // 2] for P in (U, V) for r in range((h + 1) // 2))
    bgra = subprocess.run([FF, '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-s', '%dx%d' % (w, h),
                           '-i', '-', '-pix_fmt', 'bgra', '-f', 'rawvideo', '-'], input=i420, capture_output=True).stdout
    sx, sy, sw, sh, dx, dy, dw, dh = geo
    def lerp(a, b, t): return (a * (256 - t) + b * t) >> 8
    def at(c, r): j = ((sy + r) * w + sx + c) * 4; return bgra[j + 2], bgra[j + 1], bgra[j]
    def px(X, Yo):
        fy = max(0, ((2 * Yo + 1) * sh * 65536) // (2 * dh) - 32768); r0 = min(fy >> 16, sh - 1); r1 = min(r0 + 1, sh - 1); wy = (fy >> 8) & 255
        fx = max(0, ((2 * X + 1) * sw * 65536) // (2 * dw) - 32768); c0 = min(fx >> 16, sw - 1); c1 = min(c0 + 1, sw - 1); wx = (fx >> 8) & 255
        a, b, c, d = at(c0, r0), at(c1, r0), at(c0, r1), at(c1, r1)
        return tuple(lerp(lerp(a[k], b[k], wx), lerp(c[k], d[k], wx), wy) for k in range(3))
    return px

def read_ppm(p):
    import re
    d = open(p, 'rb').read(); m = re.match(rb'P6\s+(\d+)\s+(\d+)\s+(\d+)\s', d)
    return int(m.group(1)), int(m.group(2)), d[m.end():]

def side(ovl, out, shot=None, geo=GEO_NORMAL):
    f = frame(ovl)
    if not f: sys.exit('no version-2 frame in %s' % ovl)
    dw, dh = geo[6], geo[7]; panels = [old_path(f, geo), Car(f, geo).px]
    if shot:
        W, H, A = read_ppm(shot); dx, dy = geo[4], geo[5]
        panels.append(lambda X, Y: tuple(A[((dy + Y) * W + dx + X) * 3 + k] for k in range(3)))
    gap = 8; ow = len(panels) * dw + (len(panels) - 1) * gap; buf = bytearray(b'\xff' * ow * dh * 3)
    for n, p in enumerate(panels):
        x0 = n * (dw + gap)
        for Y in range(dh):
            o = (Y * ow + x0) * 3
            for X in range(dw):
                buf[o:o + 3] = bytes(p(X, Y)); o += 3
    with open(out, 'wb') as fo: fo.write(b'P6 %d %d 255\n' % (ow, dh) + bytes(buf))

if __name__ == '__main__':
    if len(sys.argv) >= 4 and sys.argv[1] == 'side':
        side(sys.argv[2], sys.argv[3], sys.argv[sys.argv.index('--shot') + 1] if '--shot' in sys.argv else None)
    else:
        print(__doc__)
