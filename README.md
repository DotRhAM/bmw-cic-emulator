# CIC emulator and app platform for the BMW CIC head unit

An emulator of the BMW CIC head unit (QNX 6.3.2 on SH-4) and a small app platform
for the real unit. Both are built from the car's own firmware, which you supply: this repository contains none of it.

- **Emulator** (`emulator/`): boots the car's unmodified HMI in a patched QEMU on macOS, with a window, iDrive keys, a control socket,
  snapshots and an acceptance suite (`cic test`).
- **App platform** (`car/`): one small plugin that adds an "Apps" entry to the HMI, one supervisor on the unit's HDD, and apps that are
  plain programs with a manifest: native Android Auto (`aa`), Doom (`doom`, with your own WAD) and a minimal `example`. The installer
  is rehearsed on the emulator first.
- **Research** (`docs/research/`): what is known about the firmware, the HMI and the buses, with evidence labels.

## Status

- The emulator boots the HMI to the menu, takes keys and knob input, and is covered by `cic test` (24 test groups). By default
  it is the stock car; `cic run --enable-apps` adds the platform, every app and sshd (native Android Auto runs against an Android phone).
- The app platform and the installer pass their emulator rehearsals. **Nothing in `car/` has been run on a real car** except read-only
  probes; every on-car behaviour in the documents is labelled `untested` unless a logged test says otherwise.
- Only one firmware profile is defined (`f13-us`, CIC with US coding), and its firmware is not shipped. You bring your own dump:
  `cic firmware import` over ssh (recommended) or, as a fallback, the USB stick (`cic usb prepare` / `import`; the car's USB mechanism
  writes the stick script to its flash, see `docs/firmware.md`) turns it into a profile.
- macOS only (the QEMU build and the window use Cocoa).

## Safety

The unit in a car is a running production system and there is no practical reflash path. Read `CLAUDE.md` before touching a car; its
rules are binding for people and agents alike. In short: never write `/dev/fs0*`, never reboot or change ignition state as an experiment,
never create boot persistence outside the one gated installer, and let nothing but you run the installer. `docs/car-setup.md` explains the gates.

## Quick start

You need your own firmware first: a clean clone has none, and the build stops at the first missing input. Get a dump of your head unit
and import it as a profile ([docs/firmware.md](docs/firmware.md)); `docs/getting-started.md` lists the other prerequisites (Docker, the
QNX 6.3.2 SDK). Today one more input is the author's own (the HMI startup queue, `docs/firmware.md` "Open items"), so an import on another
machine does not complete yet, and `cic image build all` (which also builds the guest binaries) builds the default profile's images too,
so on a clean clone it stops at the first of the author's inputs. Both are open items.

```sh
python3 -m venv .venv && .venv/bin/pip install -e .   # the `cic` command (Python 3.12+, Typer, Rich)
.venv/bin/cic qemu build                               # patched QEMU 11.1.4 into var/qemu
.venv/bin/cic firmware import --name mycar             # your dump over ssh (or the USB fallback: cic usb ...)
.venv/bin/cic image build unit --profile mycar         # the boot image of your profile into var/images (Docker + QNX SDK)
.venv/bin/cic run --profile mycar                      # the stock car, window + keyboard; the first boot is cold and saves a boot snapshot
.venv/bin/cic run --profile mycar --enable-apps        # the same car with the app platform, its apps and sshd
.venv/bin/cic test                                     # the acceptance suite (no phone; it uses the default profile's dumps)
```

## Documents

| document | for |
|---|---|
| [docs/getting-started.md](docs/getting-started.md) | prerequisites, builds, first boot, keys |
| [docs/emulator.md](docs/emulator.md) | `cic run/ctl/unit/snapshot/test`, units, snapshots, what is emulated and what is faked |
| [docs/car-setup.md](docs/car-setup.md) | the one-time installer on a car, the safety gates, rehearsing it first |
| [docs/native-apps.md](docs/native-apps.md) | the platform, installing and writing apps, native Android Auto |
| [docs/firmware.md](docs/firmware.md) | getting your firmware in (ssh, the USB fallback, the default profile), what the emulator needs, what each path writes |
| [docs/development.md](docs/development.md) | repository layout, tests, QEMU patches, conventions |
| [docs/research/](docs/research/INDEX.md) | research notes |
| [CLAUDE.md](CLAUDE.md) | the binding safety rules |
| [archive/](archive/README.md) | prototypes and build-process notes |

## Layout

```
emulator/   Mac side: the `cic` package, QEMU patches, guest code (drivers, fakes, boot script), image builder
car/        everything installed on or talking to a car: installer, platform, apps, guarded tools, usb/ (the dump stick)
firmware/   profiles and the tools that turn firmware into emulator inputs; firmware/local is yours and gitignored
sdk/        the cross-build container definition
docs/       user documents; docs/research holds the research notes
archive/    kept, not shipped
private/ third_party/ var/    gitignored: your car's data, external sources, generated state
```
