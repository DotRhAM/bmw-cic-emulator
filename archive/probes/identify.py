#!/usr/bin/env python3
"""BMW vehicle identification over the ENET/OBD Ethernet link (HSFZ + DoIP).

Sends the standard vehicle-identification request as a broadcast out the car
interface and parses the gateway's reply (VIN, gateway MAC, diagnostic address).
Read-only: it asks "who are you?" and changes nothing on the car.

WORKS on the 2012 F13 (CIC-era) via a BMW ENET (OBD->RJ45) cable. The car's
Ethernet link only comes up once accessories/ignition are ON.

Usage:
  python identify.py                 # auto-detect the active USB-Ethernet iface
  python identify.py --src 169.254.196.85
  python identify.py --iface en8 --listen 8
"""
import argparse, socket, subprocess, sys, time, select, re


def iface_ipv4(iface):
    try:
        out = subprocess.check_output(["ifconfig", iface], text=True)
    except Exception:
        return None
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def autodetect_src():
    """Pick an active interface holding a link-local 169.254.x.x address
    (what the Mac self-assigns on the car link). Skip Wi-Fi/primary."""
    out = subprocess.check_output(["ifconfig", "-l"], text=True).split()
    cands = []
    for i in out:
        if not i.startswith("en"):
            continue
        txt = subprocess.check_output(["ifconfig", i], text=True)
        if "status: active" not in txt:
            continue
        m = re.search(r"inet (169\.254\.\d+\.\d+)", txt)
        if m:
            cands.append((i, m.group(1)))
    return cands[0] if cands else (None, None)


def hexdump(b):
    rows = []
    for i in range(0, len(b), 16):
        c = b[i:i + 16]
        rows.append(f"    {i:04x}  " + " ".join(f"{x:02x}" for x in c).ljust(47) +
                    "  " + "".join(chr(x) if 32 <= x < 127 else "." for x in c))
    return "\n".join(rows)


def parse_hsfz_ident(payload: bytes):
    """HSFZ ident payload: DIAGADR<addr>BMWMAC<12hex>BMWVIN<17>."""
    t = payload.decode("ascii", "ignore")
    out = {}
    m = re.search(r"DIAGADR([0-9A-Fa-f]+)BMWMAC([0-9A-Fa-f]{12})BMWVIN([A-HJ-NPR-Z0-9]{17})", t)
    if m:
        out["diag_addr"] = m.group(1)
        mac = m.group(2)
        out["gw_mac"] = ":".join(mac[i:i + 2] for i in range(0, 12, 2))
        out["vin"] = m.group(3)
    else:
        m2 = re.search(r"[A-HJ-NPR-Z0-9]{17}", t)
        if m2:
            out["vin"] = m2.group(0)
    return out


HSFZ_IDENT = [bytes.fromhex("000000000011"), bytes.fromhex("000000000012")]
DOIP_IDENT = bytes([0x02, 0xFD, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00])
BCASTS = ["169.254.255.255", "255.255.255.255"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", help="source IPv4 of the car interface")
    ap.add_argument("--iface", help="car interface name, e.g. en8")
    ap.add_argument("--listen", type=float, default=8.0)
    a = ap.parse_args()

    src = a.src or (iface_ipv4(a.iface) if a.iface else None)
    if not src:
        iface, src = autodetect_src()
        if src:
            print(f"[*] auto-detected car interface {iface} -> {src}")
    if not src:
        print("[!] no active 169.254.x.x interface found. Is the ENET cable plugged in "
              "and the car's ignition ON? (check: ifconfig en8)")
        sys.exit(1)

    def mk(port):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((src, port))          # bind well-known port -> egress on car iface, catch replies
        s.setblocking(False)
        return s

    s6811, s13400 = mk(6811), mk(13400)

    def blast():
        for b in BCASTS:
            for pkt in HSFZ_IDENT:
                try: s6811.sendto(pkt, (b, 6811))
                except OSError: pass
            try: s13400.sendto(DOIP_IDENT, (b, 13400))
            except OSError: pass

    print(f"[*] src={src}  querying vehicle identity (HSFZ 6811 / DoIP 13400)...")
    blast()
    end = time.time() + a.listen
    nxt = time.time() + 2.5
    found = {}
    while time.time() < end:
        if time.time() >= nxt:
            blast(); nxt = time.time() + 2.5
        r, _, _ = select.select([s6811, s13400], [], [], 0.4)
        for s in r:
            try: data, addr = s.recvfrom(4096)
            except BlockingIOError: continue
            if addr[0] == src:
                continue
            port = s.getsockname()[1]
            if addr[0] in found:
                continue
            found[addr[0]] = (port, data)
            info = parse_hsfz_ident(data[6:]) if port == 6811 else {}
            print(f"\n[+] reply from {addr[0]}:{addr[1]} (UDP {port}, {len(data)} bytes)")
            if info.get("vin"):
                print(f"    VIN         {info['vin']}")
            if info.get("gw_mac"):
                print(f"    gateway MAC {info['gw_mac']}")
            if info.get("diag_addr"):
                print(f"    diag addr   0x{info['diag_addr']}")
            print(hexdump(data))
    if not found:
        print("[!] no reply. Confirm ignition is ON and the link is up (ifconfig en8 -> status: active).")
    else:
        print(f"\n[*] gateway(s): {', '.join(found)}")


if __name__ == "__main__":
    main()
