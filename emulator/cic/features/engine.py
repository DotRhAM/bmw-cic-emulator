"""The engine in shadow mode (`cic run --shadow car|SRC --enable-apps`): the emulated CIC's diagnosis service (127.0.0.1:10200), answered on
the Mac.  The app in the emulator is the car's own, unchanged; emulator/guest/fakes/moip/moip-relay carries its connection here.

  car      the real car over the OBD cable (the service listens on the unit's network address too: docs/research/CIC-VEHICLE-NETWORK-REVIEW.md;
           that it answers the Mac is UNTESTED), at the car's own pace.  READ-ONLY twice: the app refuses everything but reads, and so does
           allowed() here, whatever the app does.  The answers are recorded beside the session (NAME.mirror -> NAME.engine.jsonl), without
           the car's number (VIN).
  session  a recorded session: its NAME.engine.jsonl, played at the speed it was made, over and over"""
import bisect
import errno
import json
import os
import socket
import subprocess
import sys
import threading
import time

from .. import console

CAR = ('169.254.199.99', 10200)
HELLO, READY = bytes.fromhex('000806db00010002'), bytes.fromhex('00040109')
LISTS = (0xF302, 0xF303)
EXT = '.engine.jsonl'


def allowed(m: bytes) -> bool:
    """one message of the app: the handshake, or a request that only reads (car/apps/car/prepare.sh, the same rules)"""
    if m in (HELLO, READY) or (len(m) == 8 and m[:6] == bytes.fromhex('000801000506')):
        return True
    if len(m) < 15 or m[2] != 2 or m[6] != 6 or m[9] != 0x50:
        return False
    unit, q = m[13], m[14:]
    if q[0] == 0x2C:                                    # the engine's temporary list, allowed by the owner on 2026-12-23
        if unit != 0x12 or len(q) < 4 or (q[2] << 8 | q[3]) not in LISTS:
            return False
        if q[1] == 3:
            return len(q) == 4
        return q[1] == 1 and 8 <= len(q) <= 36 and len(q) % 4 == 0 and all(0x40 <= q[i] <= 0x5F and q[i + 2] == 1 and 1 <= q[i + 3] <= 4 for i in range(4, len(q), 4))
    return q[0] in (0x1A, 0x22, 0x17, 0x18, 0x19)


def frames(s: socket.socket):
    """messages of a connection, each with its length in front; ends when the connection does"""
    b = b''
    while True:
        while len(b) >= 2 and len(b) >= max(n := b[0] << 8 | b[1], 2):
            if n < 4:
                return
            yield b[:n]
            b = b[n:]
        try:
            d = s.recv(4096)
        except OSError:
            return
        if not d:
            return
        b += d


def connect(addr) -> socket.socket:
    """a connection to the car.  macOS keeps programs without the "Local Network" permission (System Settings, Privacy & Security) off the
    cable: "No route to host", for Homebrew's Python but not for Apple's own programs.  Then through /usr/bin/nc, as the tap goes through
    /usr/bin/ssh"""
    try:
        s = socket.create_connection(addr, 5)
        s.settimeout(None)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return s
    except OSError as e:
        if sys.platform != 'darwin' or e.errno != errno.EHOSTUNREACH or not os.path.exists('/usr/bin/nc'):
            raise
    ours, theirs = socket.socketpair()
    with theirs:
        p = subprocess.Popen(['/usr/bin/nc', '-G', '5', str(addr[0]), str(addr[1])], stdin=theirs, stdout=theirs, stderr=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=p.wait, daemon=True).start()
    return ours


