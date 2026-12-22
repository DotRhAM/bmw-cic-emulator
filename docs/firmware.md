# Firmware: what the emulator needs and how to get it

The emulator runs your unit's own firmware. This repository ships none of it: no flash image, no HMI binary, no library of the car. You
bring a dump of your own head unit; an import turns it into a **profile** that `cic run --profile NAME` boots.

## Getting your dump in

| way | when | commands |
|---|---|---|
| **ssh dump (recommended)** | the unit has sshd (the installer, `docs/car-setup.md`), or you are rehearsing on an emulated unit | `cic firmware import --name mycar` |
| **USB stick (fallback)** | only when ssh is not possible. The car's own USB mechanism writes the stick script to its flash (below) | `cic usb prepare /Volumes/STICK --accept-fs0p5-write`, run it in the car, `cic usb import /Volumes/STICK --name mycar` |
| **the default profile** | you want to try the emulator before dumping anything | `f13-us`, the profile of the author's car: it reads the dump of that car under `private/dumps/` (not shipped), so today this way is for the author |

After either import: `cic image build unit --profile mycar` (once), then `cic run --profile mycar`. `cic firmware list` shows every profile and
whether its inputs are complete.

### ssh dump (the main path)

```
CIC_TARGET=car cic firmware import --name mycar          # the car; credentials and key as for car/tools/connect.py
cic firmware import --target emu:NAME --dump-only DIR    # an emulated unit (started with --enable-apps), keep the raw pull
```

It reads over ssh through the same guard as every car tool (`car/tools/connect.py`): the flash with `cat /dev/fs0pN` (a read of the device),
directories with `tar cf -` to stdout, listings with `ls`. Nothing is written on the unit; a command the guard refuses is not sent. Needs
the sshd the installer brings, a key (`car/tools/README-connect.md`) and the unit running; it takes a few minutes for ~120 MB of flash.

### USB stick (fallback only)

**Warning.** The stick script itself only reads the car and writes to the stick. The head unit's USB update mechanism, which runs it, does
more: it decodes the stick's `copie_scr.sh`, **stores the decoded script as `/mnt/HBpersistence/copie_scr.sh` on its flash (partition
fs0p5, which also holds the FSC certificates and coding) and runs it from there.** Evidence: in the author's dump, that file is
byte-identical to the decoded script of the 2026-12-15 run and that run's log shows it executing from `/HBpersistence/copie_scr.sh`
(**proven**); the later raw image of fs0p5 holds the text of both stick scripts of that day, so the copy is made on every stick run and
stays (**proven** for two runs, **inferred** for every run); the firmware opens `copie_scr.sh` for reading, writes `copie_scr_.sh` and runs
`/bin/ksh` on a media-attach event (**proven** from its strings), so the stored copy is run when a stick is attached, not at a boot without one
(**inferred**; that it is inert between sticks is **untested**). This is a flash write by the car's mechanism (CLAUDE.md H3 territory)
with the power-loss risk of any flash write: use the stick only when ssh is not possible, and only with stable power. `cic usb prepare`
and `cic usb zip` print this and refuse without `--accept-fs0p5-write`; `cic usb import` only reads the stick and needs no flag.

`car/usb/` holds the readable script, its encoder and the history of the first rounds (`car/usb/README.md`). `cic usb prepare STICK`
encodes the script into the `copie_scr.sh` the USB update mechanism runs, writes it with a README and checksums, verifies the stick by
reading it back, and prints the in-car steps. It refuses a directory that is not a mounted volume (the system volume, `/`, your home, this
repository) unless you pass `--force-dir`. `cic usb import STICK` verifies the dump (everything in `needs.txt`, flash images with their
exact sizes) and creates the profile; an incomplete stick is refused with the list of what is missing and nothing is created.
`cic usb zip OUT.zip` writes the release stick zip, byte for byte what `prepare` writes.

The stick script as it is now has run in the emulator (`cic test firmware-import`), **not yet on a car** (untested); the first round of
2026-12-15 (proven) reached `/mnt/EFS_RO` but not the flash images, and the script was reordered for that. It carries the safeguards of the
round that produced the flash images (a write test of the stick first; a flash image reported only when it is non-empty, with its size; a
read-only `dd` retry when `cp` gives no data) and uses fixed paths only. The stick afterwards holds the owner's data (the flash images
with coding and per-driver settings, HDD settings); the profile's skip list keeps contacts, media databases, navigation history and our
own platform files (entropy pools, keys) off it.

## What the emulator needs

One manifest says so, in the profile: `firmware/profiles/f13-us/needs.txt` (what to read from the dump, with the sizes in the reference
dump) and `carfs.map` (which local input is made from which item). Import verifies the dump against the first before it writes anything, and
`cic test usb` checks the two agree. In short (217 MB; the stick dump also carries the rest of `EFS_RO`):

