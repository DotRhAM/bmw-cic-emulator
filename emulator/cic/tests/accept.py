"""Acceptance: HMI menu drawn, rotate moves exactly one row, press opens Radio, BACK returns, HmiMain still alive."""
from ..screen import nonblack, pdiff, pdiff_hdr, sel_row
from .harness import Test


def run(t: Test) -> int:
    with t.emu() as e:
        c = e.ctl
        p0 = e.shot('menu')
        r0 = sel_row(p0)
        t.C('HMI menu drawn', nonblack(p0) > 50000, 'nonblack=%d row=%s' % (nonblack(p0), r0))
        c.rot(1)
        p1 = e.settle('rot', p0)
        r1 = sel_row(p1)
        t.C('rotate +1 moves exactly one row', r0 is not None and r1 is not None and r1 - r0 == 1, 'row %s -> %s, diff %d px' % (r0, r1, pdiff(p0, p1)))
        c.key('enter')                                            # knob press opens the selected entry
        p2 = e.settle_big('press', p1, 100000)
        n2 = pdiff(p1, p2)
        t.C('press opens the Radio entry', n2 > 100000, 'diff %d px' % n2)
        c.key('BACK')
        p3 = e.settle('back', p2, quiet=8, cap=120)
        n3 = pdiff_hdr(p1, p3)
        t.C('BACK returns to the menu frame', n3 < 500, 'diff vs pre-press frame %d px outside the status-panel title (%d px in all), row %s' % (n3, pdiff(p1, p3), sel_row(p3)))
        t.C('HmiMain still alive', e.alive())
    return t.finish()
