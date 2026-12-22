"""The example car (`cic firmware scrub`).
  scrub         offline: build the example set from the default profile's inputs and check it: no value of the owner's denylist (built here,
                at run time, from the ORIGINAL inputs; never written anywhere) in any output file or in any tracked file of the repository,
                the owner's inputs unchanged, every queue message intact (lengths), the SQLite files sound, fs0p5 the same size with its FSC
                certificate and coding files untouched, the HDD seed without crash dumps, caches and our own files
  example-boot  the example set imported as a profile boots to the HMI, fake-mtp sends it every replaced message, Radio > FM and
                Telephone open (screenshots).  The emulator draws none of the replaced values, for the owner's profile alike
                (docs/firmware.md, "The example car")
Reports name categories and counts only: never an owner's value."""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

import paths

from .. import firmware, scrub
from ..screen import nonblack, pdiff
from .harness import Test

NAME = 't-example'


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, '-m', 'cic', *args], capture_output=True, text=True)


def _stamp(paths_: list[str]) -> dict:
    out = {}
    for top in paths_:
        if os.path.isfile(top):
            st = os.stat(top)
            out[top] = (st.st_size, st.st_mtime_ns)
            continue
        for dp, _, fs in os.walk(top):
            for f in fs:
                p = os.path.join(dp, f)
                if not os.path.islink(p):
                    st = os.stat(p)
                    out[p] = (st.st_size, st.st_mtime_ns)
    return out


