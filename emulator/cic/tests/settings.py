"""Settings > Control display > Brightness: +3 detents must stick within the session (re-open shows it), be saved on the host (the unit's
settings state), and be shown again after a restart of the unit.  Two boots of one persistent unit; the slider is found by scanning
the page."""
import os
import time

from .. import unit as units
from ..screen import find_bar_end
from .harness import Test

DETENT_PX = 8                      # the slider moves 8 px per detent


def open_brightness(e, p0: str) -> str:
    """main menu (CD/Multimedia selected) -> Settings (row 7) -> Control display -> Brightness slider shown"""
    e.ctl.rot(7)
    p = e.settle('setrow', p0)
    e.ctl.key('enter')
    p = e.settle_big('settings', p, 50000)
    e.ctl.key('enter')
    return e.settle_big('ctrldisp', p, 20000)


def run(t: Test) -> int:
    name = 'settings-%d' % os.getpid()
    with t.emu('boot1', name=name, ephemeral=False, fresh=True, delete_unit=False) as e:
        c = e.ctl
        state = os.path.join(units.UNITS, name, 'mtp-state.txt')
        p1 = open_brightness(e, e.shot('menu'))
        b0 = find_bar_end(p1)
        t.C('Brightness slider shown', b0 is not None, 'bar end x=%s' % b0)
        c.key('enter')
        time.sleep(2)
        for _ in range(3):
            c.rot(1)
            time.sleep(0.1)
        time.sleep(2)
        c.key('enter')
        p2 = e.settle('bright', p1, quiet=5)
        b1 = find_bar_end(p2)
        t.C('value kept after confirming (+3 detents)', b0 is not None and b1 == b0 + 3 * DETENT_PX, 'bar end %s -> %s' % (b0, b1))
        c.key('BACK')
        p3 = e.settle('setback', p2)
        c.key('enter')
        p4 = e.settle_big('reopen', p3, 20000)
        b2 = find_bar_end(p4)
        t.C('value shown again after re-opening the page', b2 == b1, 'bar end %s' % b2)
        st = open(state).read() if os.path.exists(state) else ''
        t.C('saved on the host', 'stat 6F 01 4F0 24' in st, st.strip().splitlines()[-1] if st.strip() else '(no state file)')
    with t.emu('boot2', name=name, ephemeral=False) as e:
        p5 = open_brightness(e, e.shot('menu'))
        b3 = find_bar_end(p5)
        t.C('after restart: saved value shown', b0 is not None and b3 == b0 + 3 * DETENT_PX, 'bar end %s (first boot default %s)' % (b3, b0))
        t.C('HmiMain still alive', e.alive())
    return t.finish()
