# M2 — our own binaries + fake `/dev/ipc/ioc/ch4`

Date 2026-12-17. Nothing here touched the car. Labels: **proven** (observed in a log in this repo),
**inferred**, **untested**.

## What was built

| artefact | source | build |
|---|---|---|
| `hello` | `emu/m2/hello.c` | `emu/m2/build.sh` (SDK container, plain gcc driver) |
| `fake-ch4` (resource manager) | `emulator/guest/fakes/ch4/fake-ch4.c` | `emulator/guest/fakes/ch4/build.sh` |
| `ch4rd` (debug reader: blocking / O_NONBLOCK / select / devctl) | `emu/m2/ch4rd.c` | `emu/m2/build.sh` |
| `libsocket.so.2`, `libm.so.2` | SDK `shle/lib` (the car IFS only has libc; `p_ch4` has DT_NEEDED on both) | staged by `emu/m2/build.sh` |
| `p_ch4` | **the project's shipped binary `out/p_ch4`, unmodified** (sha256 `14707627…eb0fb74`) | — |
| boot image | `emu/ifs/m2.json` -> `emu/ifs/out/m2.ifs` | `cd emu/ifs && python3 -I mkifs.py m2.json out/m2.ifs` |
| runner / comparison | `emu/run/m2-console.py`, `emu/run/m2-compare.py` | logs `m2-console.log`, `m2-compare.txt` |

Run: `cd emu/run && python3 m2-console.py m2-console.log && python3 m2-compare.py m2-console.log <host p_ch4 --replay output>`
(`M2_CMDS='cmd1|cmd2'` overrides the typed commands; typing is 50 ms/char).

## Results

- **proven** (`m2-console.log`): `hello one two` runs on the emulator: `HELLO-M2: our own SH4 binary runs. pid=4 argc=3 ...`.
  First user binary we compiled to run on procnto-instr under QEMU.
- **proven**: `fake-ch4 -i 20 &` registers `/dev/ipc/ioc/ch4` and `/dev/ipc/onoff` (`waitfor` sees the node);
  `out/p_ch4 --seconds 20` (default path, O_NONBLOCK + select + read, exactly as on the car) reads 3827 bytes,
  177 messages, 22 input, 16 `INPUT:ROTATE`, **0 resyncs**, carry_left 0.
- **proven** (`m2-compare.txt`): the 279 decoded `PCH4` lines of the live emulator run are **byte-identical** to
  (A) `p_ch4 --replay firmware/profiles/f13-us/recordings/ch4/hex-knob-20261216.out` built from `out/gfx/p_ch4_main.c` and run on the Mac, and
  (B) the same `out/p_ch4 --replay` run inside the emulator. Summary fields identical; ROTATE=16 as `firmware/profiles/f13-us/recordings/ch4/README.md` expects.
  Same check on `hex-pad-synthetic` (28 lines) and `hex-two-in-one-read` (41 B in one read, 2 messages, 0 resyncs): identical
  (`m2-pad.log`, `m2-two.log`; diff done in the scratchpad, not in `m2-compare.txt`).
- Not comparable: the `seq_delta` lines embedded in the fixture came from an older over-fitted parser (38 lines), so they
  are not a reference. The reference is the shipped parser's output; the *recording* is the car's.
