"""Scrub: an EXAMPLE CAR made from the default profile's inputs, with the owner's personal data replaced (`cic firmware scrub`).

The output is a dump-shaped directory (the layout `cic firmware import` / `cic usb import` read) holding everything the default profile
reads, where every personal value is replaced by a made-up one of the same shape and size, or reset where its format cannot be edited
safely.  `--import NAME` makes a profile of it.  The owner's own files are only read: private/dumps/ and firmware/local/<template>/ are
never written.

Nothing here prints, logs or stores the owner's strings.  The denylist (every personal string of the original inputs) is built in memory at
run time; reports name categories and counts only.

What each item becomes (docs/firmware.md, "The example car"):
  mtp-queue.txt     the HMI's MOST startup queue: radio station list (names, frequencies, PI codes), paired Bluetooth phones (names and
                    addresses), the connected phone's name, the contact list (names, numbers) replaced; every message is parsed and any
                    other text in it stops the scrub
  hbuser/SQL        contact book: every text value replaced (names, numbers, e-mail, addresses), coordinates and CrossSum set to 0;
                    media library DBs: artists, albums, titles, folders, device names replaced; speech enrolment DB emptied
                    (its phonetic transcriptions cannot be made for invented titles)
  hbuser/textenrolements  compiled speech grammars of the owner's media: left out (reset; rebuilt from the media DB on a car, inferred)
  hbuser/navigation BMW_L6.swap (binary, format unknown: last position and destinations): left out (reset); NavSQLDB.dat: no personal
                    rows, copied through VACUUM
  hbuser/Gracenote, online/SGBrowser  lookup and browser caches: emptied
  hbdebug           crash dumps left out; data03 (serial-number shaped values) left out
  fs0p5.img         HBpersistence: every denylist string found in the flash image (live and stale extents) replaced in place, same
                    length; FSC certificates and coding untouched (an owner decision); binary values (map position, trip, error memory)
                    are not touched
  hmi-rw/           the HMI's rw store: denylist strings replaced in place
  fs0p1, fs0p2, fs0p3, fs0p6, EFS_RO, hbdata   copied unchanged (stock firmware; fs0p6 and hbdata/logisticsdata are the car's SVK:
                    an owner decision)
"""
import hashlib
import json
import os
import re
import shutil
import sqlite3

import paths

from . import firmware

SCRUB_FILE, QUEUE_FILE = firmware.SCRUB_FILE, firmware.QUEUE_FILE
MIN_TEXT, MIN_DIGITS = 4, 7        # denylist: shortest text value, shortest digit string kept


# ---------------------------------------------------------------- the inputs of the default profile
class Inputs:
    """where the template profile's car data is (its profile.json), plus the plain-file copies that only feed the denylist"""
    def __init__(self, template: str = firmware.TEMPLATE):
        self.template = template
        tdir = paths.profile_dir(template)
        self.tdir = tdir
        prof = json.load(open(os.path.join(tdir, 'profile.json')))
        R = lambda p: os.path.join(paths.ROOT, p)
        self.flash = R(prof['flash']['dir'])
        self.seed = R(prof['hdd']['seed']['src'])
        self.efs = R(prof['firmware']['efs'])
        self.hmi_rw = R(prof['hmi_rw']) if prof.get('hmi_rw') else None
        self.queue = os.path.join(paths.LOCAL, template, 'carfs', 'hmi', 'mtp-queue.txt')
        self.needs = firmware.Needs(tdir)
        self.hbpers = os.path.join(paths.DUMPS, 'CICDUMP-20261215-1321', 'files', 'HBpersistence', 'HBpersistence')   # optional
        miss = [p for p in (self.flash, self.seed, self.efs, self.queue) if not os.path.exists(p)]
        if miss:
            raise SystemExit('the inputs of profile %s are not here (%s): the scrub reads the owner\'s dump' % (template, ', '.join(os.path.relpath(m, paths.ROOT) for m in miss)))

    def stock(self) -> list[str]:
        """the stock firmware: files no owner data can be in (the root image, EFS_RO, the HDD's read-only data partition)"""
        out = [os.path.join(self.flash, 'fs0p2.img'), os.path.join(self.flash, 'fs0p3.img')]
        out += [os.path.join(self.efs, p) for p in self.needs.efs]
        hbdata = os.path.join(self.seed, 'hbdata')
        for d, _, fs in os.walk(hbdata):
            rel = os.path.relpath(d, self.seed)
            if any(rel == s or rel.startswith(s + '/') for s in self.needs.skip):
                continue
            out += [os.path.join(d, f) for f in fs]
        return out


# ---------------------------------------------------------------- made-up values
GIVEN = ('Al Bo Cy Ed Eli Ann Amy Ben Dan Eva Gus Ian Jay Kim Lee Liz Max Ned Pam Ray Sam Tom Zoe Abby Alan Anna Bert Cara Dale Drew Emma '
         'Erin Gail Glen Hank Iris Jack Jane Joel Kurt Lena Lisa Lori Mark Mona Nora Owen Paul Rosa Ruth Sara Seth Tara Todd Vera Wade '
         'Adele Alice Bruce Carla Chloe Craig Diana Ellen Ethan Faith Frank Grace Helen Irene Jason Julia Karen Logan Megan '
     'Nolan Paula Quinn Sarah Simon Tracy Wendy Albert Andrea Arthur Daniel Edward Gloria Harold '
         'Leslie Marcus Martha Olivia Philip Rachel Sandra Steven Teresa Abigail Barbara Charles Deborah Eleanor Franklin '
     'Florence Geraldine Gregory Kimberly Margaret Patricia Rosemary Benjamin Frederick Josephine '
         'Christopher Maximilian Bartholomew').split()
FAMILY = ('Ng Li Wu Cox Fox Kay Lee Poe Ray Diaz Ford Gray Hale Hart Hunt Kemp Lane Long Moss Nash Park Ross Shaw Vega Wolf Adams Baker '
          'Banks Brown Burke Clark Davis Ellis Evans Flynn Garza Grant Green Hayes Hicks Hoyle Jones Lyons Marsh Mason Moore Myers '
          'Nolan Owens Perry Price Quinn Rivera Scott Stone Tate Walsh Wells White Young Barnes Carter Castro Dalton Fisher '
          'Fowler Hansen Harper Holmes Hudson Jensen Keller Lawson Mendez Miller Murphy Norris Palmer Parker Porter Reeves '
          'Romero Sawyer Spencer Turner Walker Warren Weaver Bennett Brennan Chapman Collins Dawson Fleming Gardner '
          'Hawkins Jackson Jenkins Johnson Kennedy Lambert Maxwell Mitchell Peterson Robinson Whitaker Wilkinson '
          'Armstrong Blackwell Fitzgerald Montgomery Pemberton Richardson Castellanos Featherstone Worthington Higginbotham').split()
