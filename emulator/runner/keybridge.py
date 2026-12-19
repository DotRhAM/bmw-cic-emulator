"""keybridge.py -- reusable host keyboard -> device-event bridge for the emulator (emu/doom-notes/doom-emu.md).

Layers (each replaceable):
  KeyWindow  Tk capture window: KeyPress/KeyRelease -> Keys.press/release (autorepeat folded, X11 release+press pairs debounced).
  Keys       iDrive semantics on top of key edges: pad edges, knob click/long-press/rotation repeat, FIRE refire, hard keys.
             Emits symbolic events  sink(name, down)  with name in up/right/down/left/push/rot/MENU/BACK/OPTION/RADIO/CD/NAV/TEL.
  sink       any callable (name, down).  SerialSink = the CH4 backend (2-byte frames -> QEMU SCIF0 -> guest fake-ch4 -S).
             A future HMI backend (HmiMain over MOST via fake-mtp) only needs another sink; the keymap/semantics stay.
  KEYMAP     Tk keysym -> logical key (up down left right fire enter esc rotl rotr MENU BACK ... ); pass your own to KeyWindow.
Needs a Python with tkinter (brew python3.14).  Stdlib only."""
import threading, time
try:
    import tkinter
except ImportError:
    tkinter = None

# ---- event codes (must match fake-ch4.c ser_event) -------------------------------------------------------------
EV = dict(up=1, right=2, down=3, left=4, push=5, rot=6, MENU=7, BACK=8, OPTION=9, RADIO=10, CD=11, NAV=12, TEL=13, pad0=14, stat=0x3E, ping=0x3F)

def frame(ev, down):
    b0 = 0x80 | (0x40 if down else 0) | ev
    return bytes([b0, (~b0) & 0x7F])


class SerialSink:
    """CH4 backend: frame = b0 0x80|down<<6|ev, b1 ~b0&0x7F (must match fake-ch4.c ser_event). `write` = callable(bytes)."""
    def __init__(s, write): s.write = write; s.n = 0
    def __call__(s, name, down):
        ev = EV[name] if isinstance(name, str) else name
        s.write(frame(ev, 1 if down else 0)); s.n += 1

# ---- key semantics (shared by the Tk front end and the scripted tests) ----------------------------------------
class Keys:
    FIRE_REFRESH, ESC_HOLD, CLICK, ROT_RATE = 0.45, 0.70, 0.08, 0.09    # in GUEST seconds except ROT_RATE; thresholds are guest-clock (600 ms / 1 s)
    BACK_QUIT = 1.3
    def hs(s, g): return min(g / max(s.speed(), 0.1), 6.0)               # guest seconds -> host seconds
    def __init__(s, sink, speed=None):
        s.speed = speed or (lambda: 1.0)       # guest-seconds per host-second (the emulator runs slower than wall clock)
        s.sink = sink; s.down = set(); s.timers = {}; s.lock = threading.Lock()
    def _later(s, key, dt, fn):
        t = threading.Timer(dt, fn); t.daemon = True
        with s.lock:
            old = s.timers.pop(key, None)
            if old: old.cancel()
            s.timers[key] = t
        t.start()
    def _cancel(s, key):
        with s.lock:
            t = s.timers.pop(key, None)
        if t: t.cancel()
    def press(s, name):
        if name in s.down: return                       # autorepeat
        s.down.add(name)
        if name in ('up', 'right', 'down', 'left') or name in ('MENU', 'BACK', 'OPTION', 'RADIO', 'CD', 'NAV', 'TEL'):
            s.sink(name, 1)
        elif name == 'fire':
            s.sink('push', 1); s._later('fire', s.hs(s.FIRE_REFRESH), s._refire)
        elif name == 'enter':
            s.sink('push', 1); s._later('enter', s.hs(s.CLICK), lambda: s._end('enter'))
        elif name == 'esc':
            s.sink('push', 1); s._later('esc', s.hs(s.ESC_HOLD), lambda: s._end('esc'))
        elif name in ('rotl', 'rotr'): s._rot(name)
        elif name == 'quit':        # macro: BACK held long enough for Doom's 1 s (guest clock) quit
            s.sink('BACK', 1); s._later('quit', s.hs(s.BACK_QUIT), lambda: (s.sink('BACK', 0), s.down.discard('quit')))
    def _end(s, name): s.sink('push', 0); s.down.discard(name)
    def _refire(s):
        if 'fire' in s.down:
            s.sink('push', 0); s.sink('push', 1); s._later('fire', s.hs(s.FIRE_REFRESH), s._refire)
    ROT_DELAY = 0.40                                       # host seconds before a held rotate key starts repeating (a tap = one detent)
    def _rot(s, name, first=True):
        if name in s.down:
            s.sink('rot', 1 if name == 'rotr' else 0)
            s._later(name, s.ROT_DELAY if first else s.ROT_RATE, lambda: s._rot(name, False))
    def release(s, name):
        if name not in s.down: return
        s.down.discard(name)
        if name in ('up', 'right', 'down', 'left') or name in ('MENU', 'BACK', 'OPTION', 'RADIO', 'CD', 'NAV', 'TEL'):
            s.sink(name, 0)
        elif name == 'fire': s._cancel('fire'); s.sink('push', 0)
        elif name in ('rotl', 'rotr'): s._cancel(name)
        # enter / esc release themselves on their own timers
    def hold(s, name, secs): s.press(name); time.sleep(secs); s.release(name)
    def tap(s, name, secs=None): s.hold(name, secs if secs is not None else s.hs(0.12))

