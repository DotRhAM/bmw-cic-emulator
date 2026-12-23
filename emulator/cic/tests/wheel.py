"""The steering wheel's voice and phone buttons and telephone calls while an app is on screen (car/platform/shim.cpp, HMI_VOICE_BUTTON and
HMI_CALLS), with the example app and no phone: the voice button goes to the app; the phone button still reaches the HMI's own handler (it
opens the contacts / the last calls in the instrument cluster, which the emulator does not have); a call in any state, incoming or
dialled, opens none of BMW's call pages over the app; MENU leaves the app while it rings; without an app BMW's pages open as before.
The calls are state messages of the phone module (Combox, FBlock 0x50 instance 2, CallState 0x253).  Not covered: answering with BMW's own
controls (without an app the HMI sends no accept here either: the module is only its call state)."""
import re
import time

from ..control import most
from ..screen import pdiff
from .harness import Test

GREP = '/mnt/EFS_RO/opt/bin/grep'
RINGING, ACTIVE = 1, 2


def run(t: Test) -> int:
    with t.emu(enable_apps=True) as e:
        c = e.ctl

        def call(state, wait=2.5):
            c.inj(most(0x50, 2, 0x253, [0, 0, state] + [0] * 7))
            time.sleep(wait)

        def app():
            """(focus, voice presses, call pages held back) of the example, from the platform's shared memory"""
            for _ in range(3):                                   # a console line can be mixed with another program's
                m = re.search(r' focus=(\d).* voice=(\d+) calls=(\d+)', e.slot('example'))
                if m:
                    return tuple(int(x) for x in m.groups())
                time.sleep(1)
            return (-1, -1, -1)

        def handler():
            n = re.findall(r'^\d+\s*$', c.sh(GREP + ' -c onTelephoneButtonPressed /dev/shmem/otf.log', 30).replace('\r', ''), re.M)
            return int(n[-1]) if n else -1

        c.wait_line('apps: scan complete', 300, 0)
        menu = e.shot('menu')
        e.to_app('example')
        e.nav('rot-9 enter w4')
        for _ in range(15):
            if any('calls: hooked' in l for l in e.shim_lines()):
                break
            time.sleep(2)
        t.C('example on screen, both hooks in place', app()[0] == 1 and all(any(w in l for l in e.shim_lines()) for w in ('voice button: hooked', 'calls: hooked')))

        c.ok('button voice')
        time.sleep(2)
        a = app()
        t.C('voice button: to the app, once, the app stays', a[:2] == (1, 1), str(a))
        n = handler()
        c.ok('button phone')
        time.sleep(2)
        a = app()
        t.C("phone button: the HMI's own handler, the app stays", a[0] == 1 and handler() == n + 1, str(a))

        call(RINGING, 4)
        a = app()
        t.C('ringing: popup held back once, the app stays', a[0] == 1 and a[2] == 1, str(a))
        call(ACTIVE)
        b = app()
        t.C('answered: call page held back, the app stays', b[0] == 1 and b[2] > a[2], str(b))
        call(0)
        lost = []
        for s in (3, 4, 5, 6):                                   # the other states: dialling, held, ending
            call(s, 1.5)
            if app()[0] != 1:
                lost.append(s)
            call(0, 1)
        t.C('the other call states: the app stays', not lost, 'lost at %s' % lost)

        call(RINGING, 2)
        c.key('MENU')
        time.sleep(3)
        t.C('MENU while it rings leaves the app', app()[0] == 0)
        call(0)
        held = app()[2]
        call(RINGING, 5)
        p = e.shot('popup')
        t.C("no app on screen: BMW's popup opens, nothing held back", app()[2] == held and pdiff(menu, p) > 50000, 'px %d' % pdiff(menu, p))
        call(0)
        st = c.status()
        t.C('HmiMain alive, no reset', e.alive() and st['resets'] == 0, 'resets %d' % st['resets'])
    return t.finish()