MUSIC = ('Op No Air Mass Rag Aria Song Duet Trio Waltz Fugue Rondo Suite Etude March Dance Nocturne Prelude Sonata Allegro Adagio Largo '
     'Minuet Gavotte Requiem Toccata Fantasia Serenade Overture Concerto Symphony Romance Ballade Impromptu Barcarolle '
         'Scherzo Rhapsody Variations Intermezzo Passacaglia Divertimento Bagatelle Polonaise Mazurka Chaconne Sinfonia Canon '
         'Minor Major Spring Winter Autumn Summer Morning Evening Garden River Meadow Harbor Valley Silver Golden').split()
COMPOSERS = ('Bach Liszt Haydn Verdi Elgar Holst Ravel Satie Grieg Sousa Chopin Mozart Handel Brahms Dvorak Mahler Wagner Joplin Foster '
             'Purcell Vivaldi Debussy Rossini Puccini Schubert Telemann Schumann Paganini Berlioz Bizet Faure Smetana Sibelius Offenbach '
             'Beethoven Pachelbel Mussorgsky Mendelssohn Rachmaninoff Tchaikovsky Boccherini Monteverdi Palestrina Scarlatti').split()
STATION = ('FM AM HD KX WN Jazz Rock News Hits Talk Soul Folk Kids Blues Indie Oldies Gospel Sports Latino Public Country Classic '
           'Alt Pop Mix Hot Easy Lite Cool Wave Star Metro Coast River Retro Urban Smooth Vintage Hometown Classical Traffic').split()
PHONES = ('Pixel 8', 'Pixel 7a', 'Galaxy A5', 'Moto G Play', 'Pixel 8 Pro', 'Galaxy S23', 'iPhone 13', 'Nokia G42', 'OnePlus 11',
          "Sam's Pixel 8 Pro", "Alex's Galaxy S23", "Jo's iPhone 13", 'Family Car Phone', 'Office Phone')
KEEP = {w.lower() for w in ('fm am hd mp3 wma m4a aac wav ogg flac usb usb0 usb1 fs ipod iphone music media audio cd disc track various '
                           'artists artist album unknown the of and a an in on no op ave st rd dr ln blvd hwy n s e w ne nw se sw '
                           'apt suite po box usa us com net org www http https').split()}
STATES = 'AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split()
WORD = re.compile(r'[A-Za-z]+|[0-9]+|[^\x00-\x7f]+')


def _h(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode('utf-8', 'surrogatepass')).digest()[:6], 'big')


def _pools(*lists) -> dict:
    d = {}
    for ls in lists:
        for w in ls:
            d.setdefault(len(w), []).append(w)
    return d


class Faker:
    """deterministic stand-ins.  A word maps to a word of the same length from a pool (case kept); the same original word always gives
    the same stand-in; a stand-in is never one of the owner's own words (avoid)"""
    POOLS = {'name': _pools(GIVEN, FAMILY), 'music': _pools(MUSIC), 'artist': _pools(COMPOSERS, FAMILY), 'station': _pools(STATION),
             'state': _pools(STATES)}

    def __init__(self, avoid: set[str] = frozenset()):
        self.avoid = {a.lower() for a in avoid}
        self.words, self.nums, self.n = {}, {}, 0
        sub = [a for a in self.avoid if len(a) >= MIN_TEXT]           # a stand-in may not even CONTAIN an owner's word
        self.pools = {k: {n: [w for w in ws if not any(a in w.lower() for a in sub)] for n, ws in pl.items()} for k, pl in self.POOLS.items()}

    def word(self, w: str, pool: str = 'name', salt: str = '') -> str:
        """a stand-in of the same character count for one word"""
        if w.lower() in KEEP or w.isdigit():
            return w
        key = (pool, w.lower(), salt)
        if key not in self.words:
            n = len(w)
            cands = [p for p in self.pools[pool].get(n, []) if p.lower() not in self.avoid and p.lower() != w.lower()]
            if not cands:
                cands = [p for p in self.pools['name'].get(n, []) if p.lower() not in self.avoid and p.lower() != w.lower()]
            if cands:
                f = cands[_h(pool + salt + w.lower()) % len(cands)]
            else:                                   # longer than every pool word: syllables
                syl = 'ka lo mi re ta vo ne si da pu'.split()
                f, i = '', _h(w.lower())
                while len(f) < n:
                    f += syl[i % len(syl)]
                    i //= 7
                f = f[:n].capitalize()
            self.words[key] = f
        f = self.words[key]
        if w.isupper() and len(w) > 1:
            return f.upper()
        if w.islower():
            return f.lower()
        if w[:1].isupper():
            return f[:1].upper() + f[1:].lower()
        return f

    def text(self, s: str, pool: str = 'name', digits: bool = False, salt: str = '') -> str:
        """word by word, punctuation and spacing kept; digits faked too when digits=True (phone numbers, house numbers, postal codes)"""
        def sub(m):
            t = m.group(0)
            if t.isdigit():
                return self.digits(t) if digits else t
            if not t.isascii():
                return self.word('x' * len(t), pool, salt) if t else t
            return self.word(t, pool, salt)
        return WORD.sub(sub, s)

    def digits(self, d: str) -> str:
        """a made-up digit string of the same length: phone numbers from the reserved 555-01xx range"""
        if d not in self.nums:
            self.n += 1
            core = '202555' + '01' + '%02d' % (self.n % 100)
            n = len(d)
            self.nums[d] = core[-n:] if n <= 10 else '1' + '0' * (n - 11) + core
        return self.nums[d]

    def number(self, s: str) -> str:
        """a phone number: every digit run as one number (formatting kept)"""
        alld = re.sub(r'\D', '', s)
        if not alld:
            return s
        fake = iter(self.digits(alld))
        return re.sub(r'\d', lambda m: next(fake), s)

    def fit(self, s: str, cands, salt: str = '') -> str:
        """a stand-in of exactly len(s) characters from a list of phrases (truncated, or padded with spaces)"""
        n = len(s)
        ok = [c for c in cands if len(c) == n] or [c[:n].rstrip() for c in cands if len(c) > n] or list(cands)
        c = ok[_h(salt + s) % len(ok)]
        return (c + ' ' * n)[:n]

    def bytes_same_len(self, b: bytes, pool: str = 'name') -> bytes:
        """a same-BYTE-length stand-in for a byte string found in a binary (ASCII result)"""
        s = b.decode('latin-1')
        if re.fullmatch(r'[\d\s()+.-]+', s) and sum(c.isdigit() for c in s) >= 4:
            out = self.number(s)
        else:
            out = self.text(s, pool, digits=True)
        out = ''.join(c if c.isascii() else 'x' for c in out)
        return (out.encode('latin-1') + b' ' * len(b))[:len(b)]


