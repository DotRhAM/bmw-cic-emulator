"""Firmware: turn a dump of a car into a profile the emulator boots (`cic firmware import DIR`, `cic usb import`), and list the profiles;
the reading of a unit for `cic car dump`.

A DUMP is a directory with this layout (`cic car dump` and the USB stick's CICDUMP/, written by car/usb/dump.sh, are the same):
    flash/fs0pN.img   raw flash partitions (cp /dev/fs0pN)         EFS_RO/   copy of /mnt/EFS_RO
    hbuser/ hbdata/ hbdebug/   the HDD directories the unit's disk is seeded with
A PROFILE made from it lives in firmware/local/<name>/ (gitignored): profile.json + the dump's needed files + the inputs derived from them.
What is needed, and what each derived input is made of, is written down in the template profile (firmware/profiles/f13-us/needs.txt and
carfs.map); this module only executes those two files.  Reading a dump never writes to it; nothing here writes to the car.

DEVICE NAMES (the one place that says which is which).  On the CAR the flash partitions are /dev/fs0p0..7.  The EMULATOR exposes only the four
flash file systems it runs, under other names: /dev/fs9p0 (= fs0p3, EFS_RO) and /dev/fsAp0, fsAp1, fsAp2 (= fs0p1, fs0p5, fs0p6; see
profile.json "flash"); it has no fs0p0, fs0p2 (the emulator boots its own startup code and image), fs0p4, fs0p7.
"""
import ftplib
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

import paths

from . import console

sys.path.insert(0, paths.IMAGE_BUILDER)
import ifsinfo                               # noqa: E402  (the QNX image parser the image builder uses)

TEMPLATE = paths.DEFAULT_PROFILE
FLASH_DEVICES = {
    'car': {n: '/dev/fs0p%d' % n for n in range(8)},
    'emu': {3: '/dev/fs9p0', 1: '/dev/fsAp0', 5: '/dev/fsAp1', 6: '/dev/fsAp2'},
}
QUEUE_FILE = 'mtp-queue.txt'   # optional dump item: the HMI's MOST startup queue (else the template profile's own is used)
HMI_RW = 'hmi-rw'          # optional dump item: /usr/Hmi/data/rw of the car (-> /mnt/HBpersistence/Hmi/data/rw), the HMI's own rw store
NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$')


# ---------------------------------------------------------------- the manifest
class Needs:
    """firmware/profiles/<template>/needs.txt"""
    def __init__(self, profile_dir: str):
        self.flash, self.efs, self.hbdata, self.seed, self.skip = {}, {}, {}, {}, []
        with open(os.path.join(profile_dir, 'needs.txt')) as f:
            for ln in f:
                ln = ln.split('#', 1)[0].split()
                if not ln:
                    continue
                kind, path = ln[0], ln[1]
                size = int(ln[2]) if len(ln) > 2 else None
                if kind == 'skip':
                    self.skip.append(path)
                else:
                    {'flash': self.flash, 'efs': self.efs, 'hbdata': self.hbdata, 'seed': self.seed}[kind][path] = size

    def total_bytes(self) -> int:
        return sum(s or 0 for d in (self.flash, self.efs, self.seed) for s in d.values())

    def items(self):
        """(kind, path, rel path inside the dump, bytes) of every needed item"""
        for p, s in self.flash.items():
            yield 'flash', p, 'flash/' + p, s
        for p, s in self.efs.items():
            yield 'efs', p, 'EFS_RO/' + p, s
        for p, s in self.hbdata.items():
            yield 'hbdata', p, 'hbdata/' + p, s
        for p, s in self.seed.items():
            yield 'seed', p, p, s


def read_map(profile_dir: str):
    """carfs.map -> [(output, kind, path, options)]"""
    rows = []
    with open(os.path.join(profile_dir, 'carfs.map')) as f:
        for ln in f:
            ln = ln.split('#', 1)[0].split()
            if not ln:
                continue
            kind, _, path = ln[1].partition(':')
            rows.append((ln[0], kind, path, ln[2:]))
    return rows


def check_dump(dump: str, needs: Needs) -> tuple[list[str], int]:
    """(problems, bytes found): every needed item present in the dump, flash images and tools with the size the manifest expects"""
    problems, found = [], 0
    for kind, path, rel, size in needs.items():
        p = os.path.join(dump, rel)
        if not os.path.exists(p):
            problems.append('missing %s' % rel + ('/' if kind == 'seed' else ''))
        elif kind == 'flash' and size and os.path.getsize(p) != size:
            problems.append('%s is %d bytes, expected %d (a partial copy?)' % (rel, os.path.getsize(p), size))
        elif kind == 'seed' and not os.path.isdir(p):
            problems.append('%s is not a directory' % rel)
        elif os.path.isfile(p):
            found += os.path.getsize(p)
    return problems, found