def run(t: Test) -> int:
    tmp = tempfile.mkdtemp(prefix='cic-scrub-test-')
    out = os.path.join(tmp, 'example')
    try:
        inp = scrub.Inputs()
        before = _stamp([inp.flash, inp.seed, inp.queue] + ([inp.hmi_rw] if inp.hmi_rw else []))
        t0 = time.time()
        r = cli('firmware', 'scrub', '--out', out)
        t.save('scrub.log', r.stdout + r.stderr)
        t.C('cic firmware scrub writes the example set', r.returncode == 0 and os.path.isfile(os.path.join(out, scrub.SCRUB_FILE)),
            '%.0f s; %s' % (time.time() - t0, (r.stdout + r.stderr).strip().splitlines()[-1][:120] if (r.stdout + r.stderr).strip() else ''))
        if r.returncode != 0:
            return t.finish()
        rec = json.load(open(os.path.join(out, scrub.SCRUB_FILE)))
        t.C('the owner\'s inputs (dump, queue, HMI rw store) are unchanged (size and mtime of every file)',
            _stamp([inp.flash, inp.seed, inp.queue] + ([inp.hmi_rw] if inp.hmi_rw else [])) == before, '%d files' % len(before))
        # the denylist, built here from the original inputs
        deny = scrub.build_denylist(inp)
        cats = deny.categories()
        t.C('denylist built from the original inputs (in memory)', len(deny.text) > 100 and 'contact' in cats and 'phone name' in cats and 'radio station' in cats,
            '%d values: %s; %d dropped as stock firmware' % (len(deny.text) + len(deny.bins), ', '.join('%s %d' % kv for kv in sorted(cats.items())), deny.dropped_stock))
        stock = {scrub._sha(p) for p in inp.stock()}
        res = scrub.scan(out, deny, stock)
        t.C('no owner value in any file of the example set', res['files'] > 20 and not res['hits'],
            '%d files read, %d identical to stock firmware; hits (categories and counts): %s' % (res['files'], res['skipped_stock'], json.dumps(res['hits'])))
        res_all = scrub.scan(out, deny)
        t.C('... also when the stock-identical files are read', not res_all['hits'], '%d files' % res_all['files'])
        tracked = [os.path.join(paths.ROOT, f) for f in subprocess.run(['git', '-C', paths.ROOT, 'ls-files'], capture_output=True, text=True).stdout.split('\n') if f]
        tracked = [f for f in tracked if os.path.isfile(f) and os.path.getsize(f) < 20 << 20]
        # (the identifying values only: media titles and single names are ordinary words that docs and code use too)
        ident = [s for s, c in deny.text.items() if c in ('phone number', 'phone name', 'contact', 'persistence')
                 or (c == 'contact book' and re.search(r'[\s,@]|\d{7}', s.strip()))]
        m = scrub.Matcher(ident)
        bad = [os.path.relpath(f, paths.ROOT) for f in tracked if m.found(open(f, 'rb').read())]
        bins = [os.path.relpath(f, paths.ROOT) for f in tracked if any(x in open(f, 'rb').read() for x in deny.bins)]
        t.C('no identifying owner value (numbers, phone and contact names, addresses, Bluetooth addresses) in any tracked file',
            not bad and not bins, '%d files, %d values; hits in %s' % (len(tracked), len(ident), (bad + bins)[:5]))
        # the queue
        a = open(inp.queue).read().splitlines()
        b = open(os.path.join(out, scrub.QUEUE_FILE)).read().splitlines()[1:]
        msgs = [x for x in b if x.strip() and not x.startswith('#')]
        ok = len(a) - 1 == len(b) and all(len(x) == len(y) for x, y in zip(a[1:], b))
        lens = all(len(bytes.fromhex(x.replace(' ', ''))) == int(x.split()[0] + x.split()[1], 16) for x in msgs if len(x.split()) >= 12)
        q = rec['items'][scrub.QUEUE_FILE]
        t.C('queue: same messages, every length field still right, personal values replaced',
            ok and lens and q['phone names'] >= 3 and q['contact names'] >= 1 and q['radio station names'] >= 1,
            '%d messages, %d changed: %s' % (q['messages'], q['messages changed'], ', '.join('%s %d' % (k, v) for k, v in q.items() if k not in ('messages', 'messages changed', 'action'))))
        # SQLite
        sq = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(out, 'hbuser')) for f in fs if open(os.path.join(dp, f), 'rb').read(16) == b'SQLite format 3\0']
        bad = []
        for p in sq:
            c = sqlite3.connect('file:%s?mode=ro' % p, uri=True)
            if c.execute('pragma integrity_check').fetchone()[0] != 'ok' or c.execute('pragma freelist_count').fetchone()[0]:
                bad.append(os.path.relpath(p, out))
            c.close()
        cb = sqlite3.connect('file:%s?mode=ro' % os.path.join(out, 'hbuser/SQL/contactbook_20101214.db'), uri=True)
        n_c = cb.execute('select count(*) from contact_card_phone').fetchone()[0]
        n_o = sqlite3.connect('file:%s?mode=ro&immutable=1' % os.path.join(inp.seed, 'hbuser/SQL/contactbook_20101214.db'), uri=True).execute('select count(*) from contact_card_phone').fetchone()[0]
        t.C('SQLite files pass integrity_check with no free pages (no deleted rows left); the contact book keeps its %d contacts' % n_o,
            sq and not bad and n_c == n_o, '%d files; bad %s' % (len(sq), bad))
        # fs0p5
        o5, n5 = os.path.join(inp.flash, 'fs0p5.img'), os.path.join(out, 'flash', 'fs0p5.img')
        same_size = os.path.getsize(o5) == os.path.getsize(n5)
        ident = []
        if os.path.isdir(inp.hbpers):                          # FSC certificates and coding values: their bytes are still in the image
            nb = open(n5, 'rb').read()
            for f in sorted(os.listdir(inp.hbpers)):
                if re.match(r'(fcert|rcert|scert)\.swt$|CVALUE.*\.CVA$|mw\.spp', f):
                    data = open(os.path.join(inp.hbpers, f), 'rb').read()
                    if len(data) >= 8:
                        ident.append(data in nb)
        f5 = rec['items']['flash/fs0p5.img']
        t.C('fs0p5: same size, only replaced bytes changed; FSC certificate and coding files still byte-identical inside it',
            same_size and ident and all(ident), '%d replacements, %d bytes changed; %d of %d identity files found intact' % (
                f5['replacements'], f5['bytes changed'], sum(ident), len(ident)))
        # the seed
        names = {os.path.relpath(os.path.join(dp, f), out) for dp, _, fs in os.walk(out) for f in fs}
        leaks = [n for n in names if re.match(r'hbdebug/core/|hbuser/(openssh|tmp|t_|cicapps)|hbuser/textenrolements/.|hbuser/Gracenote/.|'
                                             r'hbuser/online/SGBrowser/.|hbuser/navigation/persistence/.|hbdebug/data03', n)]
        t.C('seed: no crash dumps, caches, speech grammars, navigation persistence, our own files', not leaks, str(leaks[:4]))
        t.C('size of the example set', True, '%.0f MB' % (rec['size_bytes'] / 1e6))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return t.finish()