| from the dump | size | used for |
|---|---|---|
| `flash/fs0p3.img` | 32 MiB | the emulated flash window holding `/mnt/EFS_RO` (the HMI userland the unit's flash shows) |
| `flash/fs0p1.img`, `fs0p5.img`, `fs0p6.img` | 0.75, 12, 0.75 MiB | the other emulated flash window: `/mnt/equalizing`, `/mnt/HBpersistence` (FSC certificates and coding of the car), `/mnt/logistics` |
| `flash/fs0p2.img` | 75 MiB | the root image: the boot files, the HMI binary `HmiMain`, the libraries and drivers are carved out of it (`boot:` and `img:` sources of `carfs.map`) |
| 52 files of `EFS_RO/` | 23 MB | the HMI's resources (`Hmi/data/ro`: ResDB, fonts, registry, station lists, the stock plugins PIM, TerminalUIApp, A4AApp) and a few tools (`bin`, `opt/bin`) |
| `hbuser/`, `hbdata/`, `hbdebug/` | 0.003, 68, 0.01 MB | the HDD seed: copied into the unit's disk at its factory boot. The profile skips bulk data the HMI does not read (Gracenote, speech, IBA), our own files (cicapps*, openssh, test files) and the owner's personal data that booting does not need (contacts and media databases, media enrolments, navigation persistence, lookup caches; booting without them is checked by `cic test import-boot`) |
| `hmi-rw/` (optional) | 2 MB | the HMI's own rw store (`/usr/Hmi/data/rw`: registry, statistics, app cache); when present the image seeds the HMI with it, else the HMI starts with an empty store |
| `hbdata/hmi/res/ResDB.vehicle-argb8888-f13` | 1.9 MB | the vehicle resource of the car's series (inside the seed) |

Not needed: `fs0p0`, `fs0p4`, `fs0p7` (the emulator boots its own startup code and image), and everything else under `/etc`, `/usr`, `/bin`
of the car. Not from the car: the QNX 6.3.2 SDK (`third_party/downloads/qnx632-sdk`: compiler and a few SDK-only devices: `devf-ram`, the IDE
and NIC drivers) and, for native Android Auto, `third_party/bmw-cic-androidauto`, both under their own licences.

An imported profile lives in `firmware/local/<name>/` (gitignored): `profile.json`, `flash/`, `seed/`, `EFS_RO/ root/ usr/` (the files the image
builder reads), `carfs/ installer-carfs/ aa-carfs/ HmiMain.elf` (derived), `needs.txt`, `carfs.map`, and `import.json` (where the dump came from,
checksums of the flash images). The image built from an import of the reference dump is **byte-identical** to the reference profile's. Two
inputs are still the template profile's own, not read from your car (see Open items): the coding (`coding.args`, synthetic) and the HMI's
startup queue (`carfs/hmi/mtp-queue.txt`). The image builder takes every car file from the profile (`profile.json`: `firmware.efs`,
`hmi_rw`, the local inputs); an imported profile's image reads nothing under `private/` (`cic test usb` checks the spec).

## The example car (`cic firmware scrub`)

`cic firmware scrub [--out var/release/f13-us] [--import NAME]` makes an example car from the default profile's inputs: a dump-shaped
directory (the layout `cic firmware import` reads, plus `mtp-queue.txt` and `scrub.json`) where the owner's personal data is replaced by
made-up values of the same shape and size, so the emulated HMI still looks lived-in. It only reads the owner's dump and
`firmware/local/f13-us`; it writes only the output directory. `--import NAME` makes a profile of it (the importer takes the dump's
`mtp-queue.txt` instead of the template's, and keeps the replaced personal-data paths that `needs.txt` otherwise skips).

How it checks itself: a denylist of every personal value of the ORIGINAL inputs (the queue's phones, contacts and stations, the contact book,
the media DBs and speech lists, the HBpersistence files of the owner's navigation, tuner, provisioning and trip data) is built in memory at run
time, minus values that also occur in the stock firmware (fs0p2, fs0p3, hbdata). Every output file is scanned for it (ASCII/UTF-8 and UTF-16,
any case); one hit and nothing is written. Reports give categories and counts only. `cic test scrub` repeats the scan independently,
also over every tracked file of the repository (its identifying values); `cic test example-boot` imports the set as profile
`t-example`, boots it to the HMI and checks that fake-mtp sent the HMI every replaced message.

What the emulator shows of it: little. The FM page lists only "Manual" and the Telephone pages stay at "Please wait...", for the
owner's profile exactly as for the example (the FM page is pixel-identical, checked 2026-12-21): nothing in the emulator answers the
HMI's phone and tuner requests, and the FM station list (a 1268-byte message) never reaches the HMI because fake-mtp reads queue lines
into a 1024-byte buffer (`load_queue` in `emulator/guest/fakes/mtp/fake-mtp.c`). The replaced values are delivered (proven from
fake-mtp's log) but not drawn (proven for both profiles).

| item | in the example set |
|---|---|
| `mtp-queue.txt` (MOST startup queue) | radio station names, frequencies (spread over the US FM/AM channels), PI codes; paired phones' names and Bluetooth addresses; the connected phone's name; contact names and numbers (555-01xx): replaced. Every message is parsed; text the scrub does not know stops it |
| `hbuser/SQL/contactbook*` | every text value replaced (names, numbers, e-mail at example.com, addresses), coordinates and `CrossSum` 0 (its hash is not known; the address and message tables already use 0), then `VACUUM` (no deleted rows left) |
| `hbuser/SQL/qdbH` media DBs | artists, albums, titles, folders, device names and identifiers replaced; the speech enrolment DB emptied (phonetic transcriptions cannot be made for invented titles). The qdb backup headers (`.mme.`) are kept and no longer match (their checksum is not known): a car would likely ignore these backups (inferred) |
| `hbuser/textenrolements` | compiled speech grammars: left out (reset) |
| `hbuser/navigation` | `BMW_L6.swap` (binary, format unknown) left out (reset); `NavSQLDB.dat` has no personal rows, copied through `VACUUM` |
| `hbuser/Gracenote`, `hbuser/online/SGBrowser` | lookup and browser caches: emptied |
| `hbdebug` | crash dumps out; `data03` (serial-number shaped values) out |
| `hmi-rw/` | the HMI rw store: denylist strings replaced in place (today: one station-type name, UTF-16, in the registry files) |
| `flash/fs0p5.img` (HBpersistence) | denylist strings replaced in place, same length, in live and stale extents alike (the flash file system's metadata is not touched). **Not touched: FSC certificates, coding values, and binary values** (map position, trip and error memory). The persistence files carry a checksum we do not know, so an edited file would likely be reset by its owner process on a car (inferred); in the emulator no process reads them |
| `flash/fs0p6.img`, `hbdata/logisticsdata` | the car's SVK (software versions): copied unchanged, an owner decision |
| `fs0p1`, `fs0p2`, `fs0p3`, `EFS_RO`, rest of `hbdata` | copied unchanged (stock firmware and EQ presets) |

Owner decisions still open before the set can be shipped: fs0p5's FSC certificates and coding (keep / erased partition), the SVK
(`fs0p6`, `logisticsdata`), and shipping BMW's firmware at all.

## Device names: car and emulator

On the car the flash partitions are `/dev/fs0p0` to `/dev/fs0p7`. The emulator exposes only the four flash file systems it runs, under other
names, and has no `fs0p2`: `/dev/fs9p0` is `fs0p3`; `/dev/fsAp0`, `fsAp1`, `fsAp2` are `fs0p1`, `fs0p5`, `fs0p6` (`FLASH_DEVICES` in
`emulator/cic/firmware.py`, the one place that maps them). A dump pulled from an emulated unit is therefore without `fs0p2`: it checks the transfer
(the pulled images equal the unit's flash) but does not make a complete profile; `cic firmware import --target emu:NAME` says so and imports nothing.

## What each path writes

- The ssh import: every command passes `connect.guard()` first (flash reads allowed, flash writes refused, no `--allow-write`); `cic test
  firmware-import` runs it against an emulated unit and checks the guard still refuses the writes. Nothing is written on the unit.
- The stick script (`car/usb/dump.sh`): writes only below the stick; every `cp` reads a device or a directory; the one `dd` reads a flash
  device into a file on the stick; no mount, rm, mv, kill, no write to a device, no path of `/mnt/HBpersistence` or `/mnt/equalizing`, no
  boot persistence. `cic test usb` scans for this. **The car's USB mechanism around it writes the decoded script to fs0p5** (above).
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
  template profile's local inputs (`firmware/local/f13-us`, gitignored), unless the dump brings its own `mtp-queue.txt` (the example set
  does, with the author's values replaced). A clean clone without the example set cannot import yet.
- The default profile `f13-us` reads the author's dumps under `private/` through its `profile.json`; whether that data is shipped is open.
- The import is checked on the reference car's firmware (F13 US, one version). Another firmware version may carry other file layouts; the import names
  the first item it cannot find.
- The first boot of a profile formats the emulated HDD (about 15 to 20 minutes, once per profile).
