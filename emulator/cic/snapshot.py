"""Boot snapshots.  EMULATOR ONLY.

A snapshot is the whole emulated CIC at the moment the HMI is ready (menu drawn, NetworkMaster bootstrap done): the QEMU migration
stream (CPU, RAM, every device; patch 0035 makes the sh4/r2d machine migratable), the unit's disk files as they were at that moment (NV
windows, HDD), and the host-side facts (console history, boot timings).  A run started from it continues exactly where the cold boot
that made it was.

Validity: the key is a hash of every input that changes what the guest sees up to that point (QEMU binary, image, QEMU arguments,
profile and its flash dumps, the factory HDD, every option that types something into the guest, the tool's own sources).  Any change
gives another key, so a stale snapshot is never used; old entries are pruned (count and size cap).

    sn = Snap(kind, inputs, files=[(name, path, how)], mode='auto'|'off'|'refresh', eligible=True, why='')
    sn.action                      'restore' | 'create' | 'cold' (+ sn.why)
    sn.prepare_restore()           before QEMU starts: the snapshot's disk files over the unit's (APFS clones)
    sn.qemu_args()                 ['-incoming', 'defer'] when restoring, else []
    facts, console = sn.restore(qmp)        QEMU started with qemu_args(): load the state (VM stays paused; the caller sends 'cont')
    sn.save(qmp, facts, console)            at HMI-ready of a cold boot: stop, migrate to file, copy disks, cont
qmp(cmds) -> [responses] is the QMP helper of the running machine.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

import paths

STORE = paths.SNAPSHOTS
FORMAT = 3                       # bump when the stored layout or the restore procedure changes
MAX_ENTRIES = 16
MAX_BYTES = 24 << 30             # allocated bytes (st_blocks), clones counted in full: a safe over-estimate
_IDCACHE = os.path.join(STORE, '.filehash.json')

def file_id(path):
    """sha256 of a file's content, cached by (path, inode, size, mtime_ns)"""
    st = os.stat(path); k = '%s|%d|%d|%d' % (os.path.abspath(path), st.st_ino, st.st_size, st.st_mtime_ns)
    try: c = json.load(open(_IDCACHE))
    except (OSError, ValueError): c = {}
    if k in c: return c[k]
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''): h.update(b)
    c[k] = h.hexdigest(); os.makedirs(STORE, exist_ok=True)
    try:
        with open(_IDCACHE + '.tmp', 'w') as f: json.dump(c, f)
        os.replace(_IDCACHE + '.tmp', _IDCACHE)
    except OSError: pass
    return c[k]

def _qmp_ok(r, what):
    for x in r:
        if 'error' in x: raise RuntimeError('%s: %s' % (what, x['error'].get('desc', x['error'])))
    return r

def _copy_mmap(src, dst):
    """plain read/write copy: a file QEMU has mmap'ed (share=on) may hold dirty pages that a clone would not see"""
    with open(src, 'rb') as i, open(dst + '.tmp', 'wb') as o:
        for b in iter(lambda: i.read(1 << 22), b''): o.write(b)
    os.replace(dst + '.tmp', dst)

def _clone(src, dst):
    subprocess.run((['cp', '-c'] if sys.platform == 'darwin' else ['cp', '--reflink=auto', '--sparse=always']) + [src, dst + '.tmp'], check=True); os.replace(dst + '.tmp', dst)