# ---------------------------------------------------------------- the MOST startup queue
def _tel(line: str):
    """(header, payload) of a status telegram line of the queue, or None for comments and control lines"""
    if not line.strip() or line.startswith('#'):
        return None
    b = bytes(int(x, 16) for x in line.split())
    if len(b) < 12 or b[2] != 2:
        return None
    return b[:12], b[12:]


def _key(h: bytes) -> tuple:
    return h[6], (h[8] << 8) | h[9]                      # (FBlock, function)


FM_LIST, AM_LIST, CUR_TEXT, CUR_FREQ = (0x40, 0xC02), (0x40, 0xC08), (0x40, 0xC0F), (0x40, 0xC10)
BT_LIST, PHONE_NAME, CONTACTS = (0x54, 0xC10), (0x24, 0x432), (0xED, 0xC33)
FREQ_TEXT = re.compile(r'(?:[AF]M)?\s*\d{2,4}(?:\.\d)?\s*')
QUEUE_ALLOW = {'Incorrect'}                              # fixed status text of the phone FBlock (not personal)


def _stations(pl: bytes):
    """records of a tuner station list: [(text offset, text, freq offset)].  Layout (decoded from the recorded queue): a 3-byte head, then
    per station 01 <text> 00 <flag 1> <freq 4, BE, kHz> <PI 2> <2> <quality 1> <trailer 8; 7 for the last>; raises when it does not fit"""
    out, p = [], 3
    while p < len(pl):
        if pl[p] != 1:
            raise ValueError('station list: record does not start with 01 at %d' % p)
        z = pl.index(b'\0', p + 1)
        out.append((p + 1, pl[p + 1:z], z + 2))
        p = z + 1 + 10 + 8
    if p not in (len(pl), len(pl) + 1):
        raise ValueError('station list: length mismatch')
    return out


def _bt_devices(pl: bytes):
    """paired phones: [(name offset, name, address offset)]; layout 00 00 then per phone <type 1> <name> 00 <BD address 6> <9 bytes>"""
    out, p = [], 2
    while p < len(pl):
        z = pl.index(b'\0', p + 1)
        out.append((p + 1, pl[p + 1:z], z + 1))
        p = z + 1 + 6 + 9
    if p != len(pl):
        raise ValueError('Bluetooth device list: length mismatch')
    return out


def _runs(pl: bytes, n: int = 3):
    """printable runs: [(offset, raw bytes, 'a'|'le'|'be')] (ASCII, UTF-16LE, UTF-16BE)"""
    out = [(m.start(), m.group(0), 'a') for m in re.finditer(rb'[\x20-\x7e]{%d,}' % n, pl)]
    out += [(m.start(), m.group(0), 'be') for m in re.finditer(rb'(?:\x00[\x20-\x7e]){%d,}' % n, pl)]
    out += [(m.start(), m.group(0), 'le') for m in re.finditer(rb'(?:[\x20-\x7e]\x00){%d,}' % n, pl)]
    return out


def _chars(r: bytes, enc: str) -> bytes:
    return r if enc == 'a' else r[0::2] if enc == 'le' else r[1::2]


def _wide(c: bytes, enc: str) -> bytes:
    return c if enc == 'a' else b''.join(bytes([x, 0]) for x in c) if enc == 'le' else b''.join(bytes([0, x]) for x in c)


def queue_personal(text: str) -> tuple[dict, dict]:
    """the owner's values in the queue: ({string: category}, {binary: category})"""
    strs, bins = {}, {}
    for ln in text.splitlines():
        t = _tel(ln)
        if not t:
            continue
        h, pl = t
        k = _key(h)
        if k in (FM_LIST, AM_LIST):
            for _, s, fo in _stations(pl):
                if not FREQ_TEXT.fullmatch(s.decode('latin-1')):
                    strs[s.decode('latin-1').strip()] = 'radio station'
        elif k == BT_LIST:
            for _, s, ao in _bt_devices(pl):
                strs[s.decode('latin-1')] = 'phone name'
                bins[pl[ao:ao + 6]] = 'Bluetooth address'
        else:
            for _, r, enc in _runs(pl, MIN_TEXT):
                s = _chars(r, enc).decode('latin-1')
                if FREQ_TEXT.fullmatch(s) or s in QUEUE_ALLOW:
                    continue
                strs[s] = {CONTACTS: 'contact', PHONE_NAME: 'phone name'}.get(k, 'queue text')
    for s in list(strs):
        for d in re.findall(r'\d{%d,}' % MIN_DIGITS, s):
            strs[d] = 'phone number'
    return strs, bins


