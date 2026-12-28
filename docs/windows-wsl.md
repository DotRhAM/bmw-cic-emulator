# Windows 11 via WSL2 (Ubuntu): build and run

This is the tested Linux path for Windows users. It builds the patched QEMU and the emulator inside WSL2 and shows the
CIC screen in a QEMU GTK window through WSLg. No macOS host is required.

## What was verified

Tested on 2026-12-25 on Windows 11 (`10.0.26300.10251`) with WSL2 kernel `6.18.58.1-microsoft-standard-WSL2`,
Ubuntu 26.04.1 LTS, Docker 29.8.2 and Python 3.14.4:

- `cic qemu build` succeeded with the real QNX Momentics 6.3.2 Linux SDK and the GTK display enabled.
- `cic image build` built the stock `f13-us` image (`var/images/cic.ifs`, 52,117,508 bytes); a headless cold boot reached
  `hmi_ready True` at `boot_s 132` / `ready_s 175.9` and the screenshot showed the stock HMI main menu.
- A real F30 CIC `/dev/fs0` dump (128 MiB raw flash) was imported as a local profile with the 64 MiB EFS NV window (patch 0039);
  the built image (51,097,604 bytes) reached `hmi_ready True` at `boot_s 138` / `ready_s 158.7` and showed the car's own
  HMI main menu (`CIC_L6_1203_Release B1203-490-1215A Build 105`). The dump itself is **not** in this repository.
- The QEMU GTK window opens through WSLg on the Windows desktop (title `QEMU - Press Ctrl+Alt+G to release grab (Ubuntu)`),
  displays the 1280 x 480 CIC framebuffer, and `cic ctl --unit NAME shot FILE` saves the same screen from inside WSL.