def find_dump(path: str) -> str:
    """the dump directory inside a stick or a directory: PATH/CICDUMP, or PATH itself when it already has flash/"""
    for d in (os.path.join(path, 'CICDUMP'), path):
        if os.path.isdir(os.path.join(d, 'flash')):
            return d
    raise SystemExit('%s holds no dump with flash images (flash/fs0pN.img): make one with `cic car dump` over ssh, or run the USB stick in the car (docs/firmware.md)' % path)


# ---------------------------------------------------------------- deriving the local inputs
class Sources:
    """the places a carfs.map line can name, opened lazily"""
    def __init__(self, dump: str, template: str):
        self.dump, self.template, self._boot, self._img = dump, template, None, None
        self._p2 = None

    def _fs0p2(self) -> bytes:
        if self._p2 is None:
            with open(os.path.join(self.dump, 'flash', 'fs0p2.img'), 'rb') as f:
                self._p2 = f.read()
        return self._p2

    @staticmethod
    def _files(ifs: bytes, ents) -> dict:
        return {e['path']: ifs[e['offset']:e['offset'] + e['fsize']] for e in ents if e['type'] == 'file' and 'offset' in e}

    def boot(self) -> dict:
        """files of the boot image: the startup header is followed by an LZO-compressed imagefs"""
        if self._boot is None:
            raw = self._fs0p2()
            sh = ifsinfo.parse_startup_header(raw)
            if sh['signature'] != 0x00FF7EEB:
                raise SystemExit('fs0p2.img is not a QNX boot image (bad startup signature)')
            unc = ifsinfo.make_uncompressed(raw, sh)
            ifs = unc[sh['startup_size']:]
            self._boot = self._files(ifs, ifsinfo.parse_imagefs(ifs)[1])
        return self._boot

    def img(self) -> dict:
        """files of the ImageFS chained after the boot image (page-aligned 'imagefs' signature past the compressed boot image)"""
        if self._img is None:
            raw = self._fs0p2()
            sh = ifsinfo.parse_startup_header(raw)
            at = raw.find(b'imagefs', sh['stored_size'])
            while at >= 0 and at % 4096:
                at = raw.find(b'imagefs', at + 1)
            if at < 0:
                raise SystemExit('fs0p2.img has no chained ImageFS')
            ifs = raw[at:]
            self._img = self._files(ifs, ifsinfo.parse_imagefs(ifs)[1])
        return self._img

    def read(self, kind: str, path: str, opts: list[str], done: dict) -> bytes:
        if kind in ('boot', 'img'):
            files = self.boot() if kind == 'boot' else self.img()
            if path not in files:
                raise SystemExit('%s: not in the %s image of fs0p2.img (a different firmware version than the template profile %s?)' % (path, kind, self.template))
            b = files[path]
            if 'trim=elf' in opts:
                b = b[:_elf_end(b)]
            return b
        if kind in ('efs', 'hbdata'):
            p = os.path.join(self.dump, 'EFS_RO' if kind == 'efs' else 'hbdata', path)
            if not os.path.isfile(p):
                raise SystemExit('missing %s/%s in the dump' % ('EFS_RO' if kind == 'efs' else 'hbdata', path))
            with open(p, 'rb') as f:
                return f.read()
        if kind == 'copy':
            return done[path]
        if kind == 'template':
            p = os.path.join(paths.profile_data(self.template), path)
            if not os.path.isfile(p):
                raise SystemExit('missing %s: this input is the template profile\'s own (docs/firmware.md, "Open items")' % p)
            with open(p, 'rb') as f:
                return f.read()
        raise SystemExit('carfs.map: unknown source kind %r' % kind)


def _elf_end(b: bytes) -> int:
    """end of the last program-header segment of a 32-bit little-endian ELF (the file is stored padded to a page)"""
    if b[:4] != b'\x7fELF':
        raise SystemExit('trim=elf on a file that is not an ELF')
    phoff, = struct.unpack_from('<I', b, 28)
    phentsize, phnum = struct.unpack_from('<HH', b, 42)
    return max(off + fs for _, off, _, _, fs, *_ in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)))


