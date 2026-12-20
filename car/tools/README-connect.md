# car/tools/connect.py — one client for the CIC, with the safety guard built in

The unit is at `169.254.199.99` (QNX 6.3.2, SH-4) over the OBD→ENET cable on `en8`.
This is the entry point agents should use. **Read-only unless you pass
`--allow-write`**, and every command is classified by `guard()` before it can be
sent to the car.

```bash
cd /Users/isaacrivas10/Personal/bmw

./.venv/bin/python car/tools/connect.py info          # link + ports + ARP, then exit
./.venv/bin/python car/tools/connect.py run "uname -a" "/usr/bin/pidin | /usr/bin/grep -c proc"
./.venv/bin/python car/tools/connect.py shell         # type at the "cic> " prompt
printf '/bin/ls /mnt/hbuser\n' | ./.venv/bin/python car/tools/connect.py shell
./.venv/bin/python car/tools/connect.py shell -- "/bin/ls /" "mount"
./.venv/bin/python car/tools/connect.py ftp ls /mnt/logistics
./.venv/bin/python car/tools/connect.py ftp get /mnt/logistics/dummy.txt ./dummy.txt
```

## Modes

| mode | what it does |
|---|---|
| `info` | `ifconfig en8`, `nc -z` port check, ARP table. No login, no payload. |
| `run "a" "b"` | guard + send each command, 40-line cap each (`--lines N`), exit 2 if anything was refused. |
| `shell` | line-at-a-time on stdin, output streamed. `shell -- "a" "b"` is a non-interactive list. |
| `ftp ls [path]` / `ftp get <remote> <local>` | active mode only. Read direction. |

Global flags: `--dry-run` (print the verdict, send nothing), `--allow-write`,
`--lines N`, `--timeout S`, `--host`, `--port`.

## The guard (the point of this file)

`guard(cmd) -> (allowed, reason)`. It tokenises with `shlex`, splits pipes/`;`/
redirects, and classifies each simple command **by its destinations** — never by
the presence of a token. So:

```
cp /dev/fs0p3 /mnt/hbuser/fs0p3.img     ALLOWED  (the documented dump: reads flash)
cp /mnt/hbuser/x /dev/fs0p3             REFUSED  [R3 flash-write]
```

| rule | blocks |
|---|---|
| R0 | unparseable quoting — fails closed |
| R1 | `flashit`, `flashctl`, `devf-generic`, `mkqnx6fs`, `chkqnx6fs`, `chkfsys` |
| R2 | `mount -uw` / `mount -u -w` (remounting a flash fs writable) |
| R3 | any write whose **destination** is `/dev/fs0*` |
| R4 | writes to other raw block devices (`/dev/hd*`, `/dev/cd*`, …) |
| R5 | writes/deletes/chmod anywhere under `/mnt/HBpersistence`, `/mnt/EFS_RO`, `/mnt/equalizing`, `/mnt/logistics`, or `rm -rf /` / `/mnt` |
| R6 | `slay`/`kill`/`killall`/`pkill` on `CicHighEce*`, `procnto*`, `HmiMain`, `srv-starter*` |
| R7 | `reboot`, `shutdown`, `poweroff`, `halt` |
| R8 | any other write, unless `--allow-write` |

`--allow-write` only lifts R8. R1–R7 are always on. Numeric-PID `kill` is allowed
but warns: the guard cannot resolve an integer, so check `pidin` first —
`CicHighEceUsaRoot` owns `SHUTDOWN_SYSTEM`, and killing it reboots the car.

Every refusal names its rule and what to do instead, and prints to stderr:
**nothing is transmitted.** Exit code 2.

## Gotchas this file already handles (don't rediscover them)

- **Python sockets are denied local-network access on this Mac.** Every LAN
  `connect()` returns `EHOSTUNREACH` (errno 65) — even to its own interface —
  while `/usr/bin/nc` and `/usr/bin/curl` reach the unit in the same second.
  So the telnet transport is `nc` over a pipe, never a socket.
- **Telnet IAC**: replies `WONT` to every `DO`, `DONT` to every `WILL`, skips
  `SB … SE`, and strips IAC from displayed output.
- **Bare `PATH`**: the session starts with no `PATH`; the helper exports
  `/proc/boot:/bin:/sbin:/usr/bin:/usr/sbin` right after login.
- **No `grep`, `head`, `tail`, `wc`, `uname`, `date`, `id`, `find`, `sed`, `awk`
  or `netstat` in this image** (verified with `ls`). A pipeline ending in
  grep/head/tail/wc is run upstream on the unit and that stage is emulated here,
  so `"/usr/bin/pidin | /usr/bin/grep -c proc"` works. `uname -a` is sent and
  answers `ksh: uname: not found`, with the working identity substitute printed
  (`pidin syspage`, `/proc/boot/.script` → `SYSNAME=nto`).
  Real paths: `pidin=/usr/bin/pidin`, `mount=/bin/mount`, `sloginfo=/bin/sloginfo`,
  `ifconfig=/sbin/ifconfig`.
- **ksh echo pads with NUL bytes** after `\r`; replies are cleaned before display.
- **FTP must be ACTIVE** — its PASV reply advertises the unroutable `160.48.x`.
  `ftplib` + `set_pasv(False)` + `TYPE I` is tried first; because Python is
  denied the local network, it falls back to `curl --ftp-port <en8 ip>` (same
  active mode) with the login in a `0600` config file, never on argv.
- **FTP 0 bytes for the RAM IFS** (`/etc`, `/bin`, `/usr`) and `550 not a plain
  file` for block devices. Workaround: telnet `cp` it to `/mnt/hbuser`, then FTP
  the plain copy — the error message prints that exact recipe.
- FTP paths are relative to `/home/root`; the client uses absolute paths.

## Credentials

Root credentials are read **at run time** from `../FINDINGS.md` (the line marked
"works on both telnet and FTP") or from `CIC_USER`/`CIC_PASS`. They are never
printed, logged, or written: all output passes through `redact()`.

## Prereqs

ENET cable seated, **ignition/accessories ON** (`en8` shows `status: active`),
Mac kept on Wi-Fi so the session survives. `archive/probes/README.md` covers the recon
probes (`identify.py`, `portscan.py`).