def scrub_queue(text: str, fk: Faker) -> tuple[str, dict]:
    """the queue with every personal value replaced; same message lengths (every replacement keeps the byte count)"""
    fm, am = set(), set()
    for ln in text.splitlines():
        t = _tel(ln)
        if t and _key(t[0]) in (FM_LIST, AM_LIST):
            for _, _, fo in _stations(t[1]):
                (fm if _key(t[0]) == FM_LIST else am).add(int.from_bytes(t[1][fo:fo + 4], 'big'))
    for ln in text.splitlines():                          # the current station joins the FM set
        t = _tel(ln)
        if t and _key(t[0]) == CUR_TEXT:
            for f in re.findall(rb'FM\s*(\d{2,3}\.\d)', t[1]):
                fm.add(int(round(float(f) * 1000)))
    fm_ch = [88100 + 200 * i for i in range(100)]          # US FM channels 88.1 .. 107.9
    am_ch = [540 + 10 * i for i in range(117)]             # US AM 540 .. 1700
    def spread(orig, ch):
        o = sorted(orig)
        return {f: ch[round(i * (len(ch) - 1) / max(1, len(o) - 1))] if len(o) > 1 else ch[len(ch) // 2] for i, f in enumerate(o)}
    fmap = {**spread(fm, fm_ch), **spread(am, am_ch)}
    pis, stats = {}, {'radio station names': 0, 'radio frequencies': 0, 'radio PI codes': 0, 'phone names': 0, 'Bluetooth addresses': 0,
                      'contact names': 0, 'phone numbers': 0, 'messages': 0, 'messages changed': 0}
    names = {}                                            # phone names: one stand-in per name, wherever it appears

    def phone(s: bytes) -> bytes:
        k = s.decode('latin-1')
        if k not in names:
            names[k] = fk.fit(k, PHONES, 'phone')
        return names[k].encode('latin-1')

    def ftext(s: bytes, f: int) -> bytes:
        """a frequency text in the original's layout: [FM |AM ]<number right-aligned in the original's width><trailing spaces>"""
        m = re.fullmatch(rb'((?:[AF]M)?)(\s*)([\d.]+)(\s*)', s)
        num = ('%.1f' % (f / 1000) if f > 2000 else '%d' % f).encode()
        core = m.group(1) + num.rjust(len(m.group(2)) + len(m.group(3)))
        return (core + b' ' * len(s))[:len(s)]

    out = []
    for ln in text.splitlines():
        t = _tel(ln)
        if not t:
            out.append(ln)
            continue
        h, pl = t
        k, b = _key(h), bytearray(pl)
        stats['messages'] += 1
        if k in (FM_LIST, AM_LIST):
            for to, s, fo in _stations(pl):
                f = int.from_bytes(pl[fo:fo + 4], 'big')
                nf = fmap[f]
                b[fo:fo + 4] = nf.to_bytes(4, 'big')
                stats['radio frequencies'] += 1
                txt = s.decode('latin-1')
                if FREQ_TEXT.fullmatch(txt):
                    b[to:to + len(s)] = ftext(s, nf)
                else:
                    b[to:to + len(s)] = fk.text(txt, 'station', salt=str(nf)).encode('latin-1')
                    stats['radio station names'] += 1
                pi = int.from_bytes(pl[fo + 4:fo + 6], 'big')
                if pi not in (0, 1, 0xFFFF):
                    pis.setdefault(pi, 0x1A00 + 0x13 * len(pis))
                    b[fo + 4:fo + 6] = pis[pi].to_bytes(2, 'big')
                    stats['radio PI codes'] += 1
        elif k in (CUR_TEXT, CUR_FREQ):
            for m in re.finditer(rb'(FM|AM)\s*\d{2,4}(?:\.\d)?', pl):
                f = round(float(re.search(rb'[\d.]+', m.group(0)).group(0)) * (1000 if m.group(1) == b'FM' else 1))
                if f in fmap:
                    b[m.start():m.end()] = ftext(m.group(0), fmap[f])
            for i in range(len(pl) - 3):
                v = int.from_bytes(pl[i:i + 4], 'big')
                if v in fmap and v > 2000:
                    b[i:i + 4] = fmap[v].to_bytes(4, 'big')
                    stats['radio frequencies'] += 1
        elif k == BT_LIST:
            for no, s, ao in _bt_devices(pl):
                b[no:no + len(s)] = phone(s)
                b[ao:ao + 6] = bytes([0x00, 0x1A, 0x7D, 0xDA, 0x71, 0x10 + len(names)])   # a documentation-style address per phone
                stats['phone names'] += 1
                stats['Bluetooth addresses'] += 1
        elif k == PHONE_NAME:
            for o, r, enc in _runs(pl, 3):
                if enc != 'be':
                    continue
                b[o:o + len(r)] = _wide(phone(_chars(r, 'be')), 'be')
                stats['phone names'] += 1
        elif k == CONTACTS:
            for o, r, enc in _runs(pl, 3):
                if enc != 'a':
                    continue
                s = r.decode('latin-1')
                if re.fullmatch(r'[\d\s()+.-]+', s):
                    b[o:o + len(r)] = fk.number(s).encode()
                    stats['phone numbers'] += 1
                else:
                    b[o:o + len(r)] = fk.text(s, 'name').encode('latin-1')
                    stats['contact names'] += 1
        if bytes(b) != pl:
            stats['messages changed'] += 1
        # every message, changed or not: no text left that is not ours or a known fixed word
        for o, r, enc in _runs(bytes(b), 3):
            s = _chars(r, enc).decode('latin-1')
            if k in (FM_LIST, AM_LIST, CUR_TEXT, CUR_FREQ, BT_LIST, PHONE_NAME, CONTACTS) or s in QUEUE_ALLOW:
                continue
            raise SystemExit('mtp-queue: message %02X:%03X carries text the scrub does not know (%d characters): review it and teach scrub.py' % (k[0], k[1], len(s)))
        out.append(' '.join('%02x' % x for x in h + bytes(b)))
    if len(out) != len(text.splitlines()):
        raise SystemExit('mtp-queue: line count changed')
    return '\n'.join(out) + '\n', stats


# ---------------------------------------------------------------- SQLite files
def _ro(path: str) -> sqlite3.Connection:
    return sqlite3.connect('file:%s?mode=ro&immutable=1' % path, uri=True)


def _text_values(path: str, tables=None, skip_schema: bool = True) -> set[str]:
    c = _ro(path)
    try:
        schema = ' '.join(s or '' for (s,) in c.execute('select sql from sqlite_master'))
        out = set()
        for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
            if tables is not None and t not in tables:
                continue
            for row in c.execute('select * from "%s"' % t):
                for v in row:
                    if isinstance(v, str) and (not skip_schema or v not in schema):
                        out.add(v)
                    elif isinstance(v, int) and v >= 10 ** (MIN_DIGITS - 1):
                        out.add(str(v))
        return out
    finally:
        c.close()


CONTACT_TABLES = None       # every table of the contact book
MEDIA_TABLES = {'mme_library': {'folders', 'library', 'library_genres', 'library_artists', 'library_albums', 'library_composers',
                                'library_conductors', 'library_soloists', 'library_ensembles', 'library_opus', 'library_categories'},
                'mme_custom': {'folders_custom'}, 'mme': {'mediastores', 'trksessions', 'controlcontexts'}}
SPEECH_TABLES_KEEP = {'phonetics_para'}


def _cols(c, t):
    return [r[1] for r in c.execute('pragma table_info("%s")' % t)]


def _vacuum_into(c: sqlite3.Connection, dst: str):
    if os.path.exists(dst):
        os.remove(dst)
    c.execute('VACUUM INTO ?', (dst,))


def scrub_contactbook(src: str, dst: str, fk: Faker) -> dict:
    """every text value replaced word by word (names, organisation), numbers from 555-01xx, e-mail at example.com, addresses made up,
    coordinates 0, the Bluetooth address made up; CrossSum (a 32-bit hash we cannot compute) set to 0 as the address and message tables
    already have it; current_id kept as it was"""
    tmp = dst + '.work'
    shutil.copyfile(src, tmp)
    c = sqlite3.connect(tmp)
    st = {'contacts': 0, 'numbers': 0, 'e-mail addresses': 0, 'addresses': 0}
    try:
        cur_id = c.execute('select * from current_id').fetchall()
        tables = [t for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' and name != 'current_id'")]
        for t in tables:
            cols = _cols(c, t)
            rows = c.execute('select rowid, * from "%s"' % t).fetchall()
            for row in rows:
                rid, vals = row[0], dict(zip(cols, row[1:]))
                new = {}
                for col, v in vals.items():
                    lc = col.lower()
                    if lc in ('crosssum', 'crosssumall') and v:
                        new[col] = 0
                    elif lc in ('navlatitude', 'navlongitute') and v:
                        new[col] = 0
                    elif lc == 'normalizednumber' and v:
                        new[col] = int(re.sub(r'\D', '', fk.digits(str(v)))[-9:])
                    elif isinstance(v, bytes) and v and t == 'bluetooth':
                        new[col] = bytes((0x00, 0x1A, 0x7D, 0xDA, 0x71, 0x20) + tuple(0 for _ in range(len(v) - 6)))[:len(v)] if len(v) >= 6 else bytes(len(v))
                    elif isinstance(v, bytes) and v:
                        new[col] = bytes(len(v))
                    elif not isinstance(v, str) or not v:
                        continue
                    elif 'phonenumber' in lc:
                        new[col] = fk.number(v)
                        st['numbers'] += 1
                    elif 'email' in lc or '@' in v:
                        local = v.split('@')[0]
                        new[col] = fk.text(local, 'name', digits=True).lower() + '@example.com'
                        st['e-mail addresses'] += 1
                    elif lc in ('state', 'navistate'):
                        new[col] = fk.text(v, 'state')
                    elif lc in ('postalcode',) or lc.endswith('housenumber') or lc in ('navcityzip', 'streethousenumber', 'navistreet', 'city', 'navicrossing'):
                        new[col] = fk.text(v, 'name', digits=True)
                        if lc == 'streethousenumber':
                            st['addresses'] += 1
                    elif lc in ('country', 'navicountry'):
                        new[col] = v if v.lower() in ('usa', 'us', 'united states', 'united states of america') else fk.text(v, 'name')
                    elif lc in ('note', 'url'):
                        new[col] = ''
                    elif lc.endswith('firstchar') or lc.endswith('firstchar2'):
                        continue                                       # set below from the name it abbreviates
                    else:
                        new[col] = fk.text(v, 'name', digits=True)
                for col in cols:                                       # NameCentralViewFirstChar <- NameCentralView, ...
                    m = re.fullmatch(r'(.*)FirstChar(2?)', col)
                    if m and vals.get(col):
                        base = m.group(1) + m.group(2)
                        src_v = new.get(base, vals.get(base)) or ''
                        ch = src_v[:1] or vals[col]
                        new[col] = ch.upper() if vals[col].isupper() else ch
                if t.startswith('contact_card') and any(isinstance(vals.get(k), str) and vals.get(k) for k in ('NameCentralView', 'GivenName', 'FamilyName')):
                    st['contacts'] += 1
                if new:
                    c.execute('update "%s" set %s where rowid=?' % (t, ', '.join('"%s"=?' % k for k in new)), (*new.values(), rid))
        c.execute('delete from current_id')
        c.executemany('insert into current_id values (%s)' % ','.join('?' * len(cur_id[0])), cur_id)
        c.commit()
        _vacuum_into(c, dst)
    finally:
        c.close()
        os.remove(tmp)
    return st


def scrub_media(src: str, dst: str, tables: set, fk: Faker) -> dict:
    """media library DBs: text values of the owner's media replaced (artists from public-domain composers, titles and albums from musical
    forms); digits kept (track numbers, years); paths keep their skeleton (/fs/usb0/..., extensions)"""
    tmp = dst + '.work'
    shutil.copyfile(src, tmp)
    c = sqlite3.connect(tmp)
    n = 0
    try:
        for t in tables:
            if not c.execute("select 1 from sqlite_master where type='table' and name=?", (t,)).fetchone():
                continue
            cols = _cols(c, t)
            for row in c.execute('select rowid, * from "%s"' % t).fetchall():
                new = {}
                for col, v in zip(cols, row[1:]):
                    if isinstance(v, str) and v:
                        lc = col.lower()
                        pool = 'artist' if any(x in lc for x in ('artist', 'composer', 'conductor', 'soloist', 'ensemble')) else 'music'
                        if lc in ('identifier', 'driver_identifier'):
                            new[col] = re.sub(r'[0-9A-Fa-f]', lambda m: '%x' % (_h(v + str(m.start())) % 16), v)
                        elif lc == 'statement':
                            new[col] = re.sub(r"'([^']*)'", lambda m: "'" + fk.text(m.group(1), 'music') + "'", v)
                        else:
                            new[col] = fk.text(v, pool)
                        n += new[col] != v
                    elif isinstance(v, bytes) and v and t == 'trksessions':
                        pass                                           # saved play position (ids and offsets)
                if new:
                    c.execute('update "%s" set %s where rowid=?' % (t, ', '.join('"%s"=?' % k for k in new)), (*new.values(), row[0]))
        c.commit()
        _vacuum_into(c, dst)
    finally:
        c.close()
        os.remove(tmp)
    return {'values': n}


def reset_speech(src: str, dst: str) -> dict:
    """the speech enrolment of the owner's media: rows deleted (the phonetic transcriptions are made by the recognizer; none can be made
    here for invented titles); schema and phonetics_para kept"""
    tmp = dst + '.work'
    shutil.copyfile(src, tmp)
    c = sqlite3.connect(tmp)
    n = 0
    try:
        for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
            if t not in SPEECH_TABLES_KEEP:
                n += c.execute('delete from "%s"' % t).rowcount
        c.commit()
        _vacuum_into(c, dst)
    finally:
        c.close()
        os.remove(tmp)
    return {'rows deleted': n}


def vacuum_copy(src: str, dst: str):
    c = _ro(src)
    try:
        _vacuum_into(c, dst)
    finally:
        c.close()


# ---------------------------------------------------------------- the denylist and the scan
class Deny:
    """the owner's values: text (matched case-insensitively, as ASCII/UTF-8 and UTF-16) and binary strings.  Never printed."""
    def __init__(self):
        self.text: dict[str, str] = {}
        self.bins: dict[bytes, str] = {}
        self.dropped_stock = 0

    def add(self, s: str, cat: str):
        s = s.strip()
        if not s or '\n' in s or '\r' in s:
            return
        if s.isdigit() and len(s) < MIN_DIGITS:
            return
        if len(s) < MIN_TEXT or not re.search(r'[A-Za-z0-9]', s):
            return
        if re.fullmatch(r'[\d\s.:/-]+', s) and not (sum(c.isdigit() for c in s) >= MIN_DIGITS):
            return                                                  # dates, times, short numbers
        words = re.findall(r'[A-Za-z]+', s)
        if words and all(w.lower() in KEEP for w in words) and not re.search(r'\d{%d,}' % MIN_DIGITS, s):
            return                                                  # only generic words ('No CD', 'USB Music')
        self.text.setdefault(s, cat)

    def categories(self) -> dict:
        out = {}
        for c in list(self.text.values()) + list(self.bins.values()):
            out[c] = out.get(c, 0) + 1
        return out


def build_denylist(inp: Inputs) -> Deny:
    """every personal value of the original inputs, minus values that also occur in the stock firmware (they identify no one)"""
    d = Deny()
    strs, bins = queue_personal(open(inp.queue).read())
    for s, c in strs.items():
        d.add(s, c)
    d.bins.update(bins)
    sql = os.path.join(inp.seed, 'hbuser', 'SQL')
    for f in ('contactbook_20101214.db', 'contactbook_20101214.db.backup'):
        p = os.path.join(sql, f)
        if os.path.isfile(p):
            for v in _text_values(p):
                d.add(v, 'contact book')
                for w in re.findall(r'[^\s,;&()]{%d,}' % MIN_TEXT, v):
                    d.add(w, 'contact book')
                for n in re.findall(r'\d{%d,}' % MIN_DIGITS, re.sub(r'[\s().+-]', '', v)):
                    d.add(n, 'phone number')
            c = _ro(p)
            for (b,) in c.execute('select Bt_address from bluetooth'):
                if isinstance(b, bytes) and len(b.strip(b'\0')) >= 4:
                    d.bins[b.rstrip(b'\0')[:6]] = 'Bluetooth address'
            c.close()
    for sub in ('qdb-backup1', 'qdb-backup2'):
        for db, tables in MEDIA_TABLES.items():
            p = os.path.join(sql, 'qdbH', sub, db)
            if os.path.isfile(p):
                for v in _text_values(p, tables - {'trksessions', 'controlcontexts'}):     # those two: play-queue SQL and zone names
                    if not v.startswith('/') or len(v) > 12:
                        d.add(v, 'media')
                    for w in re.split(r'[/\\]', v):
                        d.add(w, 'media')
        p = os.path.join(sql, 'qdbH', sub, 'mme_mp3_speech')
        if os.path.isfile(p):
            c = _ro(p)
            tabs = {t for (t,) in c.execute("select name from sqlite_master where type='table'")} - SPEECH_TABLES_KEEP
            c.close()
            for v in _text_values(p, tabs):
                d.add(v, 'media')
    te = os.path.join(inp.seed, 'hbuser', 'textenrolements')
    for f in sorted(os.listdir(te)) if os.path.isdir(te) else []:
        for r in re.findall(rb'[\x20-\x7e]{6,}', open(os.path.join(te, f), 'rb').read()):
            d.add(r.decode('latin-1'), 'media')
    # HBpersistence as plain files (the 2026-12-15 copy of the same flash file system fs0p5 holds): the owner's files only
    if os.path.isdir(inp.hbpers):
        pers = re.compile(r'(general|profile)PersistencyData_(NaviWrapper|ProvisioningManagerImpl|PlatformTunerPersistency|AmFmTunerDevImpl|'
                          r'MapControlDevImpl\w*|ContactBookDevImpl|FollowingWrapper|DataComIP|CookieMgrImpl|TripMemory)(_\d)?$')
        for dp, _, fs in os.walk(inp.hbpers):
            for f in fs:
                if pers.match(f) or os.path.basename(dp) == 'phonebooks':
                    b = open(os.path.join(dp, f), 'rb').read()
                    for r in re.findall(rb'[\x20-\x7e]{5,}', b):
                        s = r.decode('latin-1')
                        if ';' in s:
                            continue          # 'NA;NAV ...;<version>;<map name>' records: the map database's version, also in the HMI registry
                        if not FREQ_TEXT.fullmatch(s.strip()) and (' ' in s.strip() or not re.fullmatch(r'[A-Za-z]+(_[A-Za-z]+)?', s.strip())):
                            d.add(s, 'persistence')
                        for part in re.split(r'[;\\]', s):
                            if ' ' in part.strip() or re.search(r'\d{%d,}' % MIN_DIGITS, part):
                                d.add(part, 'persistence')
                    for r in re.findall(rb'(?:[\x20-\x7e]\x00){4,}', b):
                        d.add(r[::2].decode('latin-1'), 'persistence')
    # values that are also in the stock firmware are not the owner's (station-list words, UI text, map version strings)
    # (to a fixed point: a value hidden under a longer one at the same place shows once the longer one is gone)
    while True:
        stock = {m.lower() for m in grep_hits(list(d.text), inp.stock())}
        drop = [s for s in d.text if s.lower() in stock]
        if not drop:
            return d
        for s in drop:
            del d.text[s]
        d.dropped_stock += len(drop)


def _trie_regex(words: list[bytes]) -> re.Pattern:
    """one regex for many fixed strings (a trie of alternatives: the engine follows one branch per input byte)"""
    trie = {}
    for w in words:
        t = trie
        for c in w:
            t = t.setdefault(c, {})
        t[None] = True

    def emit(t) -> bytes:
        alts = [re.escape(bytes([c])) + emit(sub) for c, sub in sorted((k, v) for k, v in t.items() if k is not None)]
        end = None in t
        if not alts:
            return b''
        body = alts[0] if len(alts) == 1 else b'(?:' + b'|'.join(alts) + b')'
        return b'(?:' + body + b')?' if end else body
    return re.compile(emit(trie))


class Matcher:
    """case-insensitive search for the denylist strings in bytes: as ASCII/UTF-8, UTF-16LE and UTF-16BE (the data is lowered; the
    UTF-16 forms are their own patterns, so only real UTF-16 text matches)"""
    def __init__(self, patterns: list[str]):
        self.by = {}
        for p in patterns:
            k = p.lower().encode('utf-8')
            self.by.setdefault(k, p)
            if k.isascii():
                self.by.setdefault(b''.join(bytes([c, 0]) for c in k), p)
                self.by.setdefault(b''.join(bytes([0, c]) for c in k), p)
        self.rx = re.compile(b'(?=(' + _trie_regex(sorted(self.by, key=len, reverse=True)).pattern + b'))') if self.by else None   # overlapping

    def found(self, data: bytes) -> set[str]:
        if not self.rx:
            return set()
        return {self.by[m.group(1)] for m in self.rx.finditer(data.lower()) if m.group(1) in self.by}


def grep_hits(patterns: list[str], files: list[str]) -> list[str]:
    """the patterns (fixed strings, case-insensitive; ASCII/UTF-8 or UTF-16) found in any of the files"""
    m = Matcher(patterns)
    out = set()
    for f in files:
        with open(f, 'rb') as fh:
            out |= m.found(fh.read())
    return sorted(out)


def scan(root: str, deny: Deny, skip_sha: set[str] = frozenset()) -> dict:
    """every file under root checked for the denylist: {'files': n, 'skipped_stock': n, 'hits': {relpath: {category: count}}}.
    Files byte-identical to a stock firmware file (skip_sha) cannot hold a denylist value (the denylist leaves out everything found in
    the stock firmware) and are not read."""
    files, skipped = [], 0
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(dp, f)
            if os.path.islink(p):
                continue
            if skip_sha and _sha(p) in skip_sha:
                skipped += 1
                continue
            files.append(p)
    hits = {}
    m = Matcher(list(deny.text))
    for p in files:
        rel = os.path.relpath(p, root)
        for s in sorted(m.found(open(p, 'rb').read())):
            hits.setdefault(rel, {}).setdefault(deny.text[s], 0)
            hits[rel][deny.text[s]] += 1
        if deny.bins:
            b = open(p, 'rb').read()
            for x, c in deny.bins.items():
                if x in b:
                    hits.setdefault(rel, {}).setdefault(c, 0)
                    hits[rel][c] += 1
    return {'files': len(files), 'skipped_stock': skipped, 'hits': hits}


def _sha(p: str) -> str:
    return firmware._sha(p)


def replace_in_place(data: bytes, deny: Deny, fk: Faker, found: list[str] | None = None) -> tuple[bytes, int]:
    """every denylist value in a binary (ASCII/UTF-8, UTF-16LE, UTF-16BE; any case) replaced by a stand-in of the same byte length"""
    b = bytearray(data)
    n = 0
    cands = found if found is not None else list(deny.text)
    for s in sorted(cands, key=len, reverse=True):
        raw = s.encode('utf-8')
        cat = deny.text.get(s, '')
        pool = 'station' if cat == 'radio station' else 'music' if cat == 'media' else 'name'
        for enc in ('a', 'le', 'be'):
            pat = raw if enc == 'a' else (b''.join(bytes([c, 0]) for c in raw) if enc == 'le' else b''.join(bytes([0, c]) for c in raw))
            if enc != 'a' and not raw.isascii():
                continue
            for m in list(re.finditer(re.escape(pat), bytes(b), re.I)):
                seg = bytes(b[m.start():m.end()])
                if enc == 'a':
                    rep = fk.bytes_same_len(seg, pool)
                else:
                    inner = seg[0::2] if enc == 'le' else seg[1::2]
                    r = fk.bytes_same_len(inner, pool)
                    rep = b''.join(bytes([c, 0]) for c in r) if enc == 'le' else b''.join(bytes([0, c]) for c in r)
                b[m.start():m.end()] = rep
                n += 1
    for x in deny.bins:
        while (i := b.find(x)) >= 0:
            b[i:i + len(x)] = bytes([0x00, 0x1A, 0x7D, 0xDA, 0x71, 0x30])[:len(x)] + bytes(max(0, len(x) - 6))
            n += 1
    return bytes(b), n


# ---------------------------------------------------------------- the example set
SEED_OUT = {   # seed paths of the owner's data and what the example holds instead (the importer keeps these from a scrubbed dump)
    'hbuser/SQL': 'replaced',
    'hbuser/textenrolements': 'reset (empty directory)',
    'hbuser/navigation': 'BMW_L6.swap reset (left out); NavSQLDB.dat copied through VACUUM (no personal rows)',
    'hbuser/Gracenote': 'reset (empty directory)',
    'hbuser/online/SGBrowser': 'reset (empty directory)',
}
SEED_DROP = ('hbdebug/data03',)       # serial-number shaped values of the unit: not needed, left out (owner decision)


def build(out: str, template: str = firmware.TEMPLATE, log=print) -> dict:
    """write the example set to OUT (dump layout + scrub.json); returns the record"""
    inp = Inputs(template)
    out = os.path.abspath(out)
    for p in (paths.DUMPS, os.path.join(paths.LOCAL, template)):
        if out == p or out.startswith(p + os.sep) or p.startswith(out + os.sep):
            raise SystemExit('the output may not be inside (or contain) %s' % os.path.relpath(p, paths.ROOT))
    if os.path.exists(out):
        if not os.path.isfile(os.path.join(out, SCRUB_FILE)):
            raise SystemExit('%s exists and is not a scrub output: pick another --out' % out)
        shutil.rmtree(out)
    tmp = out + '.building'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    rec = {'template': template, 'items': {}}
    try:
        log('denylist: the owner\'s values from the original inputs (kept in memory only)')
        deny = build_denylist(inp)
        rec['denylist'] = {'values': len(deny.text) + len(deny.bins), 'categories': deny.categories(), 'dropped_as_stock': deny.dropped_stock}
        fk = Faker(avoid={w for s in deny.text for w in re.findall(r'[A-Za-z]+', s)})
        # flash
        os.makedirs(os.path.join(tmp, 'flash'))
        for n in inp.needs.flash:
            src, dst = os.path.join(inp.flash, n), os.path.join(tmp, 'flash', n)
            if n == 'fs0p5.img':
                data = open(src, 'rb').read()
                found = grep_hits(list(deny.text), [src])
                new, k = replace_in_place(data, deny, fk, found)
                open(dst, 'wb').write(new)
                rec['items']['flash/fs0p5.img'] = {'action': 'strings replaced in place (same length); FSC certificates, coding and binary values untouched',
                                                   'replacements': k, 'distinct values': len(found), 'bytes changed': sum(a != b for a, b in zip(data, new))}
            else:
                firmware._clone(src, dst)
                rec['items']['flash/' + n] = {'action': 'copied (stock firmware)' if n in ('fs0p2.img', 'fs0p3.img') else
                                              'copied (owner decision: the car\'s SVK)' if n == 'fs0p6.img' else 'copied'}
        log('flash: fs0p5 %d replacements' % rec['items']['flash/fs0p5.img']['replacements'])
        # EFS_RO: the needed files
        for p in inp.needs.efs:
            d = os.path.join(tmp, 'EFS_RO', p)
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copyfile(os.path.join(inp.efs, p), d)
        rec['items']['EFS_RO'] = {'action': 'copied (stock firmware)', 'files': len(inp.needs.efs)}
        # HDD seed
        skip = [s for s in inp.needs.skip if s not in SEED_OUT] + list(SEED_DROP)
        for d in inp.needs.seed:
            shutil.copytree(os.path.join(inp.seed, d), os.path.join(tmp, d), symlinks=True, ignore=firmware._seed_ignore(inp.seed, skip + list(SEED_OUT)))
        rec['items']['hbdebug/data03'] = {'action': 'left out (serial-number shaped values of the unit; not needed)'}
        rec['items']['hbdebug/core'] = {'action': 'left out (crash dumps)'}
        S, O = os.path.join(inp.seed, 'hbuser'), os.path.join(tmp, 'hbuser')
        for d in ('SQL/qdbH/qdb-backup1', 'SQL/qdbH/qdb-backup2', 'textenrolements', 'navigation/persistence', 'navigation/trace/imported',
                  'Gracenote', 'online/SGBrowser'):
            os.makedirs(os.path.join(O, d), exist_ok=True)
        st = scrub_contactbook(os.path.join(S, 'SQL/contactbook_20101214.db'), os.path.join(O, 'SQL/contactbook_20101214.db'), fk)
        st2 = scrub_contactbook(os.path.join(S, 'SQL/contactbook_20101214.db.backup'), os.path.join(O, 'SQL/contactbook_20101214.db.backup'), fk)
        shutil.copyfile(os.path.join(S, 'SQL/contactbook_20101214.db.check'), os.path.join(O, 'SQL/contactbook_20101214.db.check'))
        rec['items']['hbuser/SQL/contactbook'] = {'action': 'every text value replaced; CrossSum 0; coordinates 0', 'db': st, 'backup': st2}
        med = {}
        for sub in ('qdb-backup1', 'qdb-backup2'):
            sd, od = os.path.join(S, 'SQL/qdbH', sub), os.path.join(O, 'SQL/qdbH', sub)
            for f in sorted(os.listdir(sd)):
                if f in MEDIA_TABLES:
                    med['%s/%s' % (sub, f)] = scrub_media(os.path.join(sd, f), os.path.join(od, f), MEDIA_TABLES[f], fk)
                elif f == 'mme_mp3_speech':
                    med['%s/%s' % (sub, f)] = reset_speech(os.path.join(sd, f), os.path.join(od, f))
                else:
                    shutil.copyfile(os.path.join(sd, f), os.path.join(od, f))      # qdb bookkeeping (sizes, flags): no personal data
        rec['items']['hbuser/SQL/qdbH'] = {'action': 'media library values replaced; speech enrolment emptied; the qdb backup headers (.mme., '
                                                     '.mme_mp3_speech.) are kept and no longer match the files (their checksum is not known)', 'files': med}
        vacuum_copy(os.path.join(S, 'navigation/trace/imported/NavSQLDB.dat'), os.path.join(O, 'navigation/trace/imported/NavSQLDB.dat'))
        rec['items']['hbuser/navigation'] = {'action': SEED_OUT['hbuser/navigation']}
        for k in ('hbuser/textenrolements', 'hbuser/Gracenote', 'hbuser/online/SGBrowser'):
            rec['items'][k] = {'action': SEED_OUT[k]}
        # HMI rw store
        if inp.hmi_rw:
            n = 0
            for dp, _, fs in os.walk(inp.hmi_rw):
                for f in fs:
                    s = os.path.join(dp, f)
                    d = os.path.join(tmp, firmware.HMI_RW, os.path.relpath(s, inp.hmi_rw))
                    os.makedirs(os.path.dirname(d), exist_ok=True)
                    data = open(s, 'rb').read()
                    found = grep_hits(list(deny.text), [s])
                    new, k = replace_in_place(data, deny, fk, found) if (found or deny.bins) else (data, 0)
                    open(d, 'wb').write(new)
                    n += k
            rec['items'][firmware.HMI_RW] = {'action': 'strings replaced in place', 'replacements': n}
        # the MOST startup queue
        q, qst = scrub_queue(open(inp.queue).read(), fk)
        with open(os.path.join(tmp, QUEUE_FILE), 'w') as f:
            f.write('# example car: firmware/tools/mkmtpqueue.py output with the owner\'s values replaced by `cic firmware scrub` (emulator/cic/scrub.py)\n')
            f.write(q.split('\n', 1)[1] if q.startswith('#') else q)
        rec['items'][QUEUE_FILE] = {'action': 'personal values replaced', **qst}
        log('queue: %d messages, %d changed' % (qst['messages'], qst['messages changed']))
        # the check: nothing of the denylist is left
        stock_sha = {_sha(p) for p in inp.stock()}
        res = scan(tmp, deny, stock_sha)
        rec['scan'] = {'files read': res['files'], 'files identical to stock firmware (not read)': res['skipped_stock'],
                       'hits': res['hits']}
        rec['keep'] = sorted(SEED_OUT)
        rec['size_bytes'] = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(tmp) for f in fs)
        with open(os.path.join(tmp, SCRUB_FILE), 'w') as f:
            json.dump(rec, f, indent=1)
        if res['hits']:
            raise SystemExit('the scrub left owner values in %d file(s): %s (categories and counts only); nothing written to %s' % (
                len(res['hits']), json.dumps(res['hits']), out))
        os.replace(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    log('example set written: %s (%.0f MB); scan: %d files read, %d identical to stock, 0 owner values' % (
        os.path.relpath(out, paths.ROOT), rec['size_bytes'] / 1e6, res['files'], res['skipped_stock']))
    return rec
