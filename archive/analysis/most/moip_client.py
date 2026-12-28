#!/usr/bin/env python3
"""MOIP (MOST-over-IP) client for the CIC's TCP server on port 10200.

DECODED STATICALLY from CicHighEceUsaSecond (see docs/research/COMBOX-MOST.md).
Nothing here has been proven to make the server forward bus traffic; the only
car test so far is the ProtocolVersion handshake (got no response, no harm).

SAFETY: by default this is DRY-RUN -- it only prints the bytes it would send.
Actually sending (--send) is an ACTIVE car action on a live MOST-over-IP server:
it needs the user present and an explicit go-ahead for that run, exactly like
every other car action in CLAUDE.md. Sending a register/registry packet puts an
entry on the ring's central registry (transient; removed on disconnect/reboot,
never written to flash -- proven: no persistence paths in the MOIP code).

Wire format (proven):
  header 4 bytes: len16_BE (total incl header, <=0xFFFF) | type8 | subtype8
  body = len-4 bytes.
  type 1 Configuration  subtype 0 DevNewInstance / 1 DevRemoveInstance / 9 DevDeviceRegReady
  type 2 MOSTMessage    type 3 NetworkStatus   type 4 DeviceID
  type 5 SynchChannel   type 6 ProtocolVersion
  ProtocolVersion body (len must be 8): major16_BE minor16_BE
  DevNewInstance body (len must be 8): kind8 (2=REG_DEVICE,5=REG_MODEL) | FBlockID8 | InstID8 | reserved8
  DeviceID body (len must be 6): deviceId16_BE
"""
import argparse, subprocess, sys, time

HOST = "169.254.199.99"
PORT = 10200
NC = "/usr/bin/nc"


def pkt(ptype, subtype, body=b""):
    total = 4 + len(body)
    assert total <= 0xFFFF
    return bytes([total >> 8, total & 0xFF, ptype & 0xFF, subtype & 0xFF]) + body


def protocol_version(major, minor):
    return pkt(6, 0, bytes([major >> 8, major & 0xFF, minor >> 8, minor & 0xFF]))


def dev_new_instance(fblock, inst, kind=2):      # kind 2=REG_DEVICE, 5=REG_MODEL
    return pkt(1, 0, bytes([kind, fblock & 0xFF, inst & 0xFF, 0]))


def dev_remove_instance(fblock, inst, kind=2):
    return pkt(1, 1, bytes([kind, fblock & 0xFF, inst & 0xFF, 0]))


def device_id(dev16):
    return pkt(4, 0, bytes([dev16 >> 8, dev16 & 0xFF]))


def hexdump(b, prefix=""):
    for i in range(0, len(b), 16):
        row = b[i:i + 16]
        h = " ".join("%02x" % c for c in row)
        a = "".join(chr(c) if 32 <= c < 127 else "." for c in row)
        print("%s%04x  %-47s  %s" % (prefix, i, h, a))


def send(payload, hold, save=None):
    """Send payload over nc, keep the socket open `hold` s, capture the reply.
    Uses nc (Python raw sockets to this host are flaky, see connect.py)."""
    # feed payload then keep stdin open for `hold`s so nc does not half-close early
    proc = subprocess.Popen([NC, "-w", str(hold + 4), HOST, str(PORT)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proc.stdin.write(payload)
    proc.stdin.flush()
    try:
        out, _ = proc.communicate(timeout=hold)      # keeps stdin open until timeout, then EOF
    except subprocess.TimeoutExpired:
        proc.stdin.close()
        out, _ = proc.communicate()
    if save:
        open(save, "wb").write(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", default="2.0", help="ProtocolVersion major.minor (default 2.0)")
    ap.add_argument("--register", metavar="FB:INST", help="also send DevNewInstance for FBlockID:InstID (hex)")
    ap.add_argument("--kind", choices=["device", "model"], default="device")
    ap.add_argument("--device-id", metavar="HEX16", help="also send a DeviceID packet first (16-bit, hex)")
    ap.add_argument("--hold", type=int, default=8, help="seconds to keep the socket open reading (default 8)")
    ap.add_argument("--send", action="store_true",
                    help="ACTUALLY send to the car (car action; user present + go-ahead). Default: dry-run.")
    ap.add_argument("--save", help="write raw reply bytes to this file")
    a = ap.parse_args()

    maj, _, minr = a.version.partition(".")
    seq = []
    if a.device_id:
        seq.append(("DeviceID", device_id(int(a.device_id, 16))))
    seq.append(("ProtocolVersion v%s" % a.version, protocol_version(int(maj), int(minr or 0))))
    if a.register:
        fb, _, inst = a.register.partition(":")
        k = 2 if a.kind == "device" else 5
        seq.append(("DevNewInstance %s.%s" % (fb, inst),
                    dev_new_instance(int(fb, 16), int(inst, 16), k)))

    payload = b"".join(p for _, p in seq)
    print("target %s:%d   hold %ds   mode: %s" % (HOST, PORT, a.hold, "SEND" if a.send else "DRY-RUN"))
    for name, p in seq:
        print("  %-28s %s" % (name, " ".join("%02x" % c for c in p)))
    print("payload (%d bytes):" % len(payload))
    hexdump(payload, "  ")

    if not a.send:
        print("\nDRY-RUN: nothing sent. Re-run with --send (user present) to transmit.")
        return
    print("\n--- sending, reading %ds ---" % a.hold)
    t0 = time.time()
    out = send(payload, a.hold, a.save)
    print("got %d bytes in %.1fs%s" % (len(out), time.time() - t0,
                                       (" -> " + a.save) if a.save else ""))
    if out:
        hexdump(out)


if __name__ == "__main__":
    main()
