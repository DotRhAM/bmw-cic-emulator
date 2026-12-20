"""Input through the MOST path: controller events injected into fake-mtp (`ctl inj`) reach HmiMain, as opposed to the iDrive key path
the other tests use.  Menu drawn, rotate moves the highlight by exactly one row, press changes the screen."""
from ..screen import nonblack, pdiff, sel_row
from .harness import Test


def run(t: Test) -> int:
    with t.emu() as e:
        c = e.ctl
        p0 = e.shot('menu')
        n0 = nonblack(p0)
        t.C('menu drawn (nonblack px %d)' % n0, n0 > 50000)
        c.inj('rot 1')
        p1 = e.settle('rot', p0)
        n = pdiff(p0, p1)
        r0, r1 = sel_row(p0), sel_row(p1)
        # the highlight must move by exactly the commanded number of detents (a bare pixel diff also passes on a wrong row)
        t.C('rotate moves the highlight by 1 row(s): row %s -> %s (diff px %d)' % (r0, r1, n), n > 200 and r0 is not None and r1 is not None and r1 - r0 == 1)
        c.inj('click')
        p2 = e.settle('press', p1)
        n2 = pdiff(p1, p2)
        t.C('press changes screen (diff px %d)' % n2, n2 > 2000)
    return t.finish()
