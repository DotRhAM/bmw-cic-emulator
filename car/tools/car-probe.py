#!/usr/bin/env python3
"""Read-only inventory probe for the CIC unit — scripted, no binaries, no writes.

Everything here goes through car/tools/connect.py, so the CLAUDE.md
halt-trigger guard applies to every command. Nothing is written to the unit:
only `ls`, `cat` of read-only files, and `pidin`.

Why this exists: several open questions are answerable without shipping any
SH4 code, and each one changes a design decision:

  1. /dev/videoctrl, /dev/layermanager, /dev/mme, /dev/snd, /dev/dspipc,
     /dev/ipc  -- do the resource managers we plan to drive actually exist,
     with what permissions, on the live unit (vs. the 2026-12-15 dump)?
  2. io-audio's own command line -- it names the playback streams
     (FABSDS / FABNavi / FABSys1 / FABSys2 / FABDMB). That is the audio
     device list for any future USB-audio work, taken from the unit itself.
  3. is the `mme` media service running, and what is in /dev/mme (never
     captured before) -- decides whether the media engine is even reachable.
  4. MOST device list (/dev/mlb) -- a candidate way to detect whether a
     multimedia Bluetooth gateway (Combox) is fitted, which decides whether
     AA audio must go over USB at all.
  5. A fresh full `pidin` -- the single most useful artefact for every later
     question (who owns which device, what is running, what restarts).

What it does NOT do: no devctl, no open() of a device that could block, no
kmem read, nothing that can change state.

Usage:
  python car/tools/car-probe.py                 # run the whole inventory
  python car/tools/car-probe.py --dry-run       # show the commands, send nothing
  python car/tools/car-probe.py --out FILE      # where to keep the raw log
"""
import argparse
import datetime
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "connect.py")
_d = HERE
while not os.path.isfile(os.path.join(_d, "emulator", "paths.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "emulator")); import paths

# Read-only commands only. Each is (label, command). `ls -l /dev` needs no
# extra tools; the unit's /bin/ls supports -l (verified in the 2026-12-15 dump).
COMMANDS = [
    ("dev-nodes",      "/bin/ls -l /dev"),
    ("dev-snd",        "/bin/ls -l /dev/snd"),
    ("dev-mme",        "/bin/ls -l /dev/mme"),
    ("dev-mlb",        "/bin/ls -l /dev/mlb"),
    ("dev-dspipc",     "/bin/ls -l /dev/dspipc"),
    ("dev-ipc",        "/bin/ls -l /dev/ipc"),
    ("boot-script",    "/bin/cat /proc/boot/.script"),
    ("pidin",          "/usr/bin/pidin"),
    ("pidin-syspage",  "/usr/bin/pidin syspage"),
]

# What we are looking for, checked locally after the run. (label, needle, why)
EXPECT = [
    ("/dev/videoctrl",   "videoctrl",   "video input select lives here (7180 analog decoder)"),
    ("/dev/layermanager", "layermanager", "layer show/opacity client API target"),
    ("/dev/dspipc",      "dspipc",      "DM642 decode path"),
    ("/dev/mme",         "mme",         "BMW media service node (never captured before)"),
    ("/dev/snd",         "snd",         "ALSA / io-audio devices"),
    ("/dev/mlb",         "mlb",         "MOST ring -- Combox detection candidate"),
    ("FABSDS",           "FABSDS",      "io-audio playback stream name"),
    ("FABNavi",          "FABNavi",     "io-audio playback stream name"),
    ("mme daemon",       "mme",         "media service running?"),
    ("layermanager proc", "layermanager", "compositor running?"),
    ("dev-videoctrl proc", "videoctrl",  "video resource manager running?"),
]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args(argv[1:])

    if args.dry_run:
        print("read-only commands that would be sent through connect.py's guard:")
        for label, cmd in COMMANDS:
            print(f"  {label:16s} {cmd}")
        return 0

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = args.out or os.path.join(paths.CAPTURES, f"car-probe-{stamp}.log")
    os.makedirs(os.path.dirname(out), exist_ok=True)

    argv_cmds = []
    for _label, cmd in COMMANDS:
        argv_cmds.append(cmd)

    print(f"probing the unit (read-only) -> {out}")
    proc = subprocess.run(
        [sys.executable, CONNECT, "run", *argv_cmds],
        capture_output=True, text=True, timeout=args.timeout,
    )
    text = proc.stdout + proc.stderr
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"  raw output: {len(text)} bytes, exit {proc.returncode}")

    low = text.lower()
    print("\n  looking for:")
    for label, needle, why in EXPECT:
        hits = low.count(needle.lower())
        mark = "yes" if hits else "NO "
        print(f"    [{mark}] {label:20s} x{hits:<3d} {why}")

    print("\n  next: read the log for the io-audio command line and the")
    print("        `pidin` table. Nothing here has been written to the unit.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
