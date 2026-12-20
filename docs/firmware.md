# Firmware: what the emulator needs and how to get it

The emulator runs your unit's own firmware. This repository ships none of it: no flash image, no HMI binary, no library of the car. You
bring a dump of your own head unit; an import turns it into a **profile** that `cic run --profile NAME` boots.

## Three ways in

| way | when | commands |
|---|---|---|
| **ssh dump** | the unit already has sshd (the installer, `docs/car-setup.md`), or you are rehearsing on an emulated unit | `cic firmware import --name mycar` |
| **USB stick** | no ssh, no installer, nothing on the car | `cic usb prepare /Volumes/STICK`, run it in the car, `cic usb import /Volumes/STICK --name mycar`; or unzip the release stick zip instead of `prepare` |
| **the default profile** | you want to try the emulator before dumping anything | `f13-us`, the profile of the author's car: it needs the dump of that car under `private/dumps/` (not shipped), so today this way is for the author |

After either import: `cic image build unit --profile mycar` (once), then `cic run --profile mycar`. `cic firmware list` shows every profile and
whether its inputs are complete.

### ssh dump

```
CIC_TARGET=car cic firmware import --name mycar          # the car; credentials and key as for car/tools/connect.py
cic firmware import --target emu:NAME --dump-only DIR    # an emulated unit (started with --enable-apps), keep the raw pull
```

It reads over ssh through the same guard as every car tool (`car/tools/connect.py`): the flash with `cat /dev/fs0pN` (a read of the device),
directories with `tar cf -` to stdout, listings with `ls`. Nothing is written on the unit; a command the guard refuses is not sent. Needs
the sshd the installer brings, a key (`car/tools/README-connect.md`) and the unit running; it takes a few minutes for ~120 MB of flash.

### USB stick

`car/usb/` holds the readable script, its encoder and the history of the first rounds (`car/usb/README.md`). `cic usb prepare STICK`
encodes the script into the `copie_scr.sh` the head unit's USB update mechanism runs, writes it with a README and checksums, verifies the
stick by reading it back, and prints the in-car steps. It refuses a directory that is not a mounted volume (the system volume, `/`, your
home, this repository) unless you pass `--force-dir`. The script writes only to the stick. `cic usb import STICK` verifies the dump
(everything in `needs.txt`, flash images with their exact sizes) and creates the profile; an incomplete stick is refused with the list of
what is missing and nothing is created. `cic usb zip OUT.zip` writes the release stick zip, byte for byte what `prepare` writes.

The stick script as it is now has run in the emulator, **not yet on a car** (untested); the first round of 2026-12-15 (proven) reached
`/mnt/EFS_RO` but not the flash images, and the script was reordered for that.

## What the emulator needs

One manifest says so, in the profile: `firmware/profiles/f13-us/needs.txt` (what to read from the dump, with the sizes in the reference
dump) and `carfs.map` (which local input is made from which item). Import verifies the dump against the first before it writes anything, and
`cic test usb` checks the two agree. In short (217 MB; the stick dump also carries the rest of `EFS_RO`):