def run_boot(t: Test) -> int:
    """import the example set (built into var/release/f13-us when missing), boot, show the made-up data"""
    rel = os.path.join(paths.VAR, 'release', 'f13-us')
    if not os.path.isfile(os.path.join(rel, scrub.SCRUB_FILE)):
        r = cli('firmware', 'scrub', '--out', rel)
        t.C('example set built', r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1][:100] if (r.stdout + r.stderr).strip() else '')
    if firmware.local_missing(NAME) or not os.path.isfile(paths.image(NAME + '.ifs')):
        firmware.import_dump(rel, NAME, force=True, log=lambda *a: None)
        r = cli('image', 'build', 'unit', '--profile', NAME)
        t.C('unit image built from the example profile', r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1][:100])
    q = open(os.path.join(paths.LOCAL, NAME, 'carfs', 'hmi', 'mtp-queue.txt')).read()
    t.C('the example profile carries the example queue (not the template\'s)', q.startswith('# example car'))
    with t.emu('cold', profile=NAME, snapshot='refresh') as e:
        c = e.ctl
        st = c.status()
        p0 = e.shot('menu')
        t.C('example profile: HMI launched and menu drawn', st['boot']['launched'] and nonblack(p0) > 50000,
            '%s s to HMI-ready' % round(st['boot']['ready_s'] or 0))
        # the made-up values reach the HMI: every changed queue message is in fake-mtp's log as sent (the emulator does not draw the
        # station list or the phone book: FM shows only 'Manual', Telephone 'Please wait...', for the owner's profile alike)
        mine = [ln.replace(' ', '') for ln in q.splitlines() if ln and not ln.startswith('#')]
        tmpl = open(os.path.join(paths.LOCAL, firmware.TEMPLATE, 'carfs', 'hmi', 'mtp-queue.txt')).read().splitlines()
        changed = [x for x, y in zip(mine, [ln.replace(' ', '') for ln in tmpl if ln and not ln.startswith('#')]) if x != y]
        long_ = [x[12:20] for x in changed if len(x) * 3 // 2 >= 1023]    # fake-mtp reads queue lines into 1024 bytes: longer ones never
        changed = [x for x in changed if len(x) * 3 // 2 < 1023]          # reach the HMI, for any profile (the 1268-byte FM station list)
        got = [x[12:20] for x in changed if c.sh('/mnt/EFS_RO/opt/bin/grep -c hex=%s /dev/shmem/mtp.log' % x[:300], 60).strip().split()[:1] not in ([], ['0'])]
        t.C('the HMI was sent the example queue: every replaced message (radio lists, current station, phones, phone name, contacts)',
            changed and len(got) == len(changed), '%d of %d replaced messages in fake-mtp\'s log (FBlock, instance, function: %s); too long for fake-mtp\'s queue reader: %s' % (
                len(got), len(changed), ' '.join(got), ' '.join(long_) or 'none'))
        c.key('RADIO')
        p1 = e.settle('radio', p0)
        c.key('enter')
        p2 = e.settle('fm', p1)
        t.C('Radio > FM opens', pdiff(p0, p2) > 100000, p2.replace('.ppm', '.png'))
        c.key('BACK')
        e.settle('back', p2, quiet=8, cap=120)
        c.key('TEL')
        time.sleep(15)
        pt = e.shot('telephone')
        t.C('Telephone page', nonblack(pt) > 50000, pt.replace('.ppm', '.png'))
        t.C('HmiMain alive', e.alive())
    return t.finish()