def _clone(src: str, dst: str):
    """copy a big file: an APFS clone when the volume offers it (instant), else a copy"""
    if sys.platform == 'darwin' and subprocess.run(['cp', '-c', src, dst], stderr=subprocess.DEVNULL).returncode == 0:
        return
    shutil.copyfile(src, dst)


def import_dump(dump: str, name: str, template: str = TEMPLATE, force: bool = False, log=console.say) -> str:
    """check the dump, build firmware/local/<name>/ next to it and move it into place; returns the profile directory"""
    if not NAME_RE.match(name):
        raise SystemExit('profile name %r: letters, digits, . _ - only' % name)
    tdir = paths.profile_dir(template)
    needs = Needs(tdir)
    problems, found = check_dump(dump, needs)
    if problems:
        raise SystemExit('the dump %s is incomplete for the emulator (needs.txt of profile %s):\n  %s\nnothing was imported' % (dump, template, '\n  '.join(problems)))
    dest = os.path.join(paths.LOCAL, name)
    if os.path.exists(dest) and not force:
        raise SystemExit('%s exists: pick another --name, or --force to replace it' % os.path.relpath(dest, paths.ROOT))
    tmp = dest + '.importing'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        log('importing %s (%.0f MB needed) as profile %s' % (dump, needs.total_bytes() / 1e6, name))
        os.makedirs(os.path.join(tmp, 'flash'))
        for p in needs.flash:
            _clone(os.path.join(dump, 'flash', p), os.path.join(tmp, 'flash', p))
        for d in needs.seed:
            shutil.copytree(os.path.join(dump, d), os.path.join(tmp, 'seed', d), symlinks=True, ignore=_seed_ignore(dump, needs.skip))
        src, done, n = Sources(dump, template), {}, 0
        for out, kind, path, opts in sorted(read_map(tdir), key=lambda r: r[1] == 'copy'):    # copy: of an output made before
            b = src.read(kind, path, opts, done)
            done[out] = b
            o = os.path.join(tmp, out)
            os.makedirs(os.path.dirname(o), exist_ok=True)
            with open(o, 'wb') as f:
                f.write(b)
            os.chmod(o, 0o644)
            n += 1
        log('derived %d inputs from fs0p2 and EFS_RO' % n)
        if os.path.isfile(os.path.join(dump, QUEUE_FILE)):       # optional: the dump brings its own MOST startup queue
            shutil.copyfile(os.path.join(dump, QUEUE_FILE), os.path.join(tmp, 'carfs', 'hmi', 'mtp-queue.txt'))
            log('MOST startup queue from the dump (%s), not the template\'s' % QUEUE_FILE)
        prof = json.load(open(os.path.join(tdir, 'profile.json')))
        rel = os.path.relpath(dest, paths.ROOT)
        prof['_comment'] = 'PROFILE %s: imported from a dump of a car by `cic firmware import` / `cic usb import` (template profile %s). Paths are relative to the repo root.' % (name, template)
        prof['name'], prof['image'] = name, name + '.ifs'
        prof['firmware'] = {'root': rel + '/root', 'usr': rel + '/usr', 'efs': rel + '/EFS_RO', 'installer_carfs': rel + '/installer-carfs'}
        prof['flash']['dir'] = rel + '/flash'
        prof['hdd']['seed']['src'] = rel + '/seed'
        prof.pop('hmi_rw', None)
        if os.path.isdir(os.path.join(dump, HMI_RW)):          # optional: the HMI's rw store (the image seeds it when present)
            shutil.copytree(os.path.join(dump, HMI_RW), os.path.join(tmp, HMI_RW), symlinks=False)
            prof['hmi_rw'] = rel + '/' + HMI_RW
            log('copied the HMI rw store (%s/)' % HMI_RW)
        with open(os.path.join(tmp, 'profile.json'), 'w') as f:
            json.dump(prof, f, indent=1)
        for fn in ('coding.args', 'needs.txt', 'carfs.map'):
            shutil.copyfile(os.path.join(tdir, fn), os.path.join(tmp, fn))
        json.dump({'source': os.path.abspath(dump), 'template': template, 'flash_sha256': {p: _sha(os.path.join(tmp, 'flash', p)) for p in needs.flash}},
                  open(os.path.join(tmp, 'import.json'), 'w'), indent=1)
        if os.path.exists(dest):
            shutil.rmtree(dest)
        os.replace(tmp, dest)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    missing = local_missing(name)
    if missing:
        raise SystemExit('internal error: imported profile %s lacks %s' % (name, missing[:3]))
    log('profile %s is ready: cic run --profile %s   (first build its images: `cic image build --profile %s`)' % (name, name, name))
    return dest


