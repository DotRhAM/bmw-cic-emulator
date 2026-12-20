#!/usr/bin/env python3
"""Trace port contention test — does :7331 accept two readers at once?

This decides a structural question in the supervisor design:

  * if the trace port is a BROADCAST tap, every worker may connect directly
    and read input; the supervisor stays out of the data path.
  * if it is EXCLUSIVE (first reader wins), the supervisor MUST be the sole
    reader and distribute events to workers over its own IPC.

Getting this wrong in the other direction means a worker that silently sees
no input, or two components eating each other's events.

It sends nothing to the unit: two plain TCP connections to the trace port,
counting lines. Touch the knob / pad while it runs so there is traffic to
count.

Usage:
  python probes/trace-contention.py                 # 30 s, prints instructions
  python probes/trace-contention.py --seconds 60
  python probes/trace-contention.py --burst up      # label what you will press
"""
import argparse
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
# Frames we care about: same filter used for the captures in private/captures/.
FILTER = re.compile(r"E5:01|CF:01")

INSTRUCTIONS = {
    "up":    "press UP repeatedly (the 4-way pad, not the knob)",
    "down":  "press DOWN repeatedly",
    "left":  "press LEFT repeatedly",
    "right": "press RIGHT repeatedly",
    "press": "press the knob in repeatedly",
    "rotate": "rotate the knob, left and right, slowly",
    "any":   "press the pad in any direction, and rotate the knob",
}


class Reader:
    def __init__(self, tag):
        self.tag = tag
        self.proc = subprocess.Popen(
            ["/bin/sh", "-c", f"exec {NC} {HOST} {PORT}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, bufsize=0,
        )
        self.buf = b""
        self.lines = 0
        self.bytes = 0

    def pump(self):
        got = False
        while True:
            r, _, _ = select.select([self.proc.stdout], [], [], 0)
            if not r:
                break
            chunk = os.read(self.proc.stdout.fileno(), 65536)
            if not chunk:
                break
            self.bytes += len(chunk)
            self.buf += chunk
            got = True
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            if FILTER.search(line.decode("latin-1", "replace")):
                self.lines += 1
        return got

    def stop(self):
        self.proc.kill()
        try:
            self.proc.wait(timeout=2)
        except Exception:
            pass


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--burst", default="any", choices=sorted(INSTRUCTIONS))
    args = ap.parse_args(argv[1:])

    a = Reader("A")
    time.sleep(1.0)          # stagger, so a race does not hide an exclusive tap
    b = Reader("B")

    print(f"two readers on {HOST}:{PORT} for {args.seconds}s")
    print(f"  when I say go: {INSTRUCTIONS[args.burst]}")
    print("  counting input frames only (E5:01 / CF:01), so HMI chatter is ignored\n")

    t0 = time.time()
    try:
        while time.time() - t0 < args.seconds:
            a.pump()
            b.pump()
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        a.stop()
        b.stop()

    print(f"  reader A: {a.lines} input frames, {a.bytes} bytes")
    print(f"  reader B: {b.lines} input frames, {b.bytes} bytes")

    if a.lines == 0 and b.lines == 0:
        print("\n  VERDICT: no traffic seen. Nothing was pressed, or the port is dead.")
    elif a.lines and b.lines and min(a.lines, b.lines) * 3 >= max(a.lines, b.lines):
        print("\n  VERDICT: BROADCAST tap -- both readers saw comparable traffic.")
        print("           Workers may read input directly; supervisor need not relay.")
    elif a.lines and b.lines:
        print("\n  VERDICT: PARTIAL/UNEVEN -- both connected but counts differ a lot.")
        print("           Re-run; if it repeats, treat as unreliable and have the")
        print("           supervisor relay input itself.")
    else:
        print("\n  VERDICT: EXCLUSIVE -- only one reader got traffic.")
        print("           The supervisor must be the sole reader and distribute.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
