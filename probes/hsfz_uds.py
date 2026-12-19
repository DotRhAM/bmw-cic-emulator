#!/usr/bin/env python3
"""HSFZ (BMW Ethernet) UDS client — READ-ONLY diagnostic reads.

Opens the HSFZ diagnostic channel (TCP 6801) on the central gateway and routes
UDS requests to a target ECU by diagnostic address. Ships a safe, non-destructive
read sequence: TesterPresent + ReadDataByIdentifier of standard identification
DIDs. It never writes, codes, resets, or does security access.

HSFZ frame: [4B payload_len BE][2B control][payload]
  control 0x0001 = diagnostic data   payload = [src][tgt][UDS...]
  control 0x0002 = ack (request echoed back by gateway)

Usage:
  python hsfz_uds.py                         # CIC (0x63) via auto-detected gateway
  python hsfz_uds.py --gw 169.254.55.124 --target 0x63 --src-addr 0xF4
"""
import argparse, socket, subprocess, re, sys, time

def autodetect_src_ip():
    for i in subprocess.check_output(["ifconfig", "-l"], text=True).split():
        if not i.startswith("en"): continue
        txt = subprocess.check_output(["ifconfig", i], text=True)
        if "status: active" in txt:
            m = re.search(r"inet (169\.254\.\d+\.\d+)", txt)
            if m: return m.group(1)
    return None

# standard UDS identification DIDs (all read-only)
DIDS = [
    (0xF190, "VIN"),
    (0xF18C, "ECU serial number"),
    (0xF187, "spare-part number (Sachnummer)"),
    (0xF191, "ECU HW number"),
    (0xF192, "ECU HW part number (supplier)"),
    (0xF193, "ECU HW version"),
    (0xF194, "ECU SW number (supplier)"),
    (0xF195, "ECU SW version"),
    (0xF197, "ECU system name / description"),
    (0xF19E, "ODX file identifier"),
    (0xF1A2, "ODX file version"),
    (0xF18A, "system supplier identifier"),
]
NRC = {0x10:"generalReject",0x11:"serviceNotSupported",0x12:"subFunctionNotSupported",
       0x13:"incorrectMessageLengthOrFormat",0x22:"conditionsNotCorrect",
       0x31:"requestOutOfRange",0x33:"securityAccessDenied",0x7E:"serviceNotSupportedInActiveSession",
       0x7F:"serviceNotSupportedInActiveSession",0x78:"responsePending"}

def recvn(sock, n, deadline):
    buf = b""
    while len(buf) < n:
        sock.settimeout(max(0.1, deadline - time.time()))
        try: chunk = sock.recv(n - len(buf))
        except socket.timeout: return None
        if not chunk: return None
        buf += chunk
    return buf

def read_frame(sock, timeout=3.0):
    dl = time.time() + timeout
    hdr = recvn(sock, 6, dl)
    if not hdr: return None
    plen = int.from_bytes(hdr[0:4], "big"); ctrl = int.from_bytes(hdr[4:6], "big")
    payload = recvn(sock, plen, dl) if plen else b""
    if payload is None: return None
    return ctrl, payload

def send_uds(sock, src, tgt, uds):
    payload = bytes([src, tgt]) + uds
    frame = len(payload).to_bytes(4, "big") + b"\x00\x01" + payload
    sock.sendall(frame)

def do_request(sock, src, tgt, uds, label):
    send_uds(sock, src, tgt, uds)
    # read frames until we get a diagnostic-data response (ctrl 0x0001) for us,
    # skipping acks (0x0002) and responsePending (0x7F .. 0x78)
    deadline = time.time() + 4.0
    while time.time() < deadline:
        fr = read_frame(sock, timeout=max(0.2, deadline - time.time()))
        if not fr:
            print(f"  [{label}] no response (timeout)"); return None
        ctrl, payload = fr
        if ctrl == 0x0002:
            continue  # ack echo
        if ctrl != 0x0001 or len(payload) < 3:
            continue
        rsrc, rtgt, data = payload[0], payload[1], payload[2:]
        if data and data[0] == 0x7F and len(data) >= 3 and data[2] == 0x78:
            continue  # responsePending, keep waiting
        return rsrc, rtgt, data
    print(f"  [{label}] no final response"); return None

def show(label, resp, expect_sid=None, did=None):
    if resp is None: return
    _, _, data = resp
    if not data:
        print(f"  [{label}] empty"); return
    if data[0] == 0x7F:
        svc = data[1] if len(data) > 1 else 0; code = data[2] if len(data) > 2 else 0
        print(f"  [{label}] NEGATIVE svc=0x{svc:02x} nrc=0x{code:02x} ({NRC.get(code,'?')})"); return
    body = data
    if did is not None and len(data) >= 3 and data[0] == 0x62:
        body = data[3:]  # strip 0x62 + 2-byte DID echo
    ascii_s = "".join(chr(c) if 32 <= c < 127 else "." for c in body)
    print(f"  [{label}] OK  hex={body.hex()}  ascii='{ascii_s}'")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gw"); ap.add_argument("--target", default="0x63")
    ap.add_argument("--src-addr", default="0xF4")
    ap.add_argument("--sweep", help="hex range START:END of DIDs to read, e.g. F100:F1FF")
    a = ap.parse_args()
    tgt = int(a.target, 0); src_addr = int(a.src_addr, 0)
    src_ip = autodetect_src_ip()
    if not src_ip:
        print("[!] no active 169.254.x.x car interface (ignition on?)"); sys.exit(1)
    gw = a.gw or "169.254.55.124"

    print(f"[*] HSFZ TCP {gw}:6801  tester=0x{src_addr:02x} -> target=0x{tgt:02x}  (via {src_ip})")
    s = socket.socket(); s.settimeout(5)
    try: s.bind((src_ip, 0))
    except OSError: pass
    try:
        s.connect((gw, 6801))
    except Exception as e:
        print(f"[!] connect failed: {e}"); sys.exit(1)
    print("[+] connected")
    # drain any greeting
    s.settimeout(0.5)
    try:
        g = s.recv(256)
        if g: print(f"    greeting: {g.hex()}")
    except socket.timeout: pass

    # 1) TesterPresent -> proves routing to the CIC
    show("TesterPresent", do_request(s, src_addr, tgt, bytes([0x3E, 0x00]), "TesterPresent"))

    if a.sweep:
        lo, hi = (int(x, 16) for x in a.sweep.split(":"))
        print(f"[*] sweeping ReadDataByIdentifier {lo:04X}..{hi:04X} (read-only; printing positives)")
        hits = 0
        for did in range(lo, hi + 1):
            uds = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
            resp = do_request(s, src_addr, tgt, uds, f"{did:04X}")
            if resp is None: continue
            _, _, data = resp
            if not data or data[0] == 0x7F:
                continue  # negative / unsupported -> skip quietly
            body = data[3:] if (len(data) >= 3 and data[0] == 0x62) else data
            ascii_s = "".join(chr(c) if 32 <= c < 127 else "." for c in body)
            print(f"  {did:04X}  hex={body.hex()}  ascii='{ascii_s}'")
            hits += 1
        print(f"[*] sweep done: {hits} supported DID(s).")
    else:
        # standard identification DIDs
        for did, name in DIDS:
            uds = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
            show(f"{name} ({did:04X})", do_request(s, src_addr, tgt, uds, name), did=did)
            time.sleep(0.05)

    s.close()
    print("[*] done (read-only).")

if __name__ == "__main__":
    main()
