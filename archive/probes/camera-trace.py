#!/usr/bin/env python3
"""Capture the full trace stream while the rear camera is activated, then diff.

Why: the mechanism that selects a video source (the Pxy/IBA request HmiMain uses)
lives in framework libraries that are absent from our dumps, so it cannot be read
statically. If that switch is a message on the traced router bus, activating the
camera makes it visible. This is the same idle-vs-active diff that decoded the
knob and the four-way pad.

It sends nothing to the unit and writes nothing to the unit. It opens one TCP
connection to the trace port, records EVERY frame (no filter), and then reports
which FktIDs appear only during the camera phase.

Usage:
  python probes/camera-trace.py                      # default phases
  python probes/camera-trace.py --idle 20 --camera 25 --back 20
  python probes/camera-trace.py --no-analyse --out my.log

Phases, and what you do in each:
  1. idle    -- touch nothing at all
  2. camera  -- trigger the rear camera and hold it
  3. back    -- release the camera, touch nothing again
"""
import argparse
import datetime
import os
import re
import select
import subprocess
import sys
import time

HOST = "169.254.199.99"
PORT = 7331
NC = "/usr/bin/nc"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# [src=>dst h:mm:ss.mmm] FktID 0xC - (len) payload
FRAME = re.compile(
    r"^\[(?P<hdr>[^\]]+)\]\s+(?P<fkt>0x[0-9A-Fa-f]+)\s+(?P<dir>0x[0-9A-Fa-f]+)"
    r"\s*-\s*\((?P<len>[0-9A-Fa-f]+)\)\s*(?P<pl>.*)$")
TIME = re.compile(r"(\d+):(\d\d):(\d\d)\.(\d+)")


def secs(hdr):
    m = TIME.search(hdr)
    if not m:
        return None
    return int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0


def analyse(path, bounds):
    """Report FktIDs unique to each phase, using the capture-order index."""
    rows = []
    with open(path, encoding="latin-1", newline="") as fh:
        for line in fh:
            m = FRAME.match(line.strip("\r\n"))
            if not m:
                continue
            src = m.group("hdr").split("=>")[0].strip()
            rows.append((secs(m.group("hdr")), src, m.group("fkt"),
                         m.group("pl").strip()))
    if not rows:
        print("  no frames parsed")
        return
    t0 = rows[0][0]
    phases = sorted(bounds.items(), key=lambda kv: kv[1])
    def phase_of(t):
        rel = t - t0
        name = phases[0][0]
        for pname, start in phases:
            if rel >= start:
                name = pname
        return name

    agg = {}
    for t, src, fkt, pl in rows:
        agg.setdefault(phase_of(t), {}).setdefault((src, fkt), []).append(pl)

    print(f"\n  {len(rows)} frames, span {rows[-1][0]-t0:.1f}s")
    for name in ("idle", "camera", "back"):
        if name not in agg:
            continue
        tot = sum(len(v) for v in agg[name].values())
        print(f"    {name:7s} {tot:5d} frames, {len(agg[name]):3d} distinct (src,FktID)")

    idle_keys = set(agg.get("idle", {})) | set(agg.get("back", {}))
    cam = agg.get("camera", {})
    only = {k: v for k, v in cam.items() if k not in idle_keys}
    print(f"\n  (src,FktID) seen ONLY while the camera was active: {len(only)}")
    for (src, fkt), v in sorted(only.items(), key=lambda kv: -len(kv[1])):
        uniq = list(dict.fromkeys(v))
        print(f"    {src:6s} {fkt:8s} n={len(v):3d} uniq={len(set(v)):3d}  {uniq[0][:44]}")
        for u in uniq[1:4]:
            print(f"           also: {u[:44]}")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle", type=int, default=15)
    ap.add_argument("--camera", type=int, default=20)
    ap.add_argument("--back", type=int, default=15)
    ap.add_argument("--out")
    ap.add_argument("--no-analyse", action="store_true")
    args = ap.parse_args(argv[1:])

    total = args.idle + args.camera + args.back
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = args.out or os.path.join(REPO, "captures", f"camera-{stamp}.log")
    os.makedirs(os.path.dirname(out), exist_ok=True)

    print(f"capturing ALL trace frames on {HOST}:{PORT} for {total}s -> {out}")
    print(f"  t=0-{args.idle}s      do not touch anything")
    print(f"  t={args.idle}-{args.idle+args.camera}s    TRIGGER the rear camera and hold it")
    print(f"  t={args.idle+args.camera}-{total}s    release it, do not touch anything")
    print("  (nothing is written to the unit)\n")

    proc = subprocess.Popen(["/bin/sh", "-c", f"exec {NC} {HOST} {PORT}"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, bufsize=0)
    t0 = time.time()
    buf = b""
    nbytes = 0
    with open(out, "wb") as fh:
        try:
            while time.time() - t0 < total:
                r, _, _ = select.select([proc.stdout], [], [], 0.1)
                if not r:
                    continue
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                fh.write(chunk)
                nbytes += len(chunk)
                phase = ("idle" if time.time() - t0 < args.idle
                         else "camera" if time.time() - t0 < args.idle + args.camera
                         else "back")
                if phase != getattr(main, "_phase", None):
                    main._phase = phase
                    if phase == "camera":
                        print("  >>> TRIGGER THE CAMERA NOW <<<")
                    if phase == "back":
                        print("  >>> release the camera now <<<")
        except KeyboardInterrupt:
            pass
        finally:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass

    print(f"\n  wrote {nbytes} bytes")
    if args.no_analyse:
        return 0
    analyse(out, {"idle": 0, "camera": args.idle,
                  "back": args.idle + args.camera})
    print("\n  what to look for: an (src,FktID) that appears ONLY in the camera")
    print("  phase, and any payload resembling a source/sink id pair. That would")
    print("  be the video-source switch, made visible without any framework lib.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