def _seed_ignore(dump: str, skips: list[str]):
    def ignore(d, names):
        rel = os.path.relpath(d, dump)
        return [n for n in names if any(os.path.normpath(os.path.join(rel, n)) == s or os.path.normpath(os.path.join(rel, n)).startswith(s + '/') for s in skips)]
    return ignore


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()


# ---------------------------------------------------------------- profiles
def local_missing(name: str) -> list[str]:
    """what a profile's inputs lack: the flash images, seed directories, and every output of its carfs.map"""
    d = paths.profile_dir(name)
    if not os.path.isfile(os.path.join(d, 'profile.json')):
        return ['profile.json']
    prof = json.load(open(os.path.join(d, 'profile.json')))
    miss = []
    root = paths.ROOT
    fl = prof['flash']
    for w in fl['windows'].values():
        miss += [os.path.join(fl['dir'], img) for img, _ in w['parts'] if not os.path.exists(os.path.join(root, fl['dir'], img))]
    seed = prof['hdd']['seed']
    miss += [os.path.join(seed['src'], x) for x in seed['dirs'] if not os.path.isdir(os.path.join(root, seed['src'], x))]
    fw = prof['firmware']
    base = os.path.dirname(os.path.join(root, fw['installer_carfs']))               # the profile's local directory
    if os.path.exists(os.path.join(d, 'carfs.map')):
        trees = {'root': fw['root'], 'usr': fw['usr'], 'EFS_RO': fw['efs']}          # these outputs live where profile.json says (the tracked f13-us: its dumps)
        for o, *_ in read_map(d):
            top, _, rest = o.partition('/')
            p = os.path.join(root, trees[top], rest) if top in trees else os.path.join(base, o)
            if not os.path.exists(p):
                miss.append(os.path.relpath(p, root))
    return miss


def profiles() -> list[dict]:
    """every profile: tracked ones (firmware/profiles) and imported ones (firmware/local/<name>/profile.json)"""
    out = []
    for where, base in (('tracked', paths.PROFILES), ('imported', paths.LOCAL)):
        for n in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            if os.path.isfile(os.path.join(base, n, 'profile.json')) and not (where == 'imported' and os.path.isfile(os.path.join(paths.PROFILES, n, 'profile.json'))):
                m = local_missing(n)
                out.append({'name': n, 'kind': where, 'ready': not m, 'missing': m})
    return out


# ---------------------------------------------------------------- reading a unit (`cic car dump`): nothing is written on it
def connect_module(target: str | None):
    """car/tools/connect.py (its guard and ssh settings) for the CIC_TARGET given (default: the environment's)"""
    if target:
        os.environ['CIC_TARGET'] = target
    sys.path.insert(0, paths.CAR_TOOLS)
    import importlib
    import connect
    return importlib.reload(connect)


