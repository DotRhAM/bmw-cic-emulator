# Live shadow session — runbook (user present)

**What it does:** the emulator's HMI follows what the real CIC reads, live: MOST state + iDrive events from the car, and
`/dev/ipc/ioc/ch4` and `ch2` read as one more reader. **Nothing is sent to the car.**
Architecture and evidence: `car/tools/mirror/notes/mirror.md`. Binding rules: `CLAUDE.md`.

**Status of this runbook: UNTESTED on the car.** Everything here was proven on the Mac and in the emulator only (2026-12-19).

## R. Review note for the car-side binary `car/tools/mirror/build/p_mirror` (CLAUDE.md H7 spirit)

H7 only formally covers binaries that open `/dev/fs0*`, `/dev/sysregs`, `/dev/eeprom` or `/dev/nvram` for writing. `p_mirror` opens none
of them. It is still held to the same standard: reviewed, and shown to be read-only, before it runs on the car.

| what | how it is shown | label |
|---|---|---|
| Opens only `/dev/ipc/ioc/ch%d` with d in 2..8 (default 4 and 2). The path is built from an integer checked to be in range | source `ro_open()`; binary strings: the only `/dev/` string is `/dev/ipc/ioc/ch%d` | proven (audit) |
| Every `open()` passes `O_RDONLY\|O_NONBLOCK` (0x80) or, on retry, `O_RDONLY` (0) | disassembly: the `open@plt` address is loaded only in `ro_open`; both `jsr` there have r5 = 0x80 and 0. QNX `fcntl.h`: O_RDONLY 0, O_NONBLOCK 0200 octal | proven (audit) |
| No state-changing call exists in the binary: no `write`, `devctl`, `ioctl`, `fcntl`, `mmap*`, `send*`, `unlink`, `rename`, `mkdir`, `chmod`, `fopen`, `kill`, `spawn/exec`, `ThreadCtl`, `MsgSend*`, `bind/listen` | the import table is a subset of a 27-entry allow-list (read, select, open, close, recv, socket, connect, stdio to stdout) | proven (audit) |
| Does not change dev-ipc blocking mode or priority, for itself or anyone | no `devctl` import at all (the only control surface of dev-ipc, `docs/research/INPUT-OWNERSHIP.md` §3) | proven (audit) |
| One more reader does not disturb the HMI | dev-ipc copies every frame to each client (`docs/research/INPUT-OWNERSHIP.md` §2); `p_ch4` read ch4 on this car while the HMI kept working (LEDGER A23); `ch2`–`ch8` were read on this car in the A26 idle sweep | proven-HW (A23/A26) for ch4 and ch2 with p_ch4; **untested** for p_mirror itself |
| The trace port `:7331` (option `-t`) is only received from | `recv` is imported, `send`/`write` are not | proven (audit) |
| Lifetime | `-s` cap (default 300, max 3600 s); SIGINT/SIGTERM end it; when ssh drops, the next stdout write (at most 5 s later, keep-alive) raises SIGPIPE and it exits | proven in source; exit-on-drop **untested** on the car |
| Writes nothing on the unit except its own stdout | no `fopen`/`write` import; stdio goes to fd 1 only | proven (audit) |
| Runs on QNX 6.3.2 SH4 and records every read | `cic test mirror`: p_mirror ran in the guest against fake-ch4 (`car/tools/mirror/notes/mirror.md` §6) | proven in the emulator |
| Residual risks | (1) dev-ipc behaviour when a client's queue slot fills is not known. p_mirror reads continuously and prints each read immediately; a stalled ssh link would block the stdout write. Only the tap itself would then fall behind (per-client slots). Inferred, not tested. (2) `:7331` may keep a stale slot after an abrupt disconnect (`FINDINGS.md`: "intermittent"). `-t` is optional. | inferred |

