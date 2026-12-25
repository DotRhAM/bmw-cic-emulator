# Getting started

From a fresh clone to a booted emulator. macOS, and Linux (including WSL2 on Windows 11; see [windows-wsl.md](windows-wsl.md)).

## What you need

| item | for | where it goes |
|---|---|---|
| Python 3.12+ | the `cic` command | a venv in the repo: `python3 -m venv .venv && .venv/bin/pip install -e .` |
| QEMU build dependencies (Homebrew: ninja, pkg-config, glib, pixman, libpng; Debian/Ubuntu: apt line below; Linux window also needs GTK 3), curl, tar, patch | the patched QEMU | `cic qemu build` downloads QEMU 11.1.4 (hash-pinned) and applies `emulator/qemu/patches/` |
| Docker | the guest and car binaries are cross-built in a container | build the image once: `docker build --platform linux/386 -t bmw-cic-sh4-sdk:qnx632 sdk/` |
| QNX Software Development Platform 6.3.2 (SH-4 target) | the cross compiler, mounted read-only into that container | unpacked at `third_party/downloads/qnx632-sdk` (you obtain it; it is not redistributable). Official source: QNX's Download Center lists "QNX Momentics 6.3.2 [EOL]" under Legacy Products, [QNX Momentics Development Suite 6.2 and 6.3](https://www.qnx.com/download/group.html?programid=9193) (end of life since 31 Dec 2022); its download page asks for a myQNX login (whether an account without a 6.3.2 licence may download it is not known). No other official source is known. To unpack, see below |
| Your CIC firmware | the HMI and system files the emulator runs | `firmware/local/<profile>/`, made from a dump of your car: `cic car dump` and `cic firmware import DIR` (ssh, recommended), or `cic usb import` (the USB fallback); see [firmware.md](firmware.md) |
| ffmpeg (optional) | native Android Auto video decode on the Mac | on `PATH` |

On Debian/Ubuntu (tested on Ubuntu 26.04 LTS in WSL2) install:

```sh
sudo apt-get update
sudo apt-get install -y build-essential ninja-build pkg-config libglib2.0-dev libpixman-1-dev libpng-dev \
    flex bison libslirp-dev libgtk-3-dev python3-venv p7zip-full git curl tar patch
```

`libslirp-dev` is needed for QEMU's user-mode network backend (`-netdev user`); `libgtk-3-dev` is needed for the Linux window
(`-display gtk`, hosted by WSLg on Windows); `p7zip-full` is only for unpacking the SDK ISO (`bsdtar` from `libarchive-tools` works too).

`private/`, `third_party/` (except the submodule links), `firmware/local/` and `var/` are gitignored. Your firmware (`fs0.img`, flash images,
HDD seeds and the rest of your car's dump) never enters a commit.

The SDK disc this project uses is `6.3.2-linux-200709062316.iso` (554,074,112 bytes, SHA-256
`6b667a8dacff27faf95de9eff5341266b5b4d151333d0777247b7517b0e6d038`). Only the needed part is unpacked, no installer runs:

```sh
bsdtar -xf 6.3.2-linux-200709062316.iso qnx_linux_setup.jar && python3 third_party/qnx632-openssh/extract_qnx632.py qnx_linux_setup.jar third_party/downloads/qnx632-sdk
```

`third_party/qnx632-openssh` is a git submodule: clone with `--recurse-submodules`, or run
`git submodule update --init third_party/qnx632-openssh` first. On Linux without `shasum`, `emulator/qemu/build.sh` falls back to `sha256sum`.

## Build

```sh
.venv/bin/cic qemu build        # QEMU into var/qemu (first time: a few minutes)
.venv/bin/cic image build       # the stock unit image in var/images (and the guest binaries it needs, when missing)
```

`cic image build` builds the stock unit image of the default profile (`--profile NAME` for another). `--enable-apps` also builds the app
platform, the apps and the apps image (their sources are git submodules, fetched here when the clone lacks them; an app without its inputs is left out with a notice). It wraps `emulator/build.sh` and `emulator/image/mkimg-unit.sh`. A missing input stops the build with a message naming the file and where it belongs. The emulator's
own login for the guest is created in `emulator/emu.env` the first time it is needed; it is gitignored and unrelated to any car's login.

## First boot

```sh
.venv/bin/cic run
```

This starts the unit named `car` (created on first use from profile `f13-us`). A QEMU window opens (Cocoa on macOS; GTK on Linux / WSLg). The first start cold-boots the
car's HMI, which takes a few minutes of host time; when the menu is drawn the console prints `HMI ready`, and a boot snapshot is saved.
A new or `--fresh` unit of the same configuration restores that snapshot in seconds; a unit that has booted before cold-boots, because its
disks are its own (see [emulator.md](emulator.md)).

Keys, typed into the QEMU window (click it once if it has no focus):

| key | iDrive |
|---|---|
| arrow keys | controller pad (up, down, left, right) |
| Enter | controller push |
| Q / E, or , / . | turn the knob left / right |
| 1 2 3 4 5 6 7 | MENU, BACK, OPTION, RADIO, CD, NAV, TEL |
| Space, Ctrl | fire (Doom) |
| Esc | long press |
| Backspace, Delete | BACK held long |
| F12 | quit |

Without a window, `cic run --headless` and drive it from another terminal:

```sh
.venv/bin/cic ctl key down enter     # taps
.venv/bin/cic ctl rot 3              # three detents clockwise
.venv/bin/cic ctl shot menu          # screenshot, prints the .png path
.venv/bin/cic ctl status             # readiness, ports, boot timings
.venv/bin/cic ctl quit
```

## A shell in the emulated unit

`cic ctl sh 'ls /mnt/hbuser'` runs one command in the guest. For a real session, `cic unit info car` prints the unit's forwarded ports on
127.0.0.1 (ftp, ssh, telnet, console). telnet is up on the default unit about 45 s after the HMI launches. ssh exists only on a unit
where the app platform has been installed, as on the car (see [car-setup.md](car-setup.md)); the car tools reach a unit with
`CIC_TARGET=emu` (or `emu:NAME`) and read its emulator-only login from `var/units/<name>/target.env`.

## Checking your setup

`cic test boot` does one cold boot and checks the HMI, input, the snapshot and the watchdog (about the length of a first boot). `cic test`
runs everything that needs no phone; see [development.md](development.md).
