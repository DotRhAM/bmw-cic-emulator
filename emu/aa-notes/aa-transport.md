# AA phone transport in the emulator: QEMU host pipe to the phone's head unit server (2026-12-18)

Emulator only; the car was not touched. The phone was only reached through `adb forward tcp:5277 tcp:5277` (already set up by
the user) plus one read-only `adb shell cat /proc/net/tcp*`. The HU cert/key were used by path only (never opened, printed or
logged here). Labels: **proven** = from a logged run/file named here; **inferred**; **untested**.

## 1. Pieces

| Piece | File | What |
|---|---|---|
| QEMU device | `emu/qemu-src/hw/sh4/cic-hostpipe.c`, patch `emu/patches/0024-…` | `-device cic-hostpipe,chardev=ID[,addr=]`, self-mapped at phys `0x06000000`; regs + 64 KiB TX/RX RAM windows; 4 MiB host RX FIFO; polled |
| QEMU build | `emu/qemu-build-aa/` | own build dir, same configure line as `emu/qemu-build` (BUILD-NOTES M3a); 0 warnings |
| libcicaa transport | `emu/aa/aa_pipe_qnx.c` | provides `aa_usb_open/close`; upstream `aa_usb_qnx.c` compiled unchanged with `-Daa_usb_open=aa_usbreal_open …`. Pipe if `/mnt/hbdebug/aap/transport.pipe` exists, else the USB path. Opening drops the pipe connection and waits for a fresh one (`CTRL`, `GEN`) |
| Build | `emu/aa/build.sh` | adds `build/libcicaa-pipe.so` (soname `libcicaa.so`) and `build/hpbench`; `libcicaa.so` (upstream) unchanged |
| Run | `emu/aa/run.sh` with `PIPE=1` | stages `libcicaa-pipe.so` as `libcicaa.so`, `AA_PIPE=1` → `aa.sh` touches `transport.pipe`; boots `qemu-build-aa` with two pipes: `aa` → `hprelay.py` → `127.0.0.1:5277`, and `hpb` (addr `0x06100000`) → `hpecho.py` for `hpbench` (run in `--setup`) |
| Lazy relay | `emu/aa/hprelay.py` | QEMU connects to it at boot; the phone connection is opened only at the guest's first write and closed with the guest side. Logs byte counts only, to `emu/run/hprelay-<tag>.log` |
| Runner | `emu/run/m4v-run.py --qextra` | extra QEMU args (additive option) |

## 2. Results

### Run `aa-pipe1` (`PIPE=1 SECS=240 ./run.sh pipe1 aa --set REMOTE_HMI=-`, QEMU chardev directly to 5277, before the relay existed)

- **Pipe throughput (proven, hpbench, guest idle before HmiMain):** tx-only 2 MiB 350 MB/s; rx-only 2 MiB 520 MB/s; 64 KiB round trips
  through the echo server 21 MB/s each way, 0 corrupt chunks; 16-byte round trip 3.0 ms (1 ms poll nap). Far above AA video needs
  (several Mbit/s); the bottleneck will be TLS/AES in the emulated SH-4 (untested).
- **Guest side (proven, cicaa.log):** `PIPE device ok` → `PIPE connected gen=N` → `AA: VERSION_REQUEST` (10 B sent) →
  `AA no VERSION_RESPONSE rc=0` after 5 s, 0 bytes received. Repeated every autoconnect cycle (≈7 sessions in 240 s).
- AAPlugin loaded (`OK: AAPlugin (0)`), HmiMain alive at 240 s, menu md5 `2d05904a16be7e76ecee4a3afa7de684` at 45/120/240 s
  (= the aa-probe baseline). No crash.
- **Phone side (proven):** a direct host probe (`VERSION_REQUEST` to `127.0.0.1:5277` from the Mac) also gets no answer (connection
  accepted, silent). The phone's `/proc/net/tcp6` shows the 5277 listener plus ~15 server sockets in `CLOSE_WAIT`: the head unit server
  accepts but does not service connections. Inferred cause: its session handler is stuck on an earlier connection, most likely the idle
  connection QEMU opened at boot (minutes before libcicaa spoke) or the earlier parent probe. That is why `hprelay.py` now exists.

## 3. Stage reached

Stage 0 (version exchange not answered) because the phone's head unit server is not servicing connections. The transport itself is
proven end to end (guest → QEMU → TCP → adb → phone socket accepted; data integrity and throughput by hpbench).

## 4. To continue (user action on the phone first)

1. Phone: unlocked; Android Auto settings → ⋮ → **Stop head unit server**, then **Start head unit server** (developer mode). Accept any
   AA prompt on the phone.
2. Mac: `adb forward tcp:5277 tcp:5277` (idempotent); a host VERSION_REQUEST probe should answer 1.7 again.
3. `cd emu/aa && PIPE=1 SECS=240 SHOTS=45,120,240 ./run.sh pipe2 aa --set REMOTE_HMI=-` (now through `hprelay.py`; check
   `emu/run/hprelay-aa-pipe2.log`). Consider `AA_NOAUTO`-style single Connect if the phone dislikes the 30 s retry cycle.

## 5. Merge into the main build later

Apply `emu/patches/0024-…` after 0023 (it touches only `hw/sh4/meson.build` + a new file; the meson line is already in the shared
`emu/qemu-src`, so a plain `ninja` in `emu/qemu-build` picks it up), then switch `run.sh`'s `QEMU=` back to `../qemu-build/`.

> **2026-12-18 update:** `emu/qemu-build-aa` was removed; patch 0024 (and 0027) are in the single `emu/qemu-build`, which all AA runners now use.
