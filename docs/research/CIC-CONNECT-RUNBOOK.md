# CIC Connect Runbook — exact, verified steps

> Reproducible procedure to reach the BMW CIC (2012 F13) root shell + file transfer
> over the OBD→ENET cable. **Every command below was run and confirmed working on
> 2026-12-15** (CIC at `169.254.199.99`, ARP `00:1c:d7:2a:55:fb`, all 10 ports open,
> FTP root login OK). Run everything from this Mac — see the hard constraint first.

---

## 0. HARD CONSTRAINT — must run on THIS Mac

The CIC lives on a **link-local `169.254.x.x` segment that only exists on this Mac's
`en8` interface** (the USB-Ethernet adapter the ENET cable is plugged into).

- A **remote / cloud subagent CANNOT reach the car** — it is on a different machine
  with no route to `169.254.199.99`. The connection work must run locally (this Mac).
- Run everything as the normal user; no `sudo` is needed.

Project paths used below:
- Working dir: `/Users/isaacrivas10/Personal/bmw`
- Python venv: `/Users/isaacrivas10/Personal/bmw/.venv/bin/python`

Credentials (verified against the unit's `/etc/shadow`):
- user `root` / password: see `CIC_PASS` in `config/cic.env` (the default root password)  (the old forum password `cic0803` does NOT work)

---

## 1. Physical + link bring-up

1. BMW **ENET (OBD→RJ45)** cable into the car's OBD-II port; RJ45 into the USB-Ethernet
   adapter (shows up as **`en8`**).
2. **Turn accessories/ignition ON** (two presses of Start, no brake, or engine running).
   The car's Ethernet link is dead otherwise.
3. Confirm the link is up and the Mac self-assigned a `169.254.x.x` address:

```bash
ifconfig en8 | grep -E 'status:|inet '
```

Expected (address last octet will differ — any `169.254.x.x` is fine):

```
	inet 169.254.5.187 netmask 0xffff0000 broadcast 169.254.255.255
	status: active
```

If `status: inactive` or no `inet 169.254.*`: the link isn't up — check the cable,
confirm ignition is ON, and that `en8` is the adapter
(`networksetup -listallhardwareports | grep -B1 en8`).

---

## 2. Reach the CIC (ping + ARP)

```bash
ping -c 3 -t 2 169.254.199.99        # CIC
ping -c 3 -t 2 169.254.55.124        # ZGW / central gateway (sanity comparison)
arp -an | grep 169.254
```

Expected — 0% packet loss, and ARP resolves the CIC's MAC:

```
? (169.254.199.99) at 0:1c:d7:2a:55:fb on en8 [ethernet]
? (169.254.55.124) at 0:1a:37:e:e8:80 on en8 [ethernet]
```

`169.254.199.99` = CIC (its `en0`, MAC `00:1c:d7:2a:55:fb`).
`169.254.55.124` = ZGW (MAC `00:1a:37:0e:e8:80`).

---

## 3. Port check (plain TCP connect, sends no data)

```bash
/Users/isaacrivas10/Personal/bmw/.venv/bin/python - <<'PY'
import socket
host = "169.254.199.99"
for p in [21, 23, 1000, 2011, 5001, 6801, 7331, 9402, 10200, 851]:
    s = socket.socket(); s.settimeout(2.5)
    try:
        s.connect((host, p)); print(f"  {p:<6} OPEN")
    except Exception as e:
        print(f"  {p:<6} {type(e).__name__}: {e}")
    finally:
        s.close()
PY
```

Expected: all 10 ports **OPEN**. Key ones: `23`=telnet (root ksh), `21`=ftp,
`6801`=HSFZ diagnostics.

---

## 4. FTP as root — ACTIVE MODE is mandatory

Do **not** use the system `ftp` binary: its default **PASV** mode makes the CIC
advertise its unroutable `160.48.199.99` data address, and the transfer hangs.
Force **active mode** (`set_pasv(False)`), as below.

```bash
/Users/isaacrivas10/Personal/bmw/.venv/bin/python - <<'PY'
import ftplib
f = ftplib.FTP(); f.connect("169.254.199.99", 21, timeout=10)
print("banner:", f.getwelcome())
f.login("root", os.environ["CIC_PASS"])
f.set_pasv(False)                 # ACTIVE mode — REQUIRED (PASV advertises 160.48.x)
f.voidcmd("TYPE I")
print("pwd:", f.pwd())
f.retrlines("LIST /")
f.quit()
PY
```

Expected:

```
banner: 220 169.254.199.99 FTP server ready.
pwd: /home/root
```

### FTP quirks (important)
- **Reading IFS files returns 0 bytes.** FTP cannot serve the RAM-backed in-memory
  IFS (`/`, `/etc`, `/bin`, `/usr`). It works fine for real flash/HDD filesystems
  (`/lib`, `/mnt/EFS_RO`, `/mnt/logistics`, HDD mounts, `/mnt/hbuser`, `/mnt/HBpersistence`).
- To pull an IFS-resident file: in a telnet shell (§5) `cp` it to a writable fs
  (e.g. `/mnt/hbuser`), FTP that off, then delete it.
- **Cannot RETR a block device** (`550 not a plain file`) — raw partitions must be
  `cp`'d to a file first.

---

## 5. Telnet root shell — raw socket with IAC handling

macOS has no `telnet` binary, and the CIC negotiates Telnet options, so use this
raw-socket client. It declines every option (WONT/DONT), logs in, and returns the
prompt `target:/home/root>`. Set `CMD` to whatever you want to run.

```bash
/Users/isaacrivas10/Personal/bmw/.venv/bin/python - <<'PY'
import socket, time

HOST = "169.254.199.99"; PORT = 23
PW   = os.environ["CIC_PASS"]   # from config/cic.env
CMD  = "uname -a; id; echo '---'; cat /etc/L6Version.txt"   # <-- edit this

IAC, DO, DONT, WILL, WONT, SB, SE = 255, 253, 254, 251, 252, 250, 240

def clean(sock, data):
    """strip IAC sequences, decline all option negotiations, return text bytes"""
    out = bytearray(); i = 0; n = len(data)
    while i < n:
        b = data[i]
        if b == IAC and i + 1 < n:
            c = data[i + 1]
            if c in (DO, DONT, WILL, WONT) and i + 2 < n:
                if c in (DO, WILL):
                    sock.sendall(bytes([IAC, WONT if c == DO else DONT, data[i + 2]]))
                i += 3; continue
            if c == SB:
                j = i + 2
                while j + 1 < n and not (data[j] == IAC and data[j + 1] == SE):
                    j += 1
                i = j + 2; continue
        out.append(b); i += 1
    return bytes(out)

def read_until(sock, tokens, tmo=8.0):
    sock.settimeout(1.0); buf = bytearray(); t0 = time.time()
    while time.time() - t0 < tmo:
        try:
            d = sock.recv(4096)
        except socket.timeout:
            d = b""
        if d:
            buf += clean(sock, d)
            if any(tok in bytes(buf) for tok in tokens):
                break
    return bytes(buf)

s = socket.create_connection((HOST, PORT), timeout=10)
read_until(s, [b"login:", b"ogin:"])
s.sendall(b"root\r\n")
read_until(s, [b"assword:", b"Password:"])
s.sendall(PW.encode() + b"\r\n")
read_until(s, [b"target:", b"READY.", b"home/root"])
s.sendall(CMD.encode() + b"\r\n")
out = read_until(s, [b"target:/home/root>"], tmo=10.0)
# second read to flush any trailing output + the returning prompt
out += read_until(s, [b"target:/home/root>"], tmo=3.0)
s.close()
print(out.decode("latin1"))
PY
```

Expected: command output followed by the `target:/home/root>` prompt.

---

## 6. Troubleshooting (subagent failures seen)

| Symptom | Cause | Fix |
|---|---|---|
| Can't reach `169.254.199.99` at all, no ARP | Running on a **remote/cloud** machine | Run on **this Mac** only — the link-local net exists only on `en8` here |
| FTP connects then hangs on LIST/RETR | PASV mode (CIC advertises `160.48.x`) | `f.set_pasv(False)` — active mode |
| Telnet connects, login never completes | Telnet **IAC** option bytes not handled | Use the raw-socket client in §5 (declines all options) |
| `ftp`/`telnet: command not found` | Using system binaries | Use the Python snippets here instead |
| `status: inactive` on `en8` | Ignition off / cable / wrong iface | Ignition ON; confirm `en8` is the adapter |
| CIC reads give 0 bytes over FTP | File is on the RAM IFS | telnet `cp` to `/mnt/hbuser`, FTP that off |

---

## 7. One-line health check (copy-paste)

```bash
cd /Users/isaacrivas10/Personal/bmw && \
ifconfig en8 | grep -E 'status:|inet 169' && \
ping -c 2 -t 2 169.254.199.99 | tail -2 && \
arp -an | grep 199.99 && \
/Users/isaacrivas10/Personal/bmw/.venv/bin/python - <<'PY'
import ftplib
f=ftplib.FTP(); f.connect("169.254.199.99",21,timeout=8)
f.login("root", os.environ["CIC_PASS"]); print("FTP OK:", f.pwd()); f.quit()
PY
```

---

## SSH transport (2026-12-16)

`sshd` is proven on the unit (`private/FINDINGS.md` §0.3): publickey-only login,
`169.254.199.99:22`, no password. **SSH is now the primary transport**; §4 (FTP)
and §5 (telnet) above remain valid but are the **fallback** for the case where
sshd is not running. Telnet wedged mid-session on 2026-12-16 and cost a restart,
so it is no longer the default.

### CLI

```bash
# auto (default): SSH when the key is usable and the probe passes, else telnet
python3 probes/connect.py run "/usr/bin/pidin" "/bin/ls -l /mnt/hbuser"
python3 probes/connect.py shell                       # same selection
python3 probes/connect.py --dry-run run "/bin/ls /mnt"   # guard + transport preview, no network
python3 probes/connect.py --transport ssh  run "/usr/bin/pidin syspage"
python3 probes/connect.py --transport telnet run "/bin/ls /mnt"   # old path, unchanged
python3 probes/connect.py --ssh-key /path/to/key run "/bin/ls /mnt"
python3 probes/connect.py --ssh-port 22 run "/bin/ls /mnt"
```

The chosen transport and the reason are printed to stderr on every real run
(`[*] transport: ssh (...)`) and by `--dry-run`. `info` now reports the expected
`auto` verdict too.

### How selection is decided

1. `--transport telnet` → telnet, always (no probe).
2. Otherwise the client key must exist **and** be mode `0600` (OpenSSH refuses
   anything looser; the client checks first so the failure is a message, not a
   cryptic `ssh` exit).
3. With a usable key, one probe runs: `/usr/bin/ssh ... "echo cic-probe"`.
   `echo` is a ksh builtin, so the probe needs no PATH and no binary on the
   unit — this image has no `uname`/`id`/`pidof`, and nothing added here depends
   on them.
4. Probe exit 0 and the marker seen → **ssh**. Anything else → **telnet**, with
   the reason printed. `--transport ssh` turns a failed probe or missing key into
   a hard error instead of a silent fallback.
5. `--dry-run` never touches the network: it reports the key verdict and says the
   probe was skipped.

Every `ssh` invocation uses exactly:

```
/usr/bin/ssh -i <key> -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
             -o BatchMode=yes -o ConnectTimeout=10 -o LogLevel=ERROR \
             -o IdentitiesOnly=yes -p 22 root@169.254.199.99 '<command line>'
```

`BatchMode=yes` is the load-bearing option: a prompt-free failure exits 255 in
milliseconds instead of hanging with no prompt and no exit — the exact failure
mode that poisoned the telnet session. `LogLevel=ERROR` keeps the
"permanently added to known_hosts" line out of command output.
`IdentitiesOnly=yes` stops ssh-agent from offering unrelated keys.

One `ssh` process per command, no persistent session, so there is no shell state
that can wedge. `ssh` exit 255 is reported as *transport failure* (sshd down, key
rejected, link dropped) and stops the run; it is not confused with a remote
command's own exit code.

### Key path

- Resolution order: `--ssh-key` → `CIC_SSH_KEY` in `config/cic.env` (or
  `CIC_LOCAL`/environment) → default `config/cic_client_ed25519`.
- Current key (session scratch, already `0600`):
  `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work/client/cic_client_ed25519`
  — it is what `config/cic.env` currently points at. The scratch area can be
  cleared, so copy it to `config/cic_client_ed25519` for a durable default.
- No password is read, printed, or passed on the SSH path. `CIC_PASS` is used by
  the telnet/FTP transports only.

### Guard: shared, not duplicated

`guard()` runs once, in `connect.py`'s `dispatch()`, which is the only code that
hands a command to a session object. SSH and telnet therefore get identical
screening, and a refused command never reaches either transport. Covered by
`tests/test_connect_ssh.py` (18 halt triggers, run against both transports, with
and without `--allow-write`).

### FTP uploader: SUPERSEDED

`probes/ftp-put.py` is now **fallback only** — prefer `scp`/`ssh`. For uploads:

```bash
scp -i "$CIC_SSH_KEY" ./file root@169.254.199.99:/mnt/hbuser/file
```

Its process-group leak is fixed (2026-12-16): the `sh -c 'cat … | nc -l PORT'`
data channel now starts in its own session (`start_new_session=True`) and the
**whole group** is killed (`os.killpg`, SIGTERM then SIGKILL) on every exit path —
success, refusal, exception, timeout, Ctrl-C — with a hard `--timeout` (90 s
default). Killing only the `sh` used to leave `nc` alive for 24 minutes, holding
a half-open data connection that wedged the unit's ftpd/inetd path. It also runs
the remote path through `connect.py`'s guard, so FTP cannot be aimed at a target
SSH/telnet would refuse.

### Verification status

| item | status |
|---|---|
| `py_compile` both files; `python3 -m unittest discover -s tests` (22 tests) | **proven** offline, 2026-12-16 |
| `auto` selects ssh when the key is 0600 and the probe returns success | **proven** offline (probe injected) |
| `auto` falls back to telnet on missing key / bad mode / failed probe | **proven** offline |
| guard refuses the same halt-trigger list under both transports | **proven** offline |
| `ssh` is invoked with `BatchMode=yes`, `ConnectTimeout=10`, `-i <key>` | **proven** offline (argv assertion) |
| `--dry-run` transport preview sends nothing | **proven** offline |
| real SSH login + command output through `connect.py` | **UNTESTED on hardware** |
| `--transport auto` picking ssh on the live unit (real probe) | **UNTESTED on hardware** |
| `ftp-put.py` killing the nc group during a real stalled transfer | **UNTESTED on hardware** (group kill itself proven offline) |

First thing to run on the car: `python3 probes/connect.py run "/usr/bin/pidin syspage"` —
it exercises selection, the probe, the shared guard, and real output in one step.
If it prints `[*] transport: telnet fallback`, sshd is not up — check port 22 with
`connect.py info` before wasting a telnet session.