- Caveat on what "same events as the original capture" means: the comparison proves the emulator serves the recorded bytes with the
  recorded read boundaries and that the unmodified probe decodes them the same way on SH4/QNX as on x86/Mac. It does not
  independently re-validate the framing model against the car (that is `docs/CH4-WIRE-FORMAT.md`'s job).

## How the real ch4 behaves (evidence) vs the fake

| aspect | real driver | fake | label |
|---|---|---|---|
| delivery unit | one message per `read()` in the 12 s knob capture (177 reads = 177 messages, sizes 17..45 B); one extra sample (`D1`) has 2 messages in one read | one recorded read = one `read()` return, boundaries from the `PCH4 hexread` markers | real: proven for that capture; fake: proven |
| read size cap / partial | reader asks 4096; dev-ipc channel size 254 (`/dev/ipc/ioc/debug`, `docs/INPUT-OWNERSHIP.md`) | if the client buffer is smaller than the group the rest is returned by the next read | real: untested; fake: untested |
| blocking | `O_NONBLOCK` open then select/read, read-until-EAGAIN/0 is what the probes do; blocking behaviour of a plain open and the effect of devctl `0x80010507` on it are **not measured** | O_NONBLOCK -> `EAGAIN` when empty; otherwise the read blocks (`MsgReply` from the timer thread); `0x80010507` is stored per open, not interpreted | real: untested |
| select() | `p_ch4` has a polling fallback, whether select works on the car is not recorded in the evidence read here | `io_notify` implemented; select wakes and reads (`ch4rd s`) | fake: proven |
| per-client queue | each open has its own OCB / slot (`INPUT-OWNERSHIP.md` §1, from the binary) | per-open cursor; a client sees traffic from its first read/select, not from open | real: proven (static); fake: inferred-equivalent |
| EOF | stream is live, never ends | after the recording ends reads block / EAGAIN forever (no EOF) | inferred |
| timing | live (~90 msg/s on ch4 per debug stats; the 12 s capture is 177 reads = ~15/s) | fixed interval `-i ms` (default 50). **No timestamps exist in any raw (`--hexall`) recording**, so as-recorded mode is only available if a replay file carries ` t=<ms>` on its `hexread` lines (implemented, not exercised) | gap |
| devctl `0x80010507` | arg 0 or 2 else 89 | same (see ENOTTY note) | real: proven (disassembly); fake: proven (`m2-devctl.log`) |
| devctl `0x40010501` / `0x80010502` | get/set priority, 1 B, default 100 | stored byte, default 100, round-trip 100 -> 7 | proven |
| devctl `0x40040505` | constant 1 measured on the car (not a client count) | returns 1 | real: proven (INPUT-OWNERSHIP correction) |
| devctl `0x40040506` | 0xfe, meaning inferred | returns 0xfe | inferred |
| `/dev/ipc/onoff` `0x503/0x504` | start/stop IPC core | accepted, no effect (no `onoff` node semantics modelled) | inferred; untested on emu |
| unknown dcmd | handler returns 89 (ENOSYS) | returns ENOSYS; **libc devctl() presents ENOSYS as ENOTTY (25)**, so a client sees 25 either way | fake: proven; real: client-visible errno untested |
| write() | up to 254 B accepted (TX path) | `EBADF` — TX not modelled; every reader of ours opens O_RDONLY | gap |

## Gaps / not done

- Stretch (live injection from the host via SCIF0 `/dev/ser2`) **not done**: SCIF0 is wired to `-serial null` in the runner and
  devc-sersci scif0 is not attached to a host channel; a cheap follow-up is a second `-serial` backend plus a `-s /dev/ser2`
  line reader in `fake-ch4` feeding `Grp`s into the same release path.
- No as-recorded timing (no timestamps in raw captures). The text traces (`private/captures/knob-rot.log` etc.) have timestamps but are a
  different capture without raw bytes; synthesising bytes from them would be inventing data, so it was not done.
- Multiple concurrent clients with different read pacing, partial reads, the message-straddling case and `devctl` blocking mode
  semantics are **untested** against any car behaviour.
- The fake serves only the recording; it models no HMI echoes, no BAP/CAN side effects, no `ch2/ch5/ch6/ch7`.
- QEMU wall time: the 20 s `p_ch4` run costs ~20 s of wall time (guest clock is real-time); the whole M2 run is ~50 s.
- Car action recommended (not run): to get as-recorded timing, record `p_ch4 --hexall --ts` style output on the car with
  per-read timestamps (`--hexall` currently omits them; needs a probe change, which is a parent decision).
