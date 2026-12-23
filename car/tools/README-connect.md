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

`guard(cmd) -> (allowed, reason)`. It fails closed: a command is sent only if the guard can classify it with certainty. It
tokenises with `shlex`, splits `;` `&&` `||` `|` `&` and redirects, and classifies each simple command **by its destinations**, never by
the presence of a token, after resolving every destination to one absolute path (`//dev/fs0p3`, `..`, and a relative path after
`cd /abs &&` are resolved; a relative path with an unknown working directory, a glob or `~` is refused). So:

```
cp /dev/fs0p3 /mnt/hbuser/fs0p3.img     ALLOWED  (the documented dump: reads flash)
cp /mnt/hbuser/x /dev/fs0p3             REFUSED  [R3 flash-write]
```

| rule | blocks |
|---|---|
| R0 | what hides the real command: newlines, `$` expansion, backticks, `\`, subshells, braces, shell keywords (`if for while case !`), here-documents, variable assignments, quoted operators, unparseable quoting |
| R1 | `flashit`, `flashctl`, `devf-generic`, `mkqnx6fs`, `chkqnx6fs`, `chkfsys` |
| R2 | `mount` with any argument, `umount` (`mount` alone lists) |
| R3 | any write whose **destination** is `/dev/fs0*` |
| R4 | writes to other raw devices (`/dev/hd*`, `/dev/eeprom`, `/dev/nvram`, `/dev/sysregs`, the emulator's `/dev/fs9*`, ...) |
| R5 | writes, deletes, moves (both ends of `mv`), links (both ends of `ln`) or chmod under `/mnt/HBpersistence`, `/mnt/EFS_RO`, `/mnt/equalizing`, `/mnt/logistics`, `/proc`, or of `/`, `/mnt`, `/bin`, `/sbin`, `/usr`, `/etc`, `/lib`, `/dev` themselves |
| R6 | signals to `CicHighEce*`, `procnto*`, `HmiMain`, `srv-starter*` |
| R7 | `reboot`, `shutdown` (any `*shutdown*`), `poweroff`, `halt` |
| R8 | any other write, unless `--allow-write` |
| R9 | anything it does not know: wrappers (`env`, `exec`, `nohup`, `on`, `nice`, `time`, `xargs`, `eval`, `command`), interpreters (`awk`, `sed`, `perl`), `find` with an action, programs run by path other than the project's reviewed ones (`cicprobe`, shadow's `/tmp/p_mirror` in its fixed form, `/tmp/hudread PID`, `/tmp/hudsend 0xDEVICE PID HMIPID` with `--allow-write` (docs/hud.md), `app.sh install|uninstall|list`), shell scripts other than those |
| R10 | a write whose destination cannot be resolved to one absolute path |
| R11 | the CLAUDE.md section 5 halt-trigger words anywhere in the command, outside the documented read forms (`cat /dev/fs0pN`, `cp /dev/fs0pN <file>`, `dd if=/dev/fs0pN of=<file>`) and the G1 / numeric-kill cases below; `slay` of anything else. One narrow exception: a flash-tool *name* (`mkqnx6fs`, `chkfsys`, ...) inside a path operand of a file reader (`tar`, `cat`, `ls`, `md5`, ...) that is not the command word and not in a redirect, because `cic car dump` reads `/mnt/EFS_RO/opt/bin/mkqnx6fs` as a file; `reboot`/`shutdown`/`poweroff`/`mount -u`/`rm -rf /mnt/` have no exception |
| R12 | `install.sh` / `uninstall.sh` other than `ksh <path>/install.sh --dry-run` (the G2 window is yours: `cic car install` / `uninstall` start these two for you as fixed text past this guard, on the car only from a terminal where you answer the questions; `-y` never on the car) |

`ksh -c '...'` is checked as a command of its own. `--allow-write` only lifts R8. Everything else is always on. `--gate G1` lifts R6 for
exactly `slay -h HmiMain` and `slay -u HmiMain`. **Known gap (accepted):** `kill <numeric pid>` is sent with a warning: the guard cannot
resolve an integer, so check `pidin` first (`CicHighEceUsaRoot` owns `SHUTDOWN_SYSTEM`, killing it reboots the car). The offline tests
`car/tools/test_guard.py` (every known bypass refused, every command of the project's own tools allowed, the gap pinned) and
`test_connect_ssh.py` run in `cic test guard-offline`.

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