class Recorder:
    """what the units answered, value by value: {t, unit, req, ans, ms}.  A list's answer is taken apart into its values"""
    def __init__(self, path: str):
        self.f, self.t0, self.asked, self.lists, self.n = open(path, 'w'), time.time(), {}, {}, 0
        self.lock = threading.Lock()

    def request(self, m: bytes):
        if m[2] != 2:
            return
        unit, q = m[13], m[14:]
        self.asked[unit, q[0]] = (q, time.time())
        if q[0] == 0x2C:
            did = q[2] << 8 | q[3]
            self.lists[did] = [] if q[1] == 3 else self.lists.get(did, []) + [(q[i] << 8 | q[i + 1], q[i + 3]) for i in range(4, len(q), 4)]

    def answer(self, m: bytes):
        if len(m) < 15 or m[2] != 2 or m[6] != 6 or m[9] != 0x50:
            return
        unit, a = m[12], m[14:]
        sid = a[1] if a[0] == 0x7F and len(a) > 1 else a[0] - 0x40
        q, t = self.asked.get((unit, sid)) or self.asked.get((0xDF, sid)) or self.asked.get((0xEF, sid)) or (None, 0)
        if q is None or sid == 0x2C or (a[0] == 0x7F and a[2:3] == b'\x78'):
            return
        ms = round((time.time() - t) * 1000)
        did = q[1] << 8 | q[2] if sid == 0x22 and len(q) == 3 else 0
        if did in LISTS and a[0] != 0x7F:
            at = 3
            for d, n in self.lists.get(did, []):
                self._write(unit, bytes([0x22, d >> 8, d & 255]), bytes([0x62, d >> 8, d & 255]) + a[at:at + n], ms)
                at += n
        elif did not in LISTS and (did == 0xF150 or 0x4000 <= did <= 0x5FFF or 0xD000 <= did <= 0xDFFF or q[0] == 0x19):       # never F190 (the VIN) or the like
            self._write(unit, q, a, ms)

    def _write(self, unit, q, a, ms):
        with self.lock:
            self.f.write(json.dumps({'t': round(time.time() - self.t0, 3), 'unit': unit, 'req': q.hex(), 'ans': a.hex(), 'ms': ms}) + '\n')
            self.n += 1
            if self.n % 50 == 0:
                self.f.flush()

    def close(self):
        with self.lock:
            self.f.close()


class Recording:
    """answers of a recording at the time they were given"""
    def __init__(self, path: str):
        self.series: dict = {}
        with open(path) as f:
            for l in f:
                if l.endswith('}\n'):                    # a last line cut short by a sudden end
                    r = json.loads(l)
                    self.series.setdefault((r['unit'], r['req']), []).append((r['t'], bytes.fromhex(r['ans']), r['ms']))
        if not self.series:
            raise SystemExit('%s: nothing recorded in it' % path)
        self.units = sorted({u for u, _ in self.series})
        self.first = min(s[0][0] for s in self.series.values())
        self.length = max(s[-1][0] for s in self.series.values()) - self.first + 0.05
        self.t0 = time.time()

    def answer(self, unit: int, q: bytes):
        """(answer, ms it took), None: never asked in the recording"""
        s = self.series.get((unit, q.hex()))
        if not s:
            return None
        t = self.first + (time.time() - self.t0) % self.length
        return s[max(0, bisect.bisect_right(s, t, key=lambda x: x[0]) - 1)][1:]