| from the dump | size | used for |
|---|---|---|
| `flash/fs0p3.img` | 32 MiB | the emulated flash window holding `/mnt/EFS_RO` (the HMI userland the unit's flash shows) |
| `flash/fs0p1.img`, `fs0p5.img`, `fs0p6.img` | 0.75, 12, 0.75 MiB | the other emulated flash window: `/mnt/equalizing`, `/mnt/HBpersistence` (FSC certificates and coding of the car), `/mnt/logistics` |
| `flash/fs0p2.img` | 75 MiB | the root image: the boot files, the HMI binary `HmiMain`, the libraries and drivers are carved out of it (`boot:` and `img:` sources of `carfs.map`) |
| 34 files of `EFS_RO/` | 21 MB | the HMI's resources (`Hmi/data/ro`: ResDB, fonts, registry) and a few tools (`bin`, `opt/bin`) |
| `hbuser/`, `hbdata/`, `hbdebug/` | 11, 68, 0.01 MB | the HDD seed: copied into the unit's disk at its factory boot (the profile skips what the HMI does not read: Gracenote, speech, IBA, our own test files) |
| `hbdata/hmi/res/ResDB.vehicle-argb8888-f13` | 1.9 MB | the vehicle resource of the car's series (inside the seed) |

Not needed: `fs0p0`, `fs0p4`, `fs0p7` (the emulator boots its own startup code and image), and everything else under `/etc`, `/usr`, `/bin`
of the car. Not from the car: the QNX 6.3.2 SDK (`third_party/downloads/qnx632-sdk`: compiler and a few SDK-only devices: `devf-ram`, the IDE
and NIC drivers) and, for native Android Auto, `third_party/bmw-cic-androidauto`, both under their own licences.

An imported profile lives in `firmware/local/<name>/` (gitignored): `profile.json`, `flash/`, `seed/`, `EFS_RO/ root/ usr/` (the files the image
builder reads), `carfs/ installer-carfs/ aa-carfs/ HmiMain.elf` (derived), `needs.txt`, `carfs.map`, and `import.json` (where the dump came from,
checksums of the flash images). The image built from an import of the reference dump is **byte-identical** to the reference profile's. Two
inputs are still the template profile's own, not read from your car (see Open items): the coding (`coding.args`, synthetic) and the HMI's
startup queue (`carfs/hmi/mtp-queue.txt`).

## Device names: car and emulator

On the car the flash partitions are `/dev/fs0p0` to `/dev/fs0p7`. The emulator exposes only the four flash file systems it runs, under other
names, and has no `fs0p2`: `/dev/fs9p0` is `fs0p3`; `/dev/fsAp0`, `fsAp1`, `fsAp2` are `fs0p1`, `fs0p5`, `fs0p6` (`FLASH_DEVICES` in
`emulator/cic/firmware.py`, the one place that maps them). A dump pulled from an emulated unit is therefore without `fs0p2`: it checks the transfer
(the pulled images equal the unit's flash) but does not make a complete profile; `cic firmware import --target emu:NAME` says so and imports nothing.

## Read-only guarantees

- The stick script (`car/usb/dump.sh`): writes only below the stick; every `cp` reads a device or a `/mnt` directory; no mount, rm, mv, kill,
  dd, no write to a device, no path of `/mnt/HBpersistence` or `/mnt/equalizing`, no boot persistence. `cic test usb` scans for this.
- The ssh import: every command passes `connect.guard()` first (flash reads allowed, flash writes refused, no `--allow-write`); `cic test
  firmware-import` runs it against an emulated unit and checks the guard still refuses the writes.
- Neither touches `private/dumps/`: reading a dump never writes to it, and no tool in this repository writes there. Imports write only to
  `firmware/local/<name>/`, built next to it and moved into place at the end (a failed import leaves nothing).
- Neither is a car action for an agent: both need you present and the unit in the state `CLAUDE.md` describes.

## Profiles

A profile is a directory with `profile.json` (name, image, `firmware` paths, `coding`, `flash` windows, `hdd` layout and seed), `coding.args`,
`needs.txt`, `carfs.map`, and `recordings/` (tracked profiles only). Tracked profiles are in `firmware/profiles/` (`f13-us`); imported ones in
`firmware/local/`. `cic run --profile NAME`, `cic unit create --profile NAME` and `cic image build unit --profile NAME` use one. The coding of
`f13-us` is **synthetic** (best evidence, not read from a car; REMOTE_HMI active so plugins load); the tools in `firmware/tools/`
(`mkcoding_v.py`, `mkcod.py`, `mkmtpqueue.py`, `cafd/`) generate coding blocks and the startup queue from the HMI binary.

## Open items

- The coding of an imported profile is the template's synthetic one; reading the car's own coding is a separate, car-side job.
- `carfs/hmi/mtp-queue.txt` (the HMI's MOST startup queue) is built from recorded bus traffic of the author's car and is copied from the
  template profile's local inputs; a profile of another car needs it generated or shipped (`firmware/tools/mkmtpqueue.py`).
- The import is checked on the reference car's firmware (F13 US, one version). Another firmware version may carry other file layouts; the import names
  the first item it cannot find.
- The first boot of a profile formats the emulated HDD (about 15 to 20 minutes, once per profile).
