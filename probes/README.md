# probes/ — car-network tools that work

Run from the project venv. All current probes are **read-only** recon and use only
the Python stdlib (no pip installs needed yet).

```bash
cd /Users/isaacrivas10/Personal/bmw
./.venv/bin/python probes/identify.py          # find the car + VIN/gateway (HSFZ)
./.venv/bin/python probes/portscan.py 169.254.55.124   # TCP ports on the gateway
./.venv/bin/python car/tools/connect.py info      # live unit: link/ports/ARP (see README-connect.md)
```

## Prereqs
- BMW ENET (OBD→RJ45) cable into the car; RJ45 into the USB-Ethernet adapter (`en8`).
- **Car accessories/ignition ON** — the Ethernet link is dead otherwise.
- Keep the Mac on Wi-Fi (`en0`) so the session shell survives; car is on `en8`.

## What each does
- **identify.py** — broadcasts the HSFZ (UDP 6811) + DoIP (UDP 13400) vehicle-ID
  request out the car interface and parses the reply (VIN, gateway MAC, diag addr).
  Auto-detects the active `169.254.x.x` interface. Confirmed working on the F13.
- **portscan.py** — completes TCP handshakes to a host and reads any banner without
  sending data. Defaults to common BMW ports (6801/6811/22/23/21/13400/80/443).

## Notes / gotchas
- HSFZ: send the ident request **from port 6811** (the scripts do) or you miss the reply.
- No `tcpdump` — passwordless sudo isn't available on this Mac; these use plain UDP/TCP
  sockets instead, which is enough for discovery since we hold a link-local IP.
- See `../FINDINGS.md` for results and next steps.
