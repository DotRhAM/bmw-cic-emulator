#!/usr/bin/env python3
"""Read-only TCP connect probe of a host on the car network.

Just completes TCP handshakes and tries to read any banner WITHOUT sending
anything. Used against the central gateway (ZGW) discovered by identify.py.

Usage:
  python portscan.py 169.254.55.124
  python portscan.py 169.254.55.124 --src 169.254.196.85 --ports 6801,6811,22,23,21
"""
import argparse, socket, subprocess, re, sys

# default ports of interest on a BMW car network
DEFAULT = [6801, 6811, 22, 23, 21, 13400, 80, 443, 2323]
LABELS = {6801: "HSFZ diag (TCP)", 6811: "HSFZ ident", 22: "ssh", 23: "telnet",
          21: "ftp", 13400: "DoIP", 80: "http", 443: "https", 2323: "telnet-alt"}


def autodetect_src():
    out = subprocess.check_output(["ifconfig", "-l"], text=True).split()
    for i in out:
        if not i.startswith("en"):
            continue
        txt = subprocess.check_output(["ifconfig", i], text=True)
        if "status: active" in txt:
            m = re.search(r"inet (169\.254\.\d+\.\d+)", txt)
            if m:
                return m.group(1)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("host")
    ap.add_argument("--src")
    ap.add_argument("--ports", help="comma-separated list; default = common BMW ports")
    ap.add_argument("--timeout", type=float, default=2.0)
    a = ap.parse_args()

    ports = [int(p) for p in a.ports.split(",")] if a.ports else DEFAULT
    src = a.src or autodetect_src()

    print(f"[*] probing {a.host} (src={src or 'default route'})")
    for p in ports:
        s = socket.socket(); s.settimeout(a.timeout)
        if src:
            try: s.bind((src, 0))
            except OSError: pass
        try:
            s.connect((a.host, p))
            s.settimeout(1.0)
            try: banner = s.recv(64)
            except Exception: banner = b""
            msg = f"OPEN" + (f"  banner={banner[:40]!r}" if banner else "")
            print(f"  {p:5d} {LABELS.get(p,''):18s} {msg}")
        except Exception as e:
            print(f"  {p:5d} {LABELS.get(p,''):18s} {type(e).__name__}")
        finally:
            s.close()


if __name__ == "__main__":
    main()
