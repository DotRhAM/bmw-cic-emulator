"""The interactive session `cic car coding`: its keys without a terminal, then the command itself in a terminal
(a pty) against an emulated unit: search, choose a value, save, and the unit holds it."""
import fcntl
import os
import pty

import select
import struct
import subprocess
import sys
import termios
import time

from .. import car, coding, coding_ui, console
from .harness import Test


def _keys(s: coding_ui.Session, *keys) -> str:
    for k in keys:
        s.key(k)
    return s.view().plain


def _offline(t: Test, files: dict, model: list):
    s = coding_ui.Session(files, model)
    n = len(s.rows)
    t.C('opens on the whole list', '1 of %d' % n in s.view().plain, str(n))
    v = _keys(s, *'coun')
    t.C('typing filters by name', 0 < len(s.shown()) < n and all('coun' in r['name'].lower() for r in s.shown()) and '> coun' in v, str(len(s.shown())))
    t.C('the exact name comes first', _keys(s, *'try') and s.shown()[0]['name'] == 'COUNTRY')
    t.C('esc clears the filter first', 'type to search' in _keys(s, 'esc') and s.done is None)
    _keys(s, 'tab')
    t.C('tab shows one block', {r['block'] for r in s.shown()} == {'HMI'})
    v = _keys(s, 'backtab', *'country', 'enter')
    t.C('enter shows the values, the one on the unit marked', 'us (11)  ● on the unit' in v and 'ece (10)' in v)
    v = _keys(s, 'up', 'enter')
    t.C('another value is a change, not saved yet', s.changes == {'COUNTRY': 10} and 'us (11) → ece (10)' in v and 'save 1 change' in v)
    t.C('esc with changes asks first', 'Leave without saving?' in _keys(s, 'esc', 'esc') and s.done is None)
    t.C('ctrl+s shows the changes and waits for enter', 'Save these changes?' in _keys(s, 'esc', 'save') and s.done is None)
    _keys(s, 'esc', *'country', 'enter', 'down', 'enter')
    t.C('choosing the value of the unit takes the change back', s.changes == {})
    v = _keys(coding_ui.Session(files, model), *'modell', 'enter')
    t.C('a feature of several bytes: only its length, not to be set', '(4 bytes)' in v and 'cannot' not in v and 'only features of one byte' in v)
    t.C('keys of the terminal', coding_ui.split_keys('a\x1b[A\x1b[6~\x1b\x13\r') == ['a', 'up', 'pgdn', 'esc', 'save', 'enter'])
    t.C('fits a small terminal', all(coding_ui.Session(files, model).view(h).plain.count('\n') < h for h in (10, 16, 24, 60)))


class Terminal:
    """python ARGS in a terminal of 100 x 30"""
    def __init__(self, *args):
        self.fd, sub = pty.openpty()
        self.sub, self.text = sub, ''
        fcntl.ioctl(sub, termios.TIOCSWINSZ, struct.pack('4H', 30, 100, 0, 0))
        self.p = subprocess.Popen([sys.executable, *args], stdin=sub, stdout=sub, stderr=sub, env=dict(os.environ, TERM='xterm-256color'))
        self.was = self.modes()

    def modes(self) -> list:
        """the terminal's settings; without PENDIN, which macOS sets by itself at every change of them"""
        a = termios.tcgetattr(self.sub)
        a[3] &= ~termios.PENDIN
        return a

    def until(self, want: str, secs: float = 60) -> bool:
        """read until WANT is shown; what came before it is used up"""
        end = time.time() + secs
        while want not in self.text:
            if time.time() > end or not select.select([self.fd], [], [], max(0, end - time.time()))[0]:
                return False
            self.text += console.plain(os.read(self.fd, 65536).decode('utf-8', 'replace'))
        self.text = self.text.split(want, 1)[1]
        return True

    def ended(self, secs: float = 20) -> int | None:
        """its exit code; what it still shows is read meanwhile (it waits for that before it puts the terminal back)"""
        end = time.time() + secs
        while self.p.poll() is None and time.time() < end:
            if select.select([self.fd], [], [], 0.2)[0]:
                os.read(self.fd, 65536)
        return self.p.poll()

    def send(self, s: str):
        os.write(self.fd, s.encode())


def run(t: Test) -> int:
    model = coding.load_model()
    with t.emu() as e:
        if not e.ctl.wait_line('UNIT-INETD-UP', 240, 0):
            raise RuntimeError('inetd/FTP did not come up (see %s)' % e.log_path)
        u = car.Unit('emu:' + e.name)
        files = car.read_coding(u)
        _offline(t, files, model)
        for cmd in ([], ['read'], ['set', 'COUNTRY=ece']):
            r = subprocess.run([sys.executable, '-m', 'cic', 'car', 'coding', *cmd], capture_output=True, text=True, timeout=60,
                               env=dict(os.environ, CIC_TARGET='emu:' + e.name))
            t.C('without --target nothing is reached: coding %s' % ' '.join(cmd), r.returncode == 2 and '--target' in r.stderr and 'target:' not in r.stdout, r.stderr[-80:])
        for what, target, env in (('an empty --target', '', {}), ('CIC_HOST leading elsewhere', 'emu:' + e.name, {'CIC_HOST': '192.0.2.1'})):
            r = subprocess.run([sys.executable, '-m', 'cic', 'car', 'coding', 'read', '--target', target], capture_output=True, text=True, timeout=60, env=dict(os.environ, **env))
            t.C('refused: ' + what, r.returncode == 1 and 'Nothing was reached' in r.stderr, r.stderr[-120:])
        term = Terminal('-m', 'cic', 'car', 'coding', '--target', 'emu:' + e.name)
        try:
            t.C('the command opens the session', term.until('type to search'))
            term.send('country')
            t.C('search in the terminal', term.until('> country') and term.until('us (11)'))
            term.send('\r')
            ok = term.until('on the unit')
            term.send('\x1b[A\r')
            t.C('a value chosen with the arrow keys', ok and term.until('→ ece (10)'))
            term.send('\x13')
            ok = term.until('Save these changes?')
            term.send('\r')
            t.C('ctrl+s, enter: saved, and the session goes on', ok and term.until('and read back.', 180) and term.until('type to search'))
            term.send('\x1b')
            t.C('esc leaves, exit code 0', term.ended() == 0)
            t.C('the terminal is as it was', term.modes() == term.was)
        finally:
            term.p.kill()
            term.p.wait()
        d = coding.diff(coding.decode(files, model), coding.decode(car.read_coding(u), model))
        t.C('the unit holds the new value, nothing else changed', [(x['name'], x['b_alias']) for x in d] == [('COUNTRY', 'ece')], str(d))
        t.C('HMI alive, no reset', e.alive() and e.ctl.status()['resets'] == 0)
    return t.finish()