Re-run the review on the exact binary you push:
```
python3 car/tools/mirror/audit_p_mirror.py          # expect 'AUDIT PASS' (9 checks)
python3 -m unittest tests.test_mirror         # expect 'OK' (9 tests: the Mac side is receive-only)
shasum -a 256 car/tools/mirror/build/p_mirror        # note the hash; it must equal the one in the audit run
```
The binary that passed the audit on 2026-12-19 has sha256 `91ec13267a7a6487657823365a0d99a5d7e79403e378af88faa3505cc633ddf0` (12,163 B).

## 0. Before the car (Mac only)

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 0.1 | `cd /Users/isaacrivas10/Personal/bmw && sh car/tools/mirror/build.sh` (only if the sources changed) | local | `p_mirror` 12,163 B, `mirror-rx` | build error |
| 0.2 | `python3 car/tools/mirror/audit_p_mirror.py` | local | `AUDIT PASS` | any FAIL: **do not push** |
| 0.3 | `python3 -m unittest tests.test_mirror` | local | `OK` | any failure |
| 0.4 | `ls var/images/cic-mirror.ifs` (else `sh emulator/image/mkimg-mirror.sh`) | local | the image exists | — |
| 0.5 | `pgrep -x qemu-system-sh4 \| wc -l` | local | `< 4` (machine-wide limit for functional runs) | ≥ 4: wait |

## 1. Link and transport (car connected, ignition on)

`KEY` below is the client key from `car/tools/cic.env` (`CIC_SSH_KEY`). Set it once in the shell:
`KEY=$(grep '^CIC_SSH_KEY=' car/tools/cic.env | cut -d= -f2- | tr -d "\"'")`. Never print the key. Never put a password into a command.

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 1.1 | `ifconfig en8 \| grep -E 'status:\|inet 169'` | READ-ONLY (Mac) | `status: active`, an `inet 169.254.x.x` | inactive → see `docs/research/CIC-CONNECT-RUNBOOK.md` §1 |
| 1.2 | `ping -c 2 -t 2 169.254.199.99` | READ-ONLY | 0 % loss | loss |
| 1.3 | `python3 car/tools/connect.py run "/bin/ls /tmp"` | READ-ONLY | a listing via `ssh` | `[*] transport: telnet fallback` → sshd is not running. Starting it is a separate step (`docs/research/SSH-ON-CIC.md`) and needs its own go-ahead |

## 2. Put the tap in RAM

`/tmp` on the unit is `/dev/shmem` (RAM): lost at the next reboot, never read at boot (CLAUDE.md §3).

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 2.1 | `ssh -n -T -i "$KEY" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR root@169.254.199.99 '/bin/ls -l /tmp/p_mirror'` | READ-ONLY | `No such file` (first time) or a previous copy | — |
| 2.2 | `ssh -T -i "$KEY" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR root@169.254.199.99 'cat > /tmp/p_mirror' < car/tools/mirror/build/p_mirror` | **EPHEMERAL** (writes `/tmp` = RAM) | no output | any error |
| 2.3 | same ssh prefix + `'/bin/ls -l /tmp/p_mirror'` | READ-ONLY | size **12163** | other size: run 2.2 again; still wrong → stop |
| 2.4 | same ssh prefix + `'/mnt/EFS_RO/opt/bin/chmod 755 /tmp/p_mirror'` (chmod lives there, `docs/research/SSH-ON-CIC.md` C6; it is executed, nothing in EFS_RO is written) | **EPHEMERAL** (mode of a RAM file) | no output | error |

## 3. Smoke test (10 s, no trace port)

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 3.1 | same ssh prefix with `-n` + `'export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib; /tmp/p_mirror -s 10 -c 4,2' > $TMPDIR/pmir-smoke.txt; head -5 $TMPDIR/pmir-smoke.txt; tail -2 $TMPDIR/pmir-smoke.txt` | EPHEMERAL (runs a binary from /tmp); its I/O is READ-ONLY | `PMIR I start ... note=READ-ONLY`, `PMIR I open ch=4 rc=0 flags=O_RDONLY\|O_NONBLOCK`, `PMIR I open ch=2 rc=0 flags=O_RDONLY\|O_NONBLOCK`, then `PMIR R 4 ...` lines (ch4 runs at ~90 msg/s, `docs/research/INPUT-OWNERSHIP.md`), a few `PMIR R 2 ... 9 12000031007c...`, last line `PMIR I end reason=deadline ch4_reads=… ch2_reads=…` | any `flags=` other than the two read-only forms; the HMI or iDrive reacts differently while it runs (user watches the screen and turns the knob once); a warning on the instrument cluster; no `end` line after 20 s → Ctrl-C |
| 3.2 | turn the knob 2 detents during 3.1 | — | `PMIR R 4` records carrying `e5 01 0c 10` (rotation) | none: not a failure (timing), repeat once |

