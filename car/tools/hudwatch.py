#!/usr/bin/env python3
"""Watches whether the CIC restarts:  hudwatch.py SECONDS LOG [HOST PORT]

Listens to the trace port (receive only) and notes the unit's own running time next to the Mac's clock, once a second.
Prints only what matters: silences over 3 s, and a running time that jumped back (= the CIC's computer restarted)."""
import re
import subprocess
import sys
import threading
import time

STAMP = re.compile(rb"(\d+):(\d\d):(\d\d)\.(\d+)\]")
state = {"up": None, "at": 0.0}


def reader(host, port, end):
    while time.time() < end:
        p = subprocess.Popen(["nc", *(["-G", "3"] if sys.platform == "darwin" else []), host, port], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        state["p"] = p
        for line in p.stdout:
            m = STAMP.search(line)
            if m:
                h, mi, s, _ = map(int, m.groups())
                state["up"], state["at"] = h * 3600 + mi * 60 + s, time.time()
        p.wait()
        time.sleep(1)


def main():
    if len(sys.argv) not in (3, 5):
        sys.exit(__doc__)
    end = time.time() + float(sys.argv[1])
    host, port = sys.argv[3:5] if len(sys.argv) == 5 else ("169.254.199.99", "7331")
    log = open(sys.argv[2], "a", buffering=1)

    def say(text, loud=True):
        line = time.strftime("%H:%M:%S ") + text
        log.write(line + "\n")
        if loud:
            print(line, flush=True)
    threading.Thread(target=reader, args=(host, port, end), daemon=True).start()
    last, quiet, resets, begun = None, False, 0, time.time()
    say("watching")
    while time.time() < end:
        time.sleep(1)
        up, age = state["up"], time.time() - (state["at"] or begun)
        if age > 6 and state.get("p") and time.time() - state.get("kick", 0) > 6:
            state["kick"] = time.time()                     # a restarted unit never closes the old connection: open a new one
            state["p"].kill()
        if age > 3 and not quiet:
            quiet = True
            say("SILENT, last running time %s" % up)
        if up is not None and age <= 3:
            if quiet:
                quiet = False
                say("heard again, running time %d:%02d" % divmod(up, 60))
            if last is not None and up < last - 2:
                resets += 1
                say("RESTARTED: running time went from %d:%02d to %d:%02d" % (*divmod(last, 60), *divmod(up, 60)))
            if last is None:
                say("running time %d:%02d" % divmod(up, 60))
            last = up
            say("up %d:%02d" % divmod(up, 60), False)
    p = state.get("p")
    if p:
        p.kill()
    say("finished: %d restart(s), running time %s" % (resets, "unknown" if last is None else "%d:%02d" % divmod(last, 60)))


if __name__ == "__main__":
    main()
