# M1 build notes - patched qemu-system-sh4

> 2026-12-19 (reorganisation 3a): the build is now `emulator/qemu/build.sh` (pinned upstream tarball + `emulator/qemu/patches/`, source and build in `var/qemu/`, same configure options as the second recipe below). The tests of this file moved to `emulator/qemu/tests/`. Paths below are as they were when written.

Binary: `emu/qemu-build/qemu-system-sh4` (macOS arm64, QEMU v11.1.4 + patches 0001-0007 from `emulator/qemu/patches/` (correction 2026-12-17: the former 0003 was replaced; see `emulator/qemu/patches/README.md`)).

## Deps (proven)
Homebrew QEMU deps already present (glib, pixman, etc.). Newly installed: `ninja` 1.13.2, `meson` 1.12.1_1. Python venv created by configure (`qemu-build/pyvenv`).

## Configure (proven; log in configure.log, ~34 s)
```
cd emu/qemu-build
../qemu-src/configure --target-list=sh4-softmmu --disable-docs --disable-werror --enable-debug-info \
  --disable-gtk --disable-sdl --disable-cocoa --disable-vnc --disable-curses --disable-opengl \
  --disable-libssh --disable-vde --disable-usb-redir --disable-gnutls --disable-nettle --disable-gcrypt
```
Build: `ninja qemu-system-sh4`, 1545 steps, ~34 s wall (log build.log). Compiler warnings: 0 (`grep -c warning: build.log`).
No display backend is enabled (-nographic only) - proven by the config; untested whether any display would work.

## Verification (proven, this host)
- `--version`: `QEMU emulator version 11.1.4 (v11.1.4-dirty)`
- `-cpu help` lists `sh7785`; `-machine help` lists `r2d  r2d-plus board`
- Smoke: `-M r2d -cpu sh7785 -nographic -serial null -monitor none -S` alive after 3 s, killed by PID.
- Patch 1: `unimp-test.bin` (20 bytes: `mov.l @(3,PC),R1; mov.l @R1,R0; mov.l R0,@R1; bra .; nop` + literal 0xFF000070 PASCR) via `-kernel`, `-d unimp -D unimp.log`: QEMU alive after 2 s (no abort); log:
```
sh7750: unimplemented read32 @0x1f000070
sh7750: unimplemented write32 @0x1f000070 = 0x0
```
(address is the offset inside the sh7750 iomem region, i.e. physical 0x1f000070 = P4 0xFF000070.) stderr also shows the older non-fatal `not supported` fprintf lines from `error_access`, kept.
- Patch 2 and 3: compiled; behaviour NOT run-tested (untested).

## Correction / update (2026-12-17, SH7785 personality)
- The "Patch 2 and 3: behaviour NOT run-tested" line above is superseded: the series is now 0001-0007 (SH7785 INTC2/TMU/SCIF personality); old 0003 is gone. Tests: `emu/qemu-build/tests/sh7785/` (`build.sh`, `run.sh`, `run-sh7750.sh`), results in `docs/research/emulator/m1-notes/qemu-sh7785.md`.
- Proven: the full series applies to a fresh v11.1.4 shallow clone and builds there with 0 warnings (1546 ninja steps, ~40 s).
- `-cpu sh7785` no longer has the SH7750 IPR INTC / SCI / SCIF@0xFFE80000; startup code that used them under `-cpu sh7785` (`emulator/guest/startup`) must be retargeted to INTC2 / SCIF0@0xFFEA0000, SCIF1@0xFFEB0000.

## Update (2026-12-18, M3a): display backends enabled (proven)
Re-configured in the same build dir (all other flags unchanged, `--disable-cocoa --disable-vnc` removed):
```
cd emu/qemu-build
../qemu-src/configure --target-list=sh4-softmmu --disable-docs --disable-werror --enable-debug-info \
  --enable-cocoa --enable-vnc --enable-png --disable-gtk --disable-sdl --disable-curses --disable-opengl \
  --disable-libssh --disable-vde --disable-usb-redir --disable-gnutls --disable-nettle --disable-gcrypt
ninja qemu-system-sh4        # 1235 steps, 0 warnings (log build2.log)
```
`-display help` lists none, cocoa, dbus; VNC via `-vnc host:N`; QMP `screendump` writes png (needs --enable-png) or ppm. The previous no-display binary: `-display none` still works for every M1/M2 runner. Patch 0010 is included in this build.