def pull_ssh(dump: str, c, say, step) -> list[str]:
    """the needed items of the unit over ssh into DUMP (the layout above); C: connect_module(), its ssh works.  Every command passes
    connect.guard(); the flash is read with `cat /dev/...` (a read of the device), directories with `tar cf -` to stdout.
    SAY(text): one line per item; STEP(bytes, name): progress.  Returns the problems (a partition the target does not have, a failed copy)."""
    kind = 'emu' if c.cictarget.is_emu() else 'car'
    needs = Needs(paths.profile_dir(TEMPLATE))
    key, user = c.ssh_key_path(None), c.ssh_user()
    problems = []

    def run(line: str, out, name: str):
        """the output of a command into the file OUT"""
        allowed, reason = c.guard(line)
        if not allowed:
            raise SystemExit('refused by the guard, nothing sent: %s' % reason)
        with tempfile.TemporaryFile() as err:
            p = subprocess.Popen(c.ssh_argv(user, c.HOST, c.PORT_SSH, key, line), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err)
            while b := p.stdout.read(1 << 18):
                out.write(b)
                step(len(b), name)
            if p.wait():
                err.seek(0)
                raise RuntimeError('%s: exit %d %s' % (line[:60], p.returncode, err.read().decode('utf-8', 'replace').strip()[-200:]))

    def names(path: str) -> list[str]:
        b = io.BytesIO()
        run('/bin/ls %s' % path, b, path)
        return [n for n in b.getvalue().decode('utf-8', 'replace').split() if n not in ('.', '..')]

    os.makedirs(os.path.join(dump, 'flash'), exist_ok=True)
    for fname in needs.flash:
        n = int(re.search(r'fs0p(\d)', fname).group(1))
        dev = FLASH_DEVICES[kind].get(n)
        if not dev:
            problems.append('%s: the %s has no partition fs0p%d (%s)' % (fname, kind, n, 'the emulator boots its own startup image' if n == 2 else 'not exposed'))
            continue
        say('read %s -> flash/%s' % (dev, fname))
        p = os.path.join(dump, 'flash', fname)
        try:
            with open(p, 'wb') as f:
                run('cat %s' % dev, f, dev)
        except RuntimeError as e:                          # half an image is worse than none
            os.remove(p)
            problems.append('%s: %s' % (fname, e))

    def pull_tar(frm: str, items: list[str], to: str):
        os.makedirs(to, exist_ok=True)
        with tempfile.TemporaryFile() as data:
            run('cd %s && /mnt/EFS_RO/opt/bin/tar cf - %s' % (frm, ' '.join(items)), data, frm)
            data.seek(0)
            with tarfile.open(fileobj=data, mode='r:') as t:
                for m in t.getmembers():
                    if m.name.startswith('/') or '..' in m.name.split('/'):
                        raise SystemExit('refusing tar member %r' % m.name)
                t.extractall(to, filter='data')

    say('read /mnt/EFS_RO files -> EFS_RO/')
    try:
        pull_tar('/mnt/EFS_RO', sorted(needs.efs), os.path.join(dump, 'EFS_RO'))
    except (RuntimeError, tarfile.TarError) as e:
        problems.append('EFS_RO: %s' % e)
    try:                                                    # optional: the HMI's rw store (read; a unit without it is not a problem)
        items = names('/usr/Hmi/data/rw/')
        if items:
            say('read /usr/Hmi/data/rw (%d entries) -> %s/' % (len(items), HMI_RW))
            pull_tar('/usr/Hmi/data/rw', items, os.path.join(dump, HMI_RW))
    except (RuntimeError, tarfile.TarError) as e:
        say('no HMI rw store read (%s): the image will start the HMI with an empty one' % str(e)[:80])
    for d in needs.seed:
        skip = {s.split('/', 1)[1] for s in needs.skip if s.startswith(d + '/')}
        try:
            items = [n for n in names('/mnt/%s' % d) if n not in skip]
            say('read /mnt/%s (%d entries) -> %s/' % (d, len(items), d))
            pull_tar('/mnt/' + d, items, os.path.join(dump, d))
        except (RuntimeError, tarfile.TarError) as e:
            problems.append('%s: %s' % (d, e))
    return problems


def pull_ftp(dump: str, f, stage, say, step) -> list[str]:
    """what FTP can read of the needed items; F: an FTP session of car/installer/stage.py (STAGE).  The unit's ftpd serves plain files only:
    no flash partition ("550 not a plain file").  Returns the problems."""
    needs, problems = Needs(paths.profile_dir(TEMPLATE)), []

    def fetch(remote: str, rel: str) -> bool:
        p = os.path.join(dump, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            with open(p, 'wb') as o:
                f.retrbinary('RETR %s' % remote, lambda b: (o.write(b), step(len(b), remote)))
            return True
        except ftplib.error_perm as e:
            os.remove(p)
            problems.append('%s: %s' % (rel, e))
            return False

    def tree(remote: str, rel: str, skip=()):
        odd: list[str] = []
        files = stage.ls_tree(f, remote, odd=odd, skip=skip)
        say('read %s (%d files) -> %s/' % (remote, len(files), rel))
        for r, size in files:
            if fetch('%s/%s' % (remote, r), '%s/%s' % (rel, r)) and os.path.getsize(os.path.join(dump, rel, r)) != size:
                problems.append('%s/%s: %d bytes, listed with %d' % (rel, r, os.path.getsize(os.path.join(dump, rel, r)), size))
        problems.extend('%s/%s: not a plain file' % (rel, o) for o in odd)

    say('read /mnt/EFS_RO files -> EFS_RO/')
    for p in sorted(needs.efs):
        fetch('/mnt/EFS_RO/' + p, 'EFS_RO/' + p)
    tree('/mnt/HBpersistence/Hmi/data/rw', HMI_RW)           # what /usr/Hmi/data/rw points to
    for d in needs.seed:
        tree('/mnt/' + d, d, {s.split('/', 1)[1] for s in needs.skip if s.startswith(d + '/')})
    return problems
