"""The interactive coding session (`cic car coding`): a live area at the bottom of the terminal, what came before stays in the scrollback.

Session is the state: key() takes one key, view() gives the lines to show; it knows neither the terminal nor the unit.  run() connects it
to the terminal and returns the changes the user confirmed.  Nothing is read or written here: car.coding_session() does that."""
import contextlib
import os
import select
import shutil
import sys
import termios
import tty

from rich.live import Live
from rich.text import Text

from . import coding, console

TABS = ('All',) + coding.BLOCKS
SEQ = {'[A': 'up', '[B': 'down', '[5~': 'pgup', '[6~': 'pgdn', '[H': 'home', '[F': 'end', '[1~': 'home', '[4~': 'end', '[Z': 'backtab',
       'OA': 'up', 'OB': 'down', 'OH': 'home', 'OF': 'end'}
CTRL = {'\r': 'enter', '\n': 'enter', '\t': 'tab', '\x7f': 'backspace', '\x08': 'backspace', '\x13': 'save', '\x15': 'clear', '\x03': 'quit', '\x04': 'quit'}


class Session:
    """VIEW: 'list' (type to filter), 'values' (one feature), 'review' (the changes, before saving), 'leave' (unsaved changes)"""
    def __init__(self, files: dict, model: list[dict]):
        self.rows = coding.decode(files, model)
        self.feature = {f['name']: f for f in model}
        self.changes: dict[str, int] = {}
        self.view_, self.filter, self.tab, self.at, self.value_at = 'list', '', 0, 0, 0
        self.note = ''
        self.done: str | None = None                 # 'save' or 'quit' when the session is over

    # -- what is there --
    def shown(self) -> list[dict]:
        words = self.filter.lower().split()
        rows = [r for r in self.rows if self.tab in (0, TABS.index(r['block'])) and all(w in r['name'].lower() for w in words)]
        typed = '_'.join(words)                      # the feature with exactly this name first, then those that begin with it
        return sorted(rows, key=lambda r: (r['name'].lower() != typed, not r['name'].lower().startswith(typed))) if typed else rows

    def current(self) -> dict | None:
        rows = self.shown()
        return rows[min(self.at, len(rows) - 1)] if rows else None

    def values(self, r: dict) -> list[dict]:
        """the settings of a feature by value; the one it holds is there even when BMW's table does not name it"""
        v = [{'value': x['value'], 'alias': x['alias']} for x in self.feature[r['name']]['values']]
        if r['value'] not in [x['value'] for x in v]:
            v.append({'value': r['value'], 'alias': None})
        return sorted(v, key=lambda x: x['value'])

    def named(self, r: dict, value: int) -> str:
        return coding.show_alias(next((v for v in self.values(r) if v['value'] == value), {'alias': None, 'value': value}))

    # -- keys --
    def key(self, k: str):
        self.note = ''
        if k == 'quit':
            self.done = 'quit'
        else:
            getattr(self, '_key_' + self.view_)(k)

    @staticmethod
    def _move(k: str, at: int, n: int) -> int:
        step = {'up': -1, 'down': 1, 'pgup': -10, 'pgdn': 10, 'home': -n, 'end': n}.get(k, 0)
        return max(0, min(n - 1, at + step))

    def _key_list(self, k: str):
        if k == 'enter':
            r = self.current()
            if r and r['name'] in coding.LONG:
                self.note = '%s is %d bytes long: only features of one byte can be set' % (r['name'], coding.LONG[r['name']])
            elif r:
                self.value_at = [v['value'] for v in self.values(r)].index(self.changes.get(r['name'], r['value']))
                self.view_ = 'values'
        elif k == 'esc':
            if self.filter:
                self.filter, self.at = '', 0
            elif self.changes:
                self.view_ = 'leave'
            else:
                self.done = 'quit'
        elif k == 'save':
            if self.changes:
                self.view_ = 'review'
            else:
                self.note = 'nothing changed yet'
        elif k in ('tab', 'backtab'):
            self.tab, self.at = (self.tab + (1 if k == 'tab' else -1)) % len(TABS), 0
        elif k in ('backspace', 'clear'):
            self.filter, self.at = self.filter[:-1] if k == 'backspace' else '', 0
        elif len(k) == 1:
            self.filter, self.at = self.filter + k, 0
        else:
            self.at = self._move(k, self.at, len(self.shown()))

    def _key_values(self, k: str):
        r = self.current()
        vals = self.values(r)
        if k == 'esc':
            self.view_ = 'list'
        elif k == 'enter':
            v = vals[self.value_at]['value']
            if v == r['value']:
                self.changes.pop(r['name'], None)       # back to what the unit has
            else:
                self.changes[r['name']] = v
            self.view_ = 'list'
        else:
            self.value_at = self._move(k, self.value_at, len(vals))

    def _key_review(self, k: str):
        if k == 'enter':
            self.done = 'save'
        elif k == 'esc':
            self.view_ = 'list'

    def _key_leave(self, k: str):
        if k == 'enter':
            self.done = 'quit'
        elif k == 'esc':
            self.view_ = 'list'

    # -- the picture --
    def view(self, height: int = 24) -> Text:
        room = max(3, min(14, height - 7))
        return Text('\n', no_wrap=True, overflow='ellipsis').join(getattr(self, '_view_' + self.view_)(room))

    @staticmethod
    def _window(n: int, at: int, room: int) -> range:
        first = max(0, min(at - room // 2, n - room))
        return range(first, min(n, first + room))

    def _foot(self, keys: str) -> list[Text]:
        return [Text(), Text('  ' + self.note, 'yellow') if self.note else Text('  ' + keys, 'dim')]

    def _change(self, r: dict) -> Text:
        t = Text(coding.show_alias(r))
        if r['name'] in self.changes:
            t.stylize('dim')
            t.append(' → ' + self.named(r, self.changes[r['name']]), 'not dim yellow')
        return t

    def _view_list(self, room: int) -> list[Text]:
        rows = self.shown()
        self.at = max(0, min(self.at, len(rows) - 1))
        out = [Text.assemble(('> ', 'bold'), self.filter, ('█', 'dim'), ('' if self.filter else ' type to search', 'dim')),
               Text('  ').append_text(Text(' ').join(Text(' %s ' % t, 'reverse' if i == self.tab else 'dim') for i, t in enumerate(TABS)))]
        w = max((len(r['name']) for r in rows), default=0)
        for i in self._window(len(rows), self.at, room):
            r = rows[i]
            t = Text('  ❯ ' if i == self.at else '    ', 'bold cyan' if i == self.at else '')
            out.append(t.append(r['name'].ljust(w) + '  ').append_text(self._change(r)))
        if not rows:
            out.append(Text('    no feature has that name', 'dim'))
        n = len(self.changes)
        count = '%d of %d' % (self.at + 1, len(rows)) if rows else '0'
        return out + self._foot('%s · ↑↓ move · tab block · enter values%s · esc %s' % (
            count, ' · ctrl+s save %d change%s' % (n, '' if n == 1 else 's') if n else '', 'clear' if self.filter else 'quit'))

    def _view_values(self, room: int) -> list[Text]:
        r = self.current()
        vals = self.values(r)
        out = [Text.assemble((r['name'], 'bold'), ('  %s, byte %d, mask 0x%02x' % (r['block'], r['offset'], r['mask']), 'dim')), Text()]
        for i in self._window(len(vals), self.value_at, room):
            v = vals[i]
            t = Text('  ❯ ' if i == self.value_at else '    ', 'bold cyan' if i == self.value_at else '').append(coding.show_alias(v))
            if v['value'] == r['value']:
                t.append('  ● on the unit', 'green')
            if v['value'] == self.changes.get(r['name']):
                t.append('  ● chosen', 'yellow')
            out.append(t)
        return out + self._foot('↑↓ move · enter choose · esc back')

    def _changes(self, room: int) -> list[Text]:
        rows = [r for r in self.rows if r['name'] in self.changes]
        w = max(len(r['name']) for r in rows)
        out = [Text('    ' + r['name'].ljust(w) + '  ').append_text(self._change(r)) for r in rows[:room]]
        return out + [Text('    and %d more' % (len(rows) - room), 'dim')] * (len(rows) > room)

    def _view_review(self, room: int) -> list[Text]:
        return [Text('Save these changes?', 'bold'), Text()] + self._changes(room) + self._foot('enter save · esc back')

    def _view_leave(self, room: int) -> list[Text]:
        return [Text('Leave without saving?', 'bold'), Text()] + self._changes(room) + self._foot('enter leave · esc back')


# ---- the terminal ----
def split_keys(s: str) -> list[str]:
    """what the terminal sent -> keys: a character, or a name of SEQ / CTRL / 'esc'"""
    out = []
    while s:
        if s[0] == '\x1b' and len(s) > 1 and s[1] in '[O':
            n = 2
            while n < len(s) and not ('@' <= s[n] <= '~'):
                n += 1
            out.append(SEQ.get(s[1:n + 1], ''))
            s = s[n + 1:]
        else:
            out.append('esc' if s[0] == '\x1b' else CTRL.get(s[0], s[0] if s[0].isprintable() else ''))
            s = s[1:]
    return [k for k in out if k]


@contextlib.contextmanager
def _keys():
    """yields a function that waits for the next keys; the terminal is put back at the end, however it ends"""
    fd = sys.stdin.fileno()
    was = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        a = termios.tcgetattr(fd)
        a[0] &= ~termios.IXON                        # else ctrl+s stops the output
        a[3] &= ~termios.ISIG                        # ctrl+c is a key here
        termios.tcsetattr(fd, termios.TCSADRAIN, a)

        def read() -> list[str]:
            b = os.read(fd, 1024)
            if not b:
                return ['quit']
            while (b[-1:] == b'\x1b' or b[-2:] in (b'\x1b[', b'\x1bO')) and select.select([fd], [], [], 0.05)[0]:     # an arrow key cut in two
                b += os.read(fd, 1024)
            return split_keys(b.decode('utf-8', 'ignore'))
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, was)


def usable() -> bool:
    return sys.stdin.isatty() and console.out.is_terminal


def run(files: dict, model: list[dict]) -> dict:
    """the session on the terminal; {feature: value} to save, {} when the user left"""
    s = Session(files, model)
    draw = lambda: s.view(shutil.get_terminal_size().lines)
    with _keys() as read, Live(draw(), console=console.out, auto_refresh=False, transient=True) as live:
        while not s.done:
            for k in read():
                s.key(k)
                if s.done:
                    break
            else:
                live.update(draw(), refresh=True)
    return s.changes if s.done == 'save' else {}
