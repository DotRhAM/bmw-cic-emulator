# Development

## Layout

```
emulator/
  cic/             the `cic` Python package (Typer): cli, session, unit, snapshot, guard, control socket, keys, screen, suite
    features/        apps (the --enable-apps payload), aa (native AA host side), shadow, watchdog
    tests/           acceptance tests, plus negtest.py (the guard negative test)
  qemu/            build.sh and patches/ (QEMU 11.1.4 + numbered patches), tests/ of the patches
  guest/           code that runs inside the emulated CIC: boot/ (cic.sh, the one boot script), drivers/, fakes/, startup/, tools/, unit/
  image/           mkifs.py (a clean-room QNX 6.3 image builder), mk-cic-spec.py, mkimg-*.sh, base/ specs
  aahost/          Mac side of native AA: phone relay, video sink, car video model
  paths.py/.sh     every location, from one root; cic.toml developer tuning; build-all.sh
car/
  installer/       stage.py (Mac side), payload/ (install, uninstall, verify on the unit), rehearse.py, build-sshd.sh
  platform/        the shim, the supervisor, app.sh, cicprobe, car-symbols/ (the car's exported symbols the shim is checked against)
  apps/            aa/ (native Android Auto), doom/, example/
  tools/           connect.py (the guard), cictarget.py, ftp-put.py, ssh-deploy.sh, mirror/ (read-only car tap)
  usb/             the USB dump stick: dump.sh (readable source), encode.py, README, history/
firmware/          profiles/, tools/, local/ (yours)
sdk/               the cross-build container
tests/             test_shadow.py (unittest)
docs/              user documents; research/ = findings
archive/           kept, not shipped
```

Rules of the tree: product code (`emulator/`, `car/`, `firmware/`) never reads from `archive/` or `docs/research/`; locations come from
`emulator/paths.py` (Python) or `emulator/paths.sh` (sh), not from `../..`; generated state goes under `var/` (override with `CIC_VAR`).

## Tests

```sh
cic test                      # everything that needs no phone, boot tests first; --jobs N, --keep
cic test accept nav           # chosen tests
cic test watchdog --mode idle # watchdog modes: kill (default), suspend, idle
cic test aa --phone           # the phone test (needs an Android phone with the head-unit server reachable on adb forward 5277)
```

| test | checks |
|---|---|
| `boot`, `boot-installer`, `boot-apps` | cold boots of the three configurations: HMI up, input, snapshot saved, watchdog armed; boot-apps: the platform came up, every app declared, settings published without starting anything, sshd answers |
| `accept` | menu, one-row rotation, press, BACK, HmiMain alive |
| `nav`, `settings`, `displayoff`, `input` | navigation start screen, brightness setting kept, control display off, MOST-path input |
| `watchdog` | a killed, suspended or idle HmiMain triggers the modelled reset chain |
| `shadow`, `shadow-offline` | replay of recorded car data (shadow mode); the bridge's selftest and the receive-only unit tests (no emulator) |
| `aa-route`, `aa-conf`, `aa-ui` | the route module, naa.conf handling, the settings page (also before the first Open) |
| `apps` | every app installed: settings before Open, uninstall/install, list, open, setting, kill, uninstall |
| `doom` | Doom from Apps: it renders, takes keys, MENU and kill give the HMI back |
| `usb` | the encoder reproduces the stick script the car ran; `cic usb prepare/zip/import`; the dump script's read-only shape; needs.txt and carfs.map agree; an import's inputs and image equal the reference profile's (no emulator) |
| `firmware-import` | `cic firmware import` over ssh against an emulated unit: pulled flash equals the unit's, the emulator's device names, the guard still refuses writes |
| `import-boot` | a profile imported from a stick-shaped dump cold-boots to HMI-ready, then restores from its snapshot |
| `installer` | the full installer rehearsal (base install, apps over ssh, uninstall) with guard reports |
| `guard` | every H1-H8 action is refused by `connect.py` and tripped in the emulator |

Tests use only public interfaces: `cic run`, the control socket, the unit's forwarded ports and the guard report. A test restores the boot
snapshot of its configuration unless it measures boot behaviour. Other checks:

```sh
python3 -m unittest tests.test_shadow        # shadow mode's receive-only transports (also part of `cic test shadow-offline`)
python3 car/tools/test_connect_ssh.py        # the guard's ssh transport
python3 car/platform/audit_shim.py           # static audit of the car build of the shim
python3 car/apps/aa/audit_route.py          # static audit of the route module
python3 car/tools/mirror/audit_p_mirror.py   # the mirror tap is receive-only
```

## QEMU patches

`emulator/qemu/patches/NNNN-*.patch` apply in order to the pinned upstream release (`patch -p1`, no fuzz) in `var/qemu/src`. Add a patch as the
next number, describe it in `patches/README.md`, run `cic qemu build`. Changing a patch changes the QEMU stamp, which invalidates snapshots by
itself.

## Guest code

Everything under `emulator/guest/` is cross-built in the SDK container (`sh <dir>/build.sh`; `emulator/build-all.sh` builds all of it) and
packed into the boot image by `emulator/image/mkimg-*.sh`. There is one guest boot script, `guest/boot/cic.sh`, parameterised by environment
variables that `cic run` types in (`CIC_UNIT`, `CIC_APPS`, `CIC_APPS_ID`, ...). It aborts if `/dev/fs0p0` exists: the emulator never has the car's
flash devices. Add a fake by writing a resource manager under `guest/fakes/<name>/`, listing it in `build-all.sh` and the base spec.

## Style

- No legacy code paths. When something is superseded it is replaced outright: no compatibility flags or toggles.
- Comments say what the code does and why, briefly. No run tags, dates or agent histories in code; evidence belongs in `docs/research/`.
- Car-side and guest-side Python (`stage.py`, the guard) stays stdlib-only. The `cic` package uses Typer and Rich only.
- Every claim about the car is labelled proven (from a file or a logged test), inferred or untested. A prior claim found wrong gets a correction
  appended, not a silent rewrite.
- Anything that persists on a car is classified first (CLAUDE.md section 2) and logged in `CIC-CHANGES.md`.

## Where research lives

`docs/research/INDEX.md` routes to the findings: boot chain, the HMI's IPC and plugin framework, the MOST/MTP protocol, Android Auto, input
ownership, the dump review. Treat them as hypotheses to re-check against a dump. Component design notes stay beside their component
(`car/apps/aa/notes/`, `car/tools/mirror/notes/`, `car/installer/README.md`).
