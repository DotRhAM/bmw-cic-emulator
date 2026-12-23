"""'Switch off control display': HmiMain shows its black window and sets D1.02 UserMonitorControl 0x432 to 0; the Status from the PowerState
device (a fake-mtp rule standing in for CicHighEceUsaRoot) disables the screen; a press or hard key sets it back to 1 and the Status
re-enables it.  Rotate is not a wake key in HmiMain."""
import re
import time

from .. import console
from ..screen import nonblack, opt_row, pdiff_hdr, sel_row
from .harness import Test


def display_off(e, name: str):
    """from the Telephone page: pad right twice (Options panel), select row 1 'Switch off control display', press; returns (shot, row).
    Fixed waits, not settle(): the Telephone page's 'Please wait' spinner never stops animating."""
    c = e.ctl
    c.key('right')
    time.sleep(2)
    c.key('right')
    time.sleep(5)
    p = e.shot(name + 'opt')
    for _ in range(4):
        r = opt_row(p)
        if r == 1 or r is None:
            break
        c.rot(1 if r < 1 else -1)
        time.sleep(3)
        p = e.shot(name + 'opt')
    console.say('options panel row %s' % opt_row(p))
    c.key('enter')
    time.sleep(6)
    return e.shot(name), opt_row(p)


def run(t: Test) -> int:
    with t.emu() as e:
        c = e.ctl
        p0 = e.shot('menu')
        t.C('HMI menu drawn', nonblack(p0) > 50000)
        c.key('TEL')
        time.sleep(15)
        pt = e.shot('tel')
        poff, r = display_off(e, 'off1')
        n = nonblack(poff)
        t.C('Options panel: Switch off control display selected', r == 1, 'row %s' % r)
        t.C('display off: screen black', n == 0, '%d non-black px' % n)
        c.rot(1)
        time.sleep(5)
        n = nonblack(e.shot('rot'))
        t.C('rotate does not wake it (HmiMain wake-key table)', n == 0, '%d non-black px' % n)
        c.key('enter')
        time.sleep(6)
        pw = e.shot('wake1')
        d = pdiff_hdr(pt, pw)
        t.C('press wakes it: Telephone page back', nonblack(pw) > 50000 and 0 <= d < 5000, '%d non-black px, %d px from the page before' % (nonblack(pw), d))
        poff2, r = display_off(e, 'off2')
        n = nonblack(poff2)
        t.C('display off again: screen black', r == 1 and n == 0, 'row %s, %d non-black px' % (r, n))
        c.key('MENU')
        pm = e.settle('wake2', poff2, quiet=5)
        r0 = sel_row(pm)
        t.C('MENU wakes it to the main menu', nonblack(pm) > 50000 and r0 is not None, 'row %s' % r0)
        c.rot(1)
        pr = e.settle('rot2', pm)
        r1 = sel_row(pr)
        t.C('menu takes the knob after the wake', r0 is not None and r1 == r0 + 1, 'row %s -> %s' % (r0, r1))
        log = c.sh('cat /dev/shmem/mtp.log', 300)
        sets = re.findall(r'MTP in .*fb=D1 inst=02 fkt=0432 op=0 .*payload\[1\]=(\w\w)', log)
        sts = log.count('rule set: D1.02 fkt 432')
        t.C('UserMonitorControl 0x432 Set 0/1 each answered with its Status', sets == ['00', '01', '00', '01'] and sts == 4, 'Sets %s, Status answers %d' % (sets, sts))
    return t.finish()