## 4. Live shadow session

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 4.1 | `cic run --app mirror --mirror car --mirror-seconds 900` | Mac: local. Car: EPHEMERAL (`/tmp/p_mirror -s 900 -c 4,2 -t`, the ONE remote command, checked by `car/tools/connect.py`'s guard before it is sent; stdin of ssh is /dev/null) | window opens; console prints `[mirror] car: start ... note=READ-ONLY`, both `open ... O_RDONLY\|O_NONBLOCK` lines, `trace 127.0.0.1:7331 rc=0`; after ~1-2 min `HMI ready` and `Shadow mode: car state + controller events from car now drive the HMI.` | `REFUSED by the guard`; `car stderr:` with a transport error (check 1.3); any HMI/car anomaly |
| 4.2 | use the real iDrive (rotate, press, pad, BACK) | — | the emulated menu follows the real one (both start on the same entry only if both menus started on it; the mirror forwards events, not absolute menu positions) | — |
| 4.3 | change something visible in the car that is reported over MOST (e.g. lights, outside temperature, time) | — | `var/legacy-runs/emu/run/mirror-sessions/*-car.mirror` grows (M lines); the report at the end lists the functions | — |
| 4.4 | close the window (or F12) | Mac | cic prints the mirror report (fake values replaced, controller events, ch4/ch2 counts) and `mirror session: …` | — |

Trace port: `-t` reads `:7331` on the car's loopback. `FINDINGS.md` reports `:7331` as intermittent, possibly from stale client slots.
If the report shows `trace_lines=0` while the knob was used, run again with `--mirror-trace off --mirror-knob ch4`. The controller events
are then decoded from ch4, which carries the same E5:01 bytes (`FINDINGS.md` §0.5). `--mirror-trace mac` reads `:7331` from the Mac instead.

## 5. Cleanup

| # | command | class | expected | abort if |
|---|---|---|---|---|
| 5.1 | wait 10 s after closing the emulator, then ssh prefix with `-n` + `'/usr/bin/pidin -p p_mirror'` (never `pidin fds`, see memory note) | READ-ONLY | no p_mirror process. Without a reader on stdout it dies at its next 5 s keep-alive write (SIGPIPE), and at the latest at its `-s` cap | still listed after its cap: report it. Do **not** `slay`; `kill -TERM <pid>` of *our own* p_mirror is EPHEMERAL but needs the user's go-ahead (CLAUDE.md §5 lists `slay`/`kill`) |
| 5.2 | ssh prefix with `-n` + `'/bin/rm /tmp/p_mirror'` (optional; RAM, gone at the next reboot anyway) | EPHEMERAL | no output | — |

## 6. Afterwards (no car)

- Re-run the session in the emulator: `cic run --app mirror --mirror var/legacy-runs/emu/run/mirror-sessions/<file>.mirror` (original timing; `--mirror-speed 2` doubles it).
- Report only: `python3 emulator/cic/features/mirror_bridge.py report var/legacy-runs/emu/run/mirror-sessions/<file>.mirror --json out.json`.
- Session files hold car data (no VIN is decoded or printed by the tools, but MOST payloads can carry names, e.g. the paired phone). Keep them local, like `private/captures/`.

## If something goes wrong

Follow CLAUDE.md §10. The tap only reads and is bounded, so the first action is to stop the Mac side (close the window, or Ctrl-C).
Then wait out the cap. Power-cycling or rebooting is the user's decision (H8).