These runs used this fork's first 64 MiB window (EFS_RO at `0x01000000`, devices moved). The window has since been replaced by upstream's
(see [Build](#4-build)); that version was tested on macOS and in a Debian 13 arm64 container, not yet on WSL2.

Not yet verified on WSL2: the complete upstream `cic test` acceptance suite, `--enable-apps` (Android Auto / Doom / sshd),
and interactive keyboard input inside the GTK window under WSLg. Upstream tested the GTK window's keyboard input in the Debian container;
if it does not work under WSLg, `cic ctl key ...` / `cic ctl rot ...` drive the unit without it. Help with testing on other Windows / WSL builds is welcome.

## 1. Windows prerequisites

- Windows 11 with WSL2 and a Linux distribution, for example Ubuntu: `wsl --install -d Ubuntu` in an Administrator PowerShell.
- WSLg, which ships with current WSL2 and provides the X11/Wayland display for Linux GUI apps. Inside WSL check:

  ```sh
  echo $DISPLAY          # usually :0
  ls /tmp/.X11-unix     # X0
  ```

- Docker inside WSL2, either Docker Engine installed in the Ubuntu distribution (what this test used) or Docker Desktop with
  WSL integration enabled. Check with `docker ps`.
- Work inside the WSL filesystem (for example `~/bmw-cic-emulator`), not under `/mnt/c` or `/mnt/e`; the builds and sparse disk
  images are much faster there. Use `/mnt/e/...` only to read a dump or copy files in.

## 2. Packages inside Ubuntu

```sh
sudo apt-get update
sudo apt-get install -y build-essential ninja-build pkg-config libglib2.0-dev libpixman-1-dev libpng-dev \
    flex bison libslirp-dev libgtk-3-dev python3-venv python3-pip p7zip-full git curl tar patch
```

- `libslirp-dev` is required for QEMU's user-mode network backend; without it QEMU fails at runtime with
  `network backend 'user' is not compiled into this binary`.
- `libgtk-3-dev` is required for the GTK window (`--enable-gtk` is selected automatically on non-macOS in
  `emulator/qemu/build.sh`).
- `p7zip-full` is only for extracting the SDK ISO; `bsdtar` from `libarchive-tools` is an alternative.

## 3. Clone and get the QNX 6.3.2 SDK

```sh
git clone --recurse-submodules https://github.com/DotRhAM/bmw-cic-emulator.git
cd bmw-cic-emulator
```

The QNX 6.3.2 SDK is commercial software and is not included. The build expects the already-unpacked SDK at
`third_party/downloads/qnx632-sdk/`. The upstream project documents the disc it was built from:
`6.3.2-linux-200709062316.iso`, 554,074,112 bytes, SHA-256
`6b667a8dacff27faf95de9eff5341266b5b4d151333d0777247b7517b0e6d038`. The official QNX Download Center asks for a
myQNX login. The same iso was obtained by this fork from the third-party software archive fsck.technology
(unaffiliated):

`https://fsck.technology/software/QNX/QNX%206/QNX%20Momentics%20Development%20Suite%206.3.2/6.3.2-linux-200709062316.iso`

Verify the SHA-256 before using it. Only the installer JAR is extracted and no QNX executable is run on the host:

```sh
mkdir -p third_party/downloads
7z x 6.3.2-linux-200709062316.iso qnx_linux_setup.jar
# qnx_linux_setup.jar SHA-256: 9b0de18479d53c9aaa00dc297a9a902261ea99775057a6bee6e4c9fe45c3efa0
python3 third_party/qnx632-openssh/extract_qnx632.py qnx_linux_setup.jar third_party/downloads/qnx632-sdk
```

`extract_qnx632.py` comes from the `chundla/qnx632-openssh` submodule (`git submodule update --init third_party/qnx632-openssh`
if you did not clone recursively). It verifies every extracted file against the installer index (MD5 and length). This fork's
extraction produced 6,709 files (~593 MiB), including `target/qnx6/shle/sbin/devf-ram` (118,228 bytes),
`target/qnx6/shle/sbin/fs-etfs-ram` (65,324 bytes) and the `sh-unknown-nto-qnx6.3.0-gcc` 3.3.5 toolchain.

## 4. Build

```sh
docker build --platform linux/386 -t bmw-cic-sh4-sdk:qnx632 sdk/
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/cic qemu build
.venv/bin/cic image build
```

`cic qemu build` downloads and verifies QEMU 11.1.4, applies patches 0001-0039 and builds `var/qemu/build/qemu-system-sh4`
with GTK. Patch 0039 puts the EFS_RO NV window in area 0 with a 64 MiB maximum, so dumps with `fs0p3` larger than 32 MiB fit;
no device moves. `cic image build`
builds the guest binaries in the i386 container and produces `var/images/cic.ifs` for the default `f13-us` profile.

If you built an older checkout, run both `cic qemu build` and `cic image build` (for every profile you use): QEMU and the images have to
match, a new image does not boot on an old QEMU. `cic qemu build` re-extracts the source by itself when the patches change, and boot
snapshots are made again.

## 5. Run

```sh
.venv/bin/cic run                 # GTK window + keyboard, unit 'car', profile f13-us
# or, without a window:
.venv/bin/cic run lab --headless --fresh   # any unit name; drive it from a second WSL shell
```

The first cold boot formats the emulated HDD and unpacks the seed; it took about 3 minutes in this test. A boot snapshot is
saved at HMI-ready (0.8 s) and restored in about a second; an already-booted unit does a normal cold boot and keeps its own
disk state. From another WSL shell:

```sh
cd ~/bmw-cic-emulator
.venv/bin/cic ctl --unit car status
.venv/bin/cic ctl --unit car shot menu      # prints the PNG path
.venv/bin/cic ctl --unit car key down enter  # iDrive pad / push
.venv/bin/cic ctl --unit car rot 3           # knob detents
.venv/bin/cic ctl --unit car quit
```

WSLg window notes:

- The window title contains `QEMU - Press Ctrl+Alt+G to release grab (Ubuntu)`. Click the window once so GTK receives keyboard
  input. The QEMU key mapping is the same as in [getting-started.md](getting-started.md): arrow keys, Enter, Q/E or ,/. for
  the knob, 1-7 for MENU/BACK/OPTION/RADIO/CD/NAV/TEL, F12 to quit.
- If WSLg is unavailable, `--headless` and `cic ctl` work without any display; `cic ctl shot` reads the framebuffer directly.
- `--display gtk` is selected on Linux by `emulator/cic/qemu.py`; macOS keeps `--display cocoa`. The macOS-only
  `osascript` window-front call is skipped on other platforms.
- Linux uses `cp --reflink=auto --sparse=always` instead of macOS `cp -c` for the emulated HDD factory cache and snapshots.

## 6. Import your own car's firmware (optional)

Firmware and dumps are proprietary and stay local. The repository's `.gitignore` excludes `firmware/local/`, `private/`,
`var/`, `third_party/downloads/` and `*.img`, `*.bin`, `*.ifs` files. Never force-add your `fs0.img`, flash images, EFS_RO
files, HDD seed or `firmware/local/<name>/`. The `f13-us` example data that ships with the repository is the upstream author's
sanitized sample, not your car.

```sh
# Read a dump from Windows without copying it into the repo, or copy it to a private WSL path first.
.venv/bin/cic firmware import /path/to/your/car/dump --name mycar
.venv/bin/cic image build --profile mycar
.venv/bin/cic run mycar --profile mycar
```

Upstream 1.4.0 (`39084fa`) adds `bin/gzip` to the emulator payload and makes the image build require it in the profile. If you
imported a dump with an older checkout, copy the current `firmware/profiles/f13-us/carfs.map` into your template (the new
`installer-carfs/root/bin/gzip img:bin/gzip` line), re-import with `force=True`, and rebuild; otherwise `cic image build` stops
with `missing .../bin/gzip`.

The upstream import was validated on the F13 US layout. Expect to adjust a template's `needs.txt` sizes, `coding.args` and
`carfs/hmi/mtp-queue.txt` for another car; see [firmware.md](firmware.md).

### Larger EFS dumps

`firmware/profiles/f13-us/needs.txt` describes the reference 32 MiB `fs0p3.img`, while the EFS NV window is 64 MiB (patch 0039).
For a car whose `fs0p3` is larger (the F30 dump tested here had 177 FFS3 units = 44.25 MiB), copy `firmware/profiles/f13-us`
to a local template directory, update the `flash fs0p2.img` and `flash fs0p3.img` sizes in `needs.txt` (and other changed
items), and extract the 52 required EFS_RO inputs by basename
from the dump's FFS3 partition (see `firmware/tools/extract_fs0.py`). Then call the Python importer with that template:

```py
from emulator.cic import firmware
firmware.import_dump('/path/to/prepared-dump', 'mycar', template='your-template-name')
```

The current `cic firmware import` CLI has no `--template` option; it uses the default template. A dump that does not have the
F13 sizes will need this step. Keep the template and `firmware/local/` local unless you are sure it contains no data from a real car.

## Troubleshooting

- **`network backend 'user' is not compiled into this binary`**: install `libslirp-dev` and rebuild QEMU.
- **`Parameter 'type' does not accept value 'gtk'`**: QEMU was built before `libgtk-3-dev` was installed. Install it and rebuild
  `cic qemu build` (the build stamp changes when configure arguments change; if needed delete `var/qemu/src` and `var/qemu/build`).
- **`shasum: not found`**: fixed by the portable `sha256sum` fallback in `emulator/qemu/build.sh`; make sure you have this fork's
  version.
- **`cp: invalid option -- 'c'`**: fixed in `emulator/cic/unit.py` and `emulator/cic/snapshot.py` for non-macOS systems.
- **QEMU log `sh7785: unimplemented on-chip ...`**: harmless debug lines from unimplemented on-chip blocks.
- **One unit per name**: use a different unit name for a second run; ports and control sockets are allocated per unit.
- **A GUI run disappears after a while**: the emulator models the car's MTP watchdog; if the HMI stops answering, the emulated
  unit performs an IOC reset. `--watchdog off` disables the reset for experiments, `--watchdog car` is the default.