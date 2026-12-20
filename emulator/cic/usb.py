"""`cic usb`: the USB dump stick.  car/usb/dump.sh is the readable source; the car's USB update mechanism runs an ENCODED script called
copie_scr.sh from the stick, so `prepare` encodes dump.sh (car/usb/encode.py, the CIC's own XOR scheme) onto the stick.  The script only
reads the car and writes to the stick (car/usb/README.md).  `import` reads the finished dump back into a profile (cic/firmware.py).
The files of a stick are deterministic: `prepare` and `zip` write byte-identical content (the release zip is `zip`'s output)."""
import hashlib
import os
import stat
import sys
import zipfile

import paths

from . import firmware

sys.path.insert(0, paths.CAR_USB)
import encode as encoder                     # noqa: E402  (car/usb/encode.py)

README = """CIC dump stick (cic usb prepare)
================================

What this stick does in the car: the head unit runs copie_scr.sh from it.  That script (car/usb/dump.sh, readable source in the
repository) only READS the car: it copies the flash partitions (cp from /dev/fs0pN to a file), /mnt/EFS_RO and a few HDD directories onto
THIS stick, under CICDUMP/.  It never writes flash, never remounts anything, never changes the car.

In the car
  1. The stick must be FAT32 with room for about 400 MB (the dump is ~230 MB of needed files plus the rest of EFS_RO).
  2. Stable power: engine running, or a charger on the battery.  Insert the stick into the head unit's USB port.
  3. Wait until CICDUMP/_DONE.txt on the stick ends with the line "CICDUMP complete" (a few minutes), then remove the stick.
     CICDUMP/_LOG.txt lists every step.  If CICDUMP already exists on the stick the script does nothing: move it away first.
  4. On the computer:  cic usb import <this stick> --name <a name>     then     cic run --profile <name>

SHA256SUMS lists the files that cic usb prepare wrote.
"""


def stick_files() -> dict[str, bytes]:
    """name -> bytes of every file on a prepared stick (deterministic)"""
    with open(os.path.join(paths.CAR_USB, 'dump.sh'), 'rb') as f:
        plain = f.read()
    files = {'copie_scr.sh': encoder.transform(plain), 'README.txt': README.encode()}
    files['SHA256SUMS'] = ''.join('%s  %s\n' % (hashlib.sha256(b).hexdigest(), n) for n, b in sorted(files.items())).encode()
    return files


def looks_removable(d: str) -> tuple[bool, str]:
    """(ok, why not): a mounted volume other than the system one, never / or the home directory or the repository"""
    real = os.path.realpath(d)
    home = os.path.realpath(os.path.expanduser('~'))
    if not os.path.isdir(real):
        return False, '%s is not a directory' % d
    if real in ('/', home) or real == paths.ROOT or paths.ROOT.startswith(real + os.sep) or home.startswith(real + os.sep):
        return False, '%s is the root, your home directory or the repository' % real
    if os.stat(real).st_dev == os.stat('/').st_dev:
        return False, '%s is on the system volume, not a separate (removable) one' % real
    return True, ''


def prepare(stick: str, force_dir: bool = False, log=print) -> list[str]:
    """write copie_scr.sh, README.txt, SHA256SUMS onto the stick and verify them; returns the file names"""
    ok, why = looks_removable(stick)
    if not ok and not force_dir:
        raise SystemExit('%s\nrefusing to write there: pass --force-dir to use this directory anyway (a test directory, say)' % why)
    if os.path.exists(os.path.join(stick, 'CICDUMP')):
        raise SystemExit('%s already holds CICDUMP/: the car would skip the dump.  Import it (cic usb import) or move it away first' % stick)
    files = stick_files()
    for n, b in files.items():
        p = os.path.join(stick, n)
        with open(p + '.tmp', 'wb') as f:
            f.write(b)
        os.replace(p + '.tmp', p)
    verify(stick)
    log('prepared %s: %s' % (stick, ', '.join(files)))
    log(steps())
    return list(files)


def verify(stick: str):
    """re-read the files from the stick: checksums, and copie_scr.sh decodes to car/usb/dump.sh"""
    want = stick_files()
    for n, b in want.items():
        with open(os.path.join(stick, n), 'rb') as f:
            got = f.read()
        if got != b:
            raise SystemExit('%s on the stick differs from what was written (a failing stick?)' % n)
    with open(os.path.join(paths.CAR_USB, 'dump.sh'), 'rb') as f:
        if encoder.transform(want['copie_scr.sh']) != f.read():
            raise SystemExit('copie_scr.sh does not decode to car/usb/dump.sh')


def steps() -> str:
    return ('in the car: stable power (engine running or a charger), insert the stick into the head unit, wait until CICDUMP/_DONE.txt on the '
            'stick ends with "CICDUMP complete" (a few minutes), remove it.  Then: cic usb import <stick> --name <name>')


def zip_to(out: str, log=print) -> str:
    """the release stick zip: the stick's files, fixed timestamps, so the same sources give the same bytes"""
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with zipfile.ZipFile(out + '.tmp', 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in sorted(stick_files().items()):
            zi = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(zi, b)
    os.replace(out + '.tmp', out)
    log('wrote %s (%d bytes, sha256 %s)' % (out, os.path.getsize(out), hashlib.sha256(open(out, 'rb').read()).hexdigest()))
    return out


def import_stick(stick: str, name: str, template: str = firmware.TEMPLATE, force: bool = False, log=print) -> str:
    dump = firmware.find_dump(stick)
    done = os.path.join(dump, '_DONE.txt')
    if not os.path.exists(done) or 'CICDUMP complete' not in open(done, errors='replace').read():
        log('warning: %s does not say "CICDUMP complete": the run may have been stopped early; checking what is there' % done)
    return firmware.import_dump(dump, name, template, force, log)