class Snap:
    def __init__(s, kind, inputs, files=(), mode='auto', eligible=True, why=''):
        s.kind = kind; s.files = list(files); s.mode = mode
        s.inputs = dict(inputs, _format=FORMAT, _kind=kind, _files=[n for n, _, _ in s.files])
        s.key = hashlib.sha256(json.dumps(s.inputs, sort_keys=True).encode()).hexdigest()
        s.dir = os.path.join(STORE, '%s-%s' % (kind, s.key[:20]))
        s.caps = [{'capability': 'x-ignore-shared', 'state': True}] if any(h == 'mmap' for _, _, h in s.files) else []
        s.saved = None; s.restored = False
        if mode == 'off': s.action, s.why = 'cold', 'snapshots off (--snapshot off)'
        elif not eligible: s.action, s.why = 'cold', why
        elif mode == 'refresh': s.action, s.why = 'create', 'refresh: cold boot, the snapshot is made again'
        elif s.valid(): s.action, s.why = 'restore', 'snapshot %s' % os.path.basename(s.dir)
        else: s.action, s.why = 'create', 'no snapshot for these inputs yet (key %s)' % s.key[:12]
    def valid(s):
        try: m = json.load(open(os.path.join(s.dir, 'meta.json')))
        except (OSError, ValueError): return False
        return m.get('key') == s.key and all(os.path.exists(os.path.join(s.dir, 'f-' + n)) for n, _, _ in s.files) \
            and os.path.exists(os.path.join(s.dir, 'vm.mig'))
    # ---- restore ----
    def qemu_args(s): return ['-incoming', 'defer'] if s.action == 'restore' else []
    def prepare_restore(s):
        for n, path, how in s.files: _clone(os.path.join(s.dir, 'f-' + n), path)
    def restore(s, qmp, timeout=120):
        t0 = time.time()
        _qmp_ok(qmp(([{'execute': 'migrate-set-capabilities', 'arguments': {'capabilities': s.caps}}] if s.caps else []) +
                    [{'execute': 'migrate-incoming', 'arguments': {'uri': 'file:' + os.path.join(s.dir, 'vm.mig')}}]), 'migrate-incoming')
        while time.time() - t0 < timeout:
            st = qmp([{'execute': 'query-status'}])[0].get('return', {}).get('status')
            if st not in ('inmigrate', None): break
            time.sleep(0.05)
        if st != 'paused': raise RuntimeError('incoming migration ended in state %s' % st)
        facts = json.load(open(os.path.join(s.dir, 'facts.json'))); con = open(os.path.join(s.dir, 'console.bin'), 'rb').read()
        os.utime(os.path.join(s.dir, 'meta.json'))                  # last used (pruning)
        s.restored = True; s.load_s = round(time.time() - t0, 2)
        return facts, con
    # ---- save ----
    def save(s, qmp, facts, console, timeout=300):
        t0 = time.time(); os.makedirs(STORE, exist_ok=True)
        tmp = s.dir + '.tmp-%d' % os.getpid(); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
        _qmp_ok(qmp([{'execute': 'stop'}]), 'stop')
        try:
            _qmp_ok(qmp(([{'execute': 'migrate-set-capabilities', 'arguments': {'capabilities': s.caps}}] if s.caps else []) +
                        [{'execute': 'migrate', 'arguments': {'uri': 'file:' + os.path.join(tmp, 'vm.mig')}}]), 'migrate')
            while time.time() - t0 < timeout:
                st = qmp([{'execute': 'query-migrate'}])[0].get('return', {}).get('status')
                if st in ('completed', 'failed', 'cancelled'): break
                time.sleep(0.05)
            if st != 'completed': raise RuntimeError('migration to file: %s' % st)
            for n, path, how in s.files: (_copy_mmap if how == 'mmap' else _clone)(path, os.path.join(tmp, 'f-' + n))
        finally:
            _qmp_ok(qmp([{'execute': 'cont'}]), 'cont')          # the cold run goes on as if nothing happened (guest clock was stopped)
        json.dump(facts, open(os.path.join(tmp, 'facts.json'), 'w'), indent=1)
        open(os.path.join(tmp, 'console.bin'), 'wb').write(console)
        json.dump({'key': s.key, 'inputs': s.inputs, 'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'caps': s.caps},
                  open(os.path.join(tmp, 'meta.json'), 'w'), indent=1)
        old = s.dir + '.old-%d' % os.getpid()
        if os.path.exists(s.dir): os.rename(s.dir, old)
        os.rename(tmp, s.dir); shutil.rmtree(old, ignore_errors=True)
        s.saved = s.dir; s.save_s = round(time.time() - t0, 2)
        prune(keep=s.dir)
        return s.dir

def _alloc(d):
    n = 0
    for r, _, fs in os.walk(d):
        for f in fs:
            try: n += os.stat(os.path.join(r, f)).st_blocks * 512
            except OSError: pass
    return n

def prune(keep=None):
    """oldest-used first, until <= MAX_ENTRIES entries and <= MAX_BYTES; leftovers of crashed saves go too"""
    if not os.path.isdir(STORE): return
    ent = []
    for n in os.listdir(STORE):
        p = os.path.join(STORE, n)
        if not os.path.isdir(p): continue
        if '.tmp-' in n or '.old-' in n:
            try:
                if time.time() - os.path.getmtime(p) > 3600: shutil.rmtree(p, ignore_errors=True)
            except OSError: pass
            continue
        try: ent.append((os.path.getmtime(os.path.join(p, 'meta.json')), p))
        except OSError: shutil.rmtree(p, ignore_errors=True)
    ent.sort(); sizes = {p: _alloc(p) for _, p in ent}; tot = sum(sizes.values())
    while ent and (len(ent) > MAX_ENTRIES or tot > MAX_BYTES):
        _, p = ent.pop(0)
        if p == keep: continue
        tot -= sizes[p]; shutil.rmtree(p, ignore_errors=True)

def sources_id(files):
    """content hash of the tool's own sources (any edit gives a new key: never a stale snapshot)"""
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(os.path.basename(p).encode()); h.update(open(p, 'rb').read())
    return h.hexdigest()


def entries() -> list[dict]:
    """stored snapshots, oldest first: name, kind, created, allocated bytes"""
    out = []
    if not os.path.isdir(STORE):
        return out
    for n in sorted(os.listdir(STORE)):
        p = os.path.join(STORE, n)
        try:
            with open(os.path.join(p, 'meta.json')) as f:
                m = json.load(f)
        except (OSError, ValueError):
            continue
        out.append({'name': n, 'kind': m.get('inputs', {}).get('_kind'), 'created': m.get('created'), 'bytes': _alloc(p),
                    'last_used': os.path.getmtime(os.path.join(p, 'meta.json'))})
    return sorted(out, key=lambda e: e['last_used'])


def clear() -> int:
    """remove every snapshot; returns how many"""
    n = len(entries())
    if os.path.isdir(STORE):
        for name in os.listdir(STORE):
            p = os.path.join(STORE, name)
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
    return n
