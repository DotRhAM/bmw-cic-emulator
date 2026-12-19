# emu/ — QEMU environment for the CIC's own QNX userland

Goal: run the car's real QNX 6.3.2 SH-4A binaries (kernel, libc, later the HMI)
under QEMU, with Harman hardware replaced by fakes. Nothing here touches the car.
Local only: never commit or publish (contains car-derived binaries in `carfs/`).

```
qemu-src/     QEMU v11.1.4 source (own .git, detached at tag) + our patches applied
qemu-build/   built qemu-system-sh4 (sh4-softmmu; Cocoa/VNC/PNG enabled since M3a, see qemu-build/BUILD-NOTES.md)
patches/      0001..0010 — what we changed in QEMU and why (README.md)
startup/      startup-qemu-r2d: our QNX startup program (main.c, build.sh)
  vendor-qnx650/  QNX 6.5 generic startup headers (Apache-2.0), reference only
ifs/          our own boot-image builder (mkifs.py, ifsinfo.py) and the m1.json spec
carfs/        files copied out of the car's root IFS (private/dumps/flash-20261215/fs0p2.img)
m0-notes/     M0 analysis (instruction census, QEMU/libstartup audit)
m1-notes/     M1 analysis (car startup, callouts, kernel boot, user mode, stability)
run/          boot drivers: m1-console.py (one run), m1-loop.py (N runs, table); m2-console.py, m2-compare.py
fakes/ch4/    fake-ch4: QNX resource manager replaying a ch4 recording (M2)
m2/           hello, ch4rd debug reader, build script (M2);  m2-notes/ch4-fake.md
m3/           M3a display: devg-qsm501.c (our io-display driver for QEMU's SM501), m3gf.c (libgf client), smfb.c, build.sh, etc/ (display.conf, m3.sh); m3-notes/sm501.md
run/m3-run.py boots m3.ifs, starts io-display + m3gf, QMP screendump, pixel check (--runs N, --display cocoa, --vnc)
```

## Rebuild and run

```sh
(cd qemu-build && ninja)                              # patched QEMU
startup/build.sh                                      # startup program, SDK container; verifies the callouts
(cd ifs && python3 -I mkifs.py m1.json out/m1.ifs -v) # boot image
(cd run && python3 m1-console.py)                     # boot, type commands slowly, log to m1-console.log
(cd run && python3 m1-loop.py 10 -j 1)                # stability table
```

The SDK's `mkifs` refuses to run without a QNX license; we do not work around
that. Boot images come from our own `ifs/mkifs.py`, written from the public
`sys/image.h` / `sys/startup.h` format.

## Status

M1 done on 2026-12-17: the car's kernel, libc, `ksh` and `pidin` boot. Facts,
labels and gaps are in `docs/EMULATION-AND-DEV-LOOP.md` §1a.

## M3a (2026-12-18): pixels from the guest in a host window
`ifs/m3.json` = m2 + the car's own `io-display` and `libgf.so.1` + `libffb.so.2` + our `devg-qsm501.so` driver on QEMU's SM501.
`m3/build.sh` (SDK container) builds devg-qsm501.so, m3gf, smfb; `(cd ifs && python3 -I mkifs.py m3.json out/m3.ifs)`; `python3 run/m3-run.py [--runs 5 --shell-check --drvlog]`.
Result and every finding (including why the SDK's devg-smi5xx.so cannot be used with the car's io-display): `m3-notes/sm501.md`.
