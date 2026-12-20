#!/usr/bin/env python3
"""car/apps/naa/routequal.py -- picture quality of the route settings through the car-chain model (emulator/aahost/carvideo.py = QEMU 0026/0032),
for car/apps/naa/notes/route-module.md section 3.  No phone, no QEMU: a frame of a test stream (default: the recorded testsrc2 stream
emu/run/aa-video-aa-vfeed1.h264, 800x480 synthetic, no user content) is decoded with ffmpeg and sent through the model for each
screen layout x deinterlace mode.  Reference = each panel pixel sampled in the progressive source at the capture's own horizontal steps but at its exact
vertical position with every source line (bilinear), same L1 matrix: the numbers isolate what the vertical handling
(fields, deinterlace mode, line repeat) loses.  Luma only (chroma is set neutral: its handling does not depend on the route).  Printed per case: PSNR (dB) vs that reference, the vertical source lines
that reach the panel, and for BOB the field-to-field difference (line twitter at 25 Hz; 0 for WEAVE/ODD ONLY).
What this cannot tell (model limits, aa-video-fidelity.md 8.6): the real Carmine kernels, L1 input offsets, DSP field timing.
usage: routequal.py [STREAM.h264] [FRAME_INDEX]"""
import os, sys, subprocess, math
HERE = os.path.dirname(os.path.abspath(__file__))
_d = HERE
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator')); import paths
sys.path.insert(0, paths.AA_HOST)
import carvideo as cv
FF = '/opt/homebrew/bin/ffmpeg'
LAYOUTS = {'normal (720x360 -> 960x480, default)': (0, 0, 720, 360, 256, 0, 960, 480),
           'full (720x270 -> 1280x480)': (0, 0, 720, 270, 0, 0, 1280, 480),
           'native (720x480 -> 720x480)': (0, 0, 720, 480, 376, 0, 720, 480),
           'native (720x480 -> 718x480, factors 0x800)': (0, 0, 720, 480, 377, 0, 718, 480)}

def decode(stream, idx):
    raw = subprocess.run([FF, '-v', 'error', '-i', stream, '-vf', 'select=eq(n\\,%d)' % idx, '-vframes', '1', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'],
                         capture_output=True).stdout
    w, h = 800, 480; ys = w * h; cs = ys // 4
    return (w, h, w, raw[:ys], raw[ys:ys + cs], raw[ys + cs:ys + 2 * cs]), raw

def reference(f, geo):
    """ideal capture: every panel pixel sampled at its exact position in the progressive source (bilinear, full vertical
    resolution, no 11-bit factors), converted with the same L1 matrix as the model -- so only the capture's geometry differs"""
    w, h, st, Y, U, V = f; sx, sy, sw, sh, dx, dy, dw, dh = geo; out = bytearray(); hf, vf = cv.factors(sw, sh, dw, dh)
    def bil(P, stride, pw, ph, u, v):
        u = min(max(u, 0), pw - 1); v = min(max(v, 0), ph - 1); x0, y0 = int(u), int(v); x1, y1 = min(x0 + 1, pw - 1), min(y0 + 1, ph - 1); fx, fy = u - x0, v - y0
        a = P[y0 * stride + x0] * (1 - fx) + P[y0 * stride + x1] * fx; b = P[y1 * stride + x0] * (1 - fx) + P[y1 * stride + x1] * fx
        return a * (1 - fy) + b * fy
    for y in range(dh):
        v = sy + y * sh / dh                       # top-aligned as the capture, but continuous and with every source line
        for x in range(dw):
            u = sx + x * hf / 2048.0                   # the capture's own horizontal steps: horizontal is not what is compared
            yy = int(round(bil(Y, st, w, h, u, v))); cb = int(round(bil(U, st // 2, w // 2, h // 2, u / 2, v / 2))) - 128
            cr = int(round(bil(V, st // 2, w // 2, h // 2, u / 2, v / 2))) - 128
            out += bytes(cv.rgb(yy, cb, cr))
    return bytes(out)

def render(f, geo, mode, parity=0):
    car = cv.Car(f, geo, mode=mode, parity=parity); dw, dh = geo[6], geo[7]
    return bytes(c for y in range(dh) for x in range(dw) for c in car.px(x, y))

def psnr(a, b):
    n = min(len(a), len(b)); mse = sum((a[i] - b[i]) ** 2 for i in range(0, n, 3)) / (n / 3)     # R channel sample (speed)
    return 99.0 if mse == 0 else 10 * math.log10(255 * 255 / mse)

def main():
    stream = sys.argv[1] if len(sys.argv) > 1 else os.path.join(paths.EMU, 'run', 'aa-video-aa-vfeed1.h264'); idx = int(sys.argv[2]) if len(sys.argv) > 2 else 90
    f, raw = decode(stream, idx)
    if len(raw) < 800 * 480 * 3 // 2: raise SystemExit('cannot decode %s' % stream)
    f = f[:4] + (bytes([128]) * len(f[4]), bytes([128]) * len(f[5]))     # luma only: chroma handling is the same in every case
    print('stream %s frame %d' % (os.path.basename(stream), idx))
    print('%-38s %-9s %8s %12s %10s %8s' % ('layout', 'mode', 'PSNR dB', 'src lines', 'twitter', 'factors'))
    for name, geo in LAYOUTS.items():
        ref = reference(f, geo); hf, vf = cv.factors(*geo[2:4], *geo[6:8])
        for mname, mode in (('WEAVE', cv.WEAVE), ('BOB', cv.BOB), ('ODD ONLY', cv.ODD_ONLY)):
            out = render(f, geo, mode); p = psnr(out, ref)
            lines = geo[3] if mode == cv.WEAVE else geo[3] // 2
            tw = ''
            if mode == cv.BOB:
                o1 = render(f, geo, mode, 1); tw = '%.2f' % (sum(abs(out[i] - o1[i]) for i in range(0, len(out), 3)) / (len(out) / 3))
            print('%-38s %-9s %8.2f %12d %10s %4d/%4d' % (name, mname, p, lines, tw, hf, vf), flush=True)

if __name__ == '__main__': main()
