#!/usr/bin/env python3
"""apppkg.py -- an app's files for one target, from car/apps/NAME/files.txt (stdlib only).

files.txt lines: DEST MODE IMAGE UNIT CAR -- the source of each file for the three targets: the emulator (`cic run --enable-apps`),
an emulated car unit (stage.py install-app with CIC_TARGET=emu), the car (relative to the app's directory; '-' = not shipped to that
target; '@empty' = an empty file; '@AA_CERT/F' = file F of the AA repo's head-unit certificate directory, used by path only: CLAUDE.md
section 6 item 3 allows it into emulator images, never off the Mac, so '@AA_CERT' is refused for the unit and car targets;
'@DOOM_WAD' = the user's own Doom WAD, CIC_DOOM_WAD or third_party/BMWDoom_0.2/doom2.wad, optional: left out when missing).

  apppkg.py spec NAME image PREFIX EMPTY   "PREFIX/DEST=SRC,..." for an image spec (EMPTY = an existing empty file)
  apppkg.py list NAME image|unit|car       DEST MODE SRC per line
Used by car/installer/stage.py (install-app: a tar stream over ssh) and emulator/cic/features/apps.py (the --enable-apps payload)."""
import io
import os
import re
import sys
import tarfile

_d = os.path.dirname(os.path.abspath(__file__))
while not os.path.isfile(os.path.join(_d, 'emulator', 'paths.py')):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, 'emulator'))
import paths  # noqa: E402

AA_CERT = os.path.join(paths.THIRD_PARTY, 'bmw-cic-androidauto', 'certs')
DOOM_WAD = os.environ.get('CIC_DOOM_WAD') or os.path.join(paths.THIRD_PARTY, 'BMWDoom_0.2', 'doom2.wad')
NAME_RE = re.compile(r'^[a-z0-9_-]{1,15}$')


def app_dir(name: str) -> str:
    if not NAME_RE.match(name):
        raise SystemExit('app name %r: 1-15 characters a-z 0-9 _ -' % name)
    d = os.path.join(paths.CAR_APPS, name)
    if not os.path.isfile(os.path.join(d, 'files.txt')):
        raise SystemExit('no app %s (expected %s/files.txt)' % (name, d))
    return d


def files(name: str, target: str) -> list[tuple[str, int, str | None]]:
    """[(dest, mode, source path or None for an empty file)] of app NAME for target image|unit|car; every source must exist"""
    col = {'image': 2, 'unit': 3, 'car': 4}.get(target)
    if not col:
        raise SystemExit('target %r: image, unit or car' % target)
    d = app_dir(name)
    out = []
    for ln in open(os.path.join(d, 'files.txt')):
        w = ln.split('#', 1)[0].split()
        if not w:
            continue
        if len(w) != 5:
            raise SystemExit('%s/files.txt: bad line %r (DEST MODE IMAGE UNIT CAR)' % (d, ln.strip()))
        dest, mode, src = w[0], int(w[1], 8), w[col]
        if src == '-':
            continue
        if '/' in dest or dest.startswith('.'):
            raise SystemExit('%s/files.txt: DEST %r must be a plain file name' % (d, dest))
        if src == '@empty':
            out.append((dest, mode, None))
            continue
        if src == '@DOOM_WAD':
            if os.path.isfile(DOOM_WAD):
                out.append((dest, mode, DOOM_WAD))
            continue                                    # optional: the app reports "no WAD"
        if src.startswith('@AA_CERT/'):
            if target != 'image':
                raise SystemExit('%s/files.txt: the AA head-unit certificate/key may go into emulator images only (CLAUDE.md §6 item 3)' % d)
            p = os.path.join(AA_CERT, src.split('/', 1)[1])
        else:
            p = os.path.join(d, src)
        if not os.path.isfile(p):
            raise SystemExit('%s: missing %s (build the app: sh %s/build.sh)' % (name, p if not src.startswith('@') else src, d))
        out.append((dest, mode, p))
    if not any(f[0] == 'app.conf' for f in out):
        raise SystemExit('%s/files.txt: no app.conf' % d)
    return out


def tar_stream(name: str, target: str) -> bytes:
    """the app as an uncompressed tar of NAME/DEST entries (numeric owner root, the files' modes from files.txt)"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w', format=tarfile.USTAR_FORMAT) as t:
        di = tarfile.TarInfo(name)
        di.type, di.mode, di.uid, di.gid, di.uname, di.gname = tarfile.DIRTYPE, 0o755, 0, 0, 'root', 'root'
        t.addfile(di)
        for dest, mode, src in files(name, target):
            data = b'' if src is None else open(src, 'rb').read()
            ti = tarfile.TarInfo('%s/%s' % (name, dest))
            ti.size, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), mode, 0, 0, 'root', 'root'
            t.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


def main():
    a = sys.argv[1:]
    if len(a) == 5 and a[0] == 'spec':
        _, name, target, prefix, empty = a
        print(','.join('%s/%s=%s' % (prefix, dest, src or empty) for dest, _, src in files(name, target)))
    elif len(a) == 3 and a[0] == 'list':
        for dest, mode, src in files(a[1], a[2]):
            print('%s %o %s' % (dest, mode, src or '(empty)'))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