class Engine:
    """the Mac's end of the relay"""
    def __init__(self, source: str, out: str, car=CAR):
        self.source, self.car, self.refused, self.rec, self.said = source, car, 0, None, set()
        self.model = None if source == 'car' else Recording(source)
        if self.model is None:
            self.rec = Recorder(out)
        self.s = socket.create_server(('127.0.0.1', 0))
        self.port = self.s.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _say(self, text: str):
        if text not in self.said:
            self.said.add(text)
            console.say('[engine] ' + text)

    def _accept(self):
        try:
            while True:
                c = self.s.accept()[0]
                c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                threading.Thread(target=self._client, args=(c,), daemon=True).start()
        except OSError:
            pass

    def _ok(self, m: bytes) -> bool:
        if allowed(m):
            return True
        self.refused += 1
        console.warn('[engine] REFUSED, not a read request: %s' % m[:24].hex())
        return False

    def _client(self, c):
        try:
            self._to_car(c) if self.model is None else self._model(c)
        except OSError as e:
            self._say('connection: %s' % e)
        finally:
            c.close()

    def _to_car(self, c):
        try:
            car = connect(self.car)
        except OSError as e:
            self._say('the car does not answer at %s:%d (%s): OBD cable, ignition?' % (*self.car, e))
            return
        self._say('connected to the car, read only; recording to %s' % self.rec.f.name)

        def back():
            for m in frames(car):
                self.rec.answer(m)
                try:
                    c.sendall(m)
                except OSError:
                    break
            for s in (c, car):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        t = threading.Thread(target=back, daemon=True)
        t.start()
        try:
            for m in frames(c):
                if not self._ok(m):
                    break                               # and the connection is closed
                self.rec.request(m)
                car.sendall(m)
        finally:
            try:
                car.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            t.join(3)
            car.close()

    def _model(self, c):
        lists: dict = {}
        for m in frames(c):
            if not self._ok(m):
                return
            if m == HELLO:
                body = b''.join(bytes([0, 0, 6, x]) for x in (0xF4, 0xF7, 0xFA))
                c.sendall(HELLO + bytes([0, 4, 3, 4, 0, 12 + len(body), 2, 0xDB, 0, 0, 2, 0, 10, 1, 12, 0]) + body)
            if m[2] != 2:
                continue
            tester, unit, q = m[12], m[13], m[14:]
            group = unit in (0xDF, 0xEF)
            for u in self.model.units if group else [unit]:
                got = self._list(lists, u, q) if (q[0] == 0x2C or (q[0] == 0x22 and len(q) == 3 and (q[1] << 8 | q[2]) in LISTS)) else self.model.answer(u, q)
                if got is None and (group or u not in self.model.units):
                    continue
                a, ms = got or (bytes([0x7F, q[0], 0x31]), 30)
                time.sleep(min(ms, 2000) / 1000)
                c.sendall(bytes([0, 14 + len(a), 2, 0xDB, 0, 0, 6, tester, 0, 0x50, 0x0C, 0, u, tester]) + a)

    def _list(self, lists: dict, unit: int, q: bytes):
        did = (q[2] << 8 | q[3]) if q[0] == 0x2C else (q[1] << 8 | q[2])
        if q[0] == 0x2C:
            new = [] if q[1] == 3 else [bytes([0x22, q[i], q[i + 1]]) for i in range(4, len(q), 4)]
            if any(not (g := self.model.answer(unit, d)) or g[0][0] == 0x7F for d in new):
                return None
            lists[did] = [] if q[1] == 3 else lists.get(did, []) + new
            return b'\x6c' + q[1:4], 30
        got = [self.model.answer(unit, d) for d in lists.get(did, [])]
        return (b'\x62' + q[1:3] + b''.join(a[3:] for a, _ in got), max(ms for _, ms in got)) if got else None

    def stop(self):
        self.s.close()
        if self.rec:
            self.rec.close()
            if self.rec.n:
                console.say('[engine] %d values recorded: %s   (played with its session: --shadow %s)' % (self.rec.n, self.rec.f.name, self.rec.f.name.replace(EXT, '.mirror')))


def for_session(source: str, out: str, addr: str) -> Engine | None:
    """the engine of --shadow SOURCE, recorded beside OUT (*.mirror); None: a replay without a recorded engine"""
    if 'car' in source.split(','):
        host, port = addr.rsplit(':', 1)
        return Engine('car', out.removesuffix('.mirror') + EXT, (host, int(port)))
    for it in source.split(','):
        p = it.split(':', 1)[-1].split('@', 1)[0]
        if p.endswith('.mirror') and not it.startswith('prime:') and os.path.isfile(p.removesuffix('.mirror') + EXT):
            return Engine(p.removesuffix('.mirror') + EXT, '')
    return None