KEYMAP = {'Up': 'up', 'Down': 'down', 'Left': 'left', 'Right': 'right', 'space': 'fire', 'Control_L': 'fire', 'Control_R': 'fire',
          'Return': 'enter', 'KP_Enter': 'enter', 'Escape': 'esc', 'q': 'rotl', 'Q': 'rotl', 'e': 'rotr', 'E': 'rotr',
          'BackSpace': 'quit', 'Delete': 'quit', 'comma': 'rotl', 'period': 'rotr', '1': 'MENU', '2': 'BACK', '3': 'OPTION', '4': 'RADIO', '5': 'CD', '6': 'NAV', '7': 'TEL'}



class KeyWindow:
    """Small focused Tk window.  on_close() is called when the window is closed or F12 pressed."""
    HELP = ('arrows  pad (diagonals ok)\nSpace/Ctrl  FIRE (hold = refire)\nEnter  knob click (menu confirm/use)\n'
            'Esc  knob long press (Doom menu)\nQ/E or ,/.  knob rotate -1/+1 (turn)\n'
            '1 MENU 2 BACK 3 OPTION 4 RADIO 5 CD 6 NAV 7 TEL\nhold 2 (BACK) 1 s guest-time = quit Doom\nBackspace = quit Doom (auto-timed BACK hold)\nF12 = quit emulator\n\n'
            'Keep this window focused while playing.')
    def __init__(s, keys, keymap=None, title='Doom keys', help_text=None, poll=None, extra=None):
        s.extra = extra or {}; s.keys = keys; s.km = keymap or KEYMAP; s.pend = {}
        s.root = r = tkinter.Tk(); r.title(title); r.geometry('460x300+40+40')
        tkinter.Label(r, justify='left', font=('Menlo', 11), text=help_text or s.HELP).pack(padx=10, pady=10, anchor='w')
        r.bind('<KeyPress>', s._down); r.bind('<KeyRelease>', s._up); r.focus_force()
        if poll:
            def tick():
                if poll(): r.destroy(); return
                r.after(500, tick)
            r.after(500, tick)
    def _down(s, ev):
        if ev.keysym == 'F12': s.root.destroy(); return
        if ev.keysym in s.extra:
            if ev.keysym not in s.keys.down: s.keys.down.add(ev.keysym); s.extra[ev.keysym]()
            return
        n = s.km.get(ev.keysym)
        if not n: return
        t = s.pend.pop(n, None)
        if t: s.root.after_cancel(t)
        s.keys.press(n)
    def _up(s, ev):
        s.keys.down.discard(ev.keysym)
        n = s.km.get(ev.keysym)
        if n: s.pend[n] = s.root.after(12, lambda: (s.pend.pop(n, None), s.keys.release(n)))
    def run(s):
        s.root.mainloop()
        for n in list(s.keys.down): s.keys.release(n)


# qcode names (QEMU QKeyCode) sent by the cic-keys device -> logical keys
QCODE_MAP = {'left': 'left', 'right': 'right', 'up': 'up', 'down': 'down', 'spc': 'fire', 'ctrl': 'fire', 'ctrl_r': 'fire',
             'ret': 'enter', 'kp_enter': 'enter', 'esc': 'esc', 'q': 'rotl', 'e': 'rotr', 'comma': 'rotl', 'dot': 'rotr',
             '1': 'MENU', '2': 'BACK', '3': 'OPTION', '4': 'RADIO', '5': 'CD', '6': 'NAV', '7': 'TEL',
             'backspace': 'quit', 'delete': 'quit'}

class QemuKeySource:
    """Key events typed into the QEMU window (hw/sh4/cic-keys.c, emu/patches/0022) arrive as lines 'D <qcode>' / 'U <qcode>' on a unix
    socket; this maps them to logical keys.  `extra` = {qcode: callable} for non-iDrive keys (e.g. 'f1': start Doom); 'f12' calls on_quit."""
    def __init__(s, path, keys, keymap=None, extra=None, on_quit=None):
        import socket
        s.keys = keys; s.km = keymap or QCODE_MAP; s.extra = extra or {}; s.on_quit = on_quit; s.stop = False
        s.sock = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try: s.sock.connect(path); break
            except OSError: time.sleep(0.1)
        threading.Thread(target=s._run, daemon=True).start()
    def _run(s):
        buf = b''
        while not s.stop:
            try: d = s.sock.recv(256)
            except OSError: break
            if not d: break
            buf += d
            while b'\n' in buf:
                ln, buf = buf.split(b'\n', 1); w = ln.decode('latin1').split()
                if len(w) != 2: continue
                down, q = w[0] == 'D', w[1]
                if q == 'f12' and down:
                    if s.on_quit: s.on_quit()
                    continue
                if q in s.extra:
                    if down and q not in s.keys.down: s.keys.down.add(q); s.extra[q]()
                    elif not down: s.keys.down.discard(q)
                    continue
                n = s.km.get(q)
                if not n: continue
                (s.keys.press if down else s.keys.release)(n)
