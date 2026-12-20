# car/usb: the USB dump stick

A way to get a dump of your own head unit's firmware without ssh or any tool on the car: a USB stick with one script on it.
`cic usb prepare` makes the stick, the car writes its dump onto it, `cic usb import` turns the dump into an emulator profile.

| file | what it is |
|---|---|
| `dump.sh` | the one readable source of what the car runs (ksh). Edit this, never the encoded file |
| `encode.py` | the encoder: the CIC's USB update mechanism only runs an XOR-encoded script named `copie_scr.sh` (our reimplementation of the BMW scheme; it is not authentication, and the same call decodes) |
| `proof.sh` | a tiny script (writes `PROOF.TXT` to the stick) to confirm a given head unit runs a stick script at all, before trusting it with the dump. Encode it by hand: `python3 encode.py proof.sh <stick>/copie_scr.sh` |
| `history/` | the earlier rounds (2026-12-15), kept as evidence: `copie_scr.as-run` is the exact encoded script the car ran, and `aadump.tmpl.sh` its source (`cic test usb` rebuilds the one from the other, byte for byte) |

`copie_scr.sh` is a **build output**: `cic usb prepare` and `cic usb zip` encode `dump.sh` on the fly, nothing generated is committed.

## What the stick does on the car (read-only)

`dump.sh` writes **only to the stick** (`/fs/usb0`). It never writes flash, never remounts anything, never starts or stops a
service, never touches `/mnt/HBpersistence` or `/mnt/equalizing`, creates no boot persistence. Every `cp` has a device or a `/mnt`
directory as its source and a file under `CICDUMP/` on the stick as its destination (`cic test usb` checks this shape). In order:

1. the raw flash partitions, `cp /dev/fs0pN` to `CICDUMP/flash/fs0pN.img` (3, 2, 5, 1, 6 are what the emulator needs; 0, 4, 7 for the record),
2. `/mnt/EFS_RO` to `CICDUMP/EFS_RO/`,
3. the HDD directories the emulator seeds its disk with (`hbuser`, `hbdata`, `hbdebug`, minus what the profile skips) to `CICDUMP/<name>/`,
4. a little recon text under `CICDUMP/info/` (mount table, `df`, `pidin`, `starter.cfg`; not `/etc/passwd`, `/etc/shadow` or the network config).

`CICDUMP/_DONE.txt` gets a line per finished part and ends with `CICDUMP complete`. `CICDUMP/_LOG.txt` lists every step. If `CICDUMP/`
already exists the script does nothing (a lock, so that it runs once).

**Evidence.** The 2026-12-15 round (`history/`, proven) ran from `/HBpersistence/copie_scr.sh`: the car's own update mechanism copies and
starts the script, which is the car doing it, not the script. That round got as far as copying `/mnt/EFS_RO` and never reached the flash
(FAT32 cannot hold symlinks, the copy was slow); the flash images came from a second, flat script (`history/flashdump.plain.sh`).
`dump.sh` takes the flash first for that reason and skips symlinks silently. **`dump.sh` as it is now has been run in the emulator
(`cic test firmware-import`), not yet on a car** (untested on the car).

## Use

```
cic usb prepare /Volumes/MYSTICK        # a FAT32 stick; refuses a directory that is not a mounted volume unless --force-dir
# in the car (stable power: engine running or a charger), insert it, wait for CICDUMP/_DONE.txt to say "CICDUMP complete", remove it
cic usb import /Volumes/MYSTICK --name mycar
cic image build unit --profile mycar
cic run --profile mycar
```

Releases ship the same stick as a zip (`cic usb zip stick.zip`, deterministic: identical bytes to `prepare`'s output): unzip it onto a
FAT32 stick and use it in the car; then import as above.

If a head unit does nothing with the stick, put `proof.sh` there first (see the table) to find out whether the unit runs stick scripts at all.
