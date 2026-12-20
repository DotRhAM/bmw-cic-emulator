"""Doom as a platform app (car/apps/doom), without the phone (`cic run --enable-apps`): Open from Apps -> the supervisor starts it, it
takes the screen (its own layermanager displayable) and the frames change (the game renders) -> an iDrive key reaches the game and
changes the screen -> MENU: the HMI's menu is back, Doom pauses -> Open again: Doom is shown again -> kill -9: the supervisor reports the
death and shows the HMI's displayable -> the HMI is usable.  HmiMain alive, no watchdog reset.  Without a WAD in the user's inputs:
Open shows the status "no WAD" and MENU returns."""
import re

from ..screen import nonblack, pdiff, rdiff, sel_row
from .harness import Test

D = '/mnt/hbuser/cicapps/apps/doom'
MENU_BOX = (0, 60, 840, 480)                      # the HMI main menu outside the status line


def run(t: Test) -> int:
    with t.emu(enable_apps=True) as e:
        c = e.ctl
        c.wait_line('apps: scan complete', 300, 0)          # the supervisor's first scan: every app declared
        p = c.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60)
        t.C('doom declared by the supervisor (title "Doom")', 'name="doom" title="Doom"' in p, next((l for l in p.splitlines() if 'doom' in l), '')[:80])
        wad = 'doom2.wad' in c.sh('/mnt/EFS_RO/bin/ls %s' % D, 60)
        pm0 = e.shot('menu')
        row0 = sel_row(pm0)
        e.to_app('doom')
        pg = e.shot('doom-page')
        mk = c.console_mark()
        c.key('enter')
        up = c.wait_line('DOOM UP pid=', 90, mk)
        pid = up.split('pid=')[1].split()[0] if up else None
        if not wad:
            nw = c.wait_line('DOOM no WAD', 30, mk)                # the status is set right after this line; the probe round trip is longer
            p = c.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60)
            t.C('no WAD in the user\'s inputs: Doom starts, reports "no WAD" in its status, draws nothing', bool(nw) and 'status="no WAD"' in p, (nw or '')[:100])
            c.key('MENU')
            pmn = e.settle('doom-menu', pg, quiet=4, cap=60)
            t.C('MENU: the HMI main menu', rdiff(pm0, pmn, MENU_BOX, 0) < 200, 'diff %d px' % rdiff(pm0, pmn, MENU_BOX, 0))
        else:
            run_ = c.wait_line('DOOM running', 300, mk)
            f1 = c.wait_line('DOOM f=350 ', 300, mk)
            sup = c.lines('app doom:', mk, ('echo', 'kill'))
            a = e.shot('doom-a')
            c.wait_line('DOOM f=700 ', 120, mk)                   # 350 more frames presented
            b = e.shot('doom-b')
            t.C('Open: the supervisor starts doom (WAD found), the game loop runs (350 frames presented)', bool(up and run_ and f1) and any('started pid' in l for l in sup),
                ' | '.join(sup[:1] + [run_ or '', f1 or '']))
            t.C('Doom has the screen: the picture is not the HMI page, and it changes (the game renders)', pdiff(pg, a) > 50000 and nonblack(a) > 20000 and pdiff(a, b) > 2000,
                'vs page %d px, a->b %d px, nonblack %d' % (pdiff(pg, a), pdiff(a, b), nonblack(a)))
            p = c.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60)
            t.C('slot: running, focus 1, screen_owned 1, status "playing"', re.search(r'name="doom" [^\n]* state=1 [^\n]*focus=1 [^\n]*screen_owned=1 status="playing"', p),
                next((l for l in p.splitlines() if 'doom' in l), '')[:200])
            mk = c.console_mark()
            pre = e.shot('doom-prekey')
            c.key('BACK')                                         # ESCAPE: Doom's menu
            k = c.wait_line('DOOM key 2 down 1', 30, mk)
            c.wait_line('DOOM f=', 60, c.console_mark())           # frames presented after the key
            post = e.shot('doom-key')
            t.C('an iDrive key reaches the game (BACK -> Doom\'s menu) and the screen changes', bool(k) and pdiff(pre, post) > 2000, 'diff %d px' % pdiff(pre, post))
            mk = c.console_mark()
            c.key('BACK')                                         # close Doom's menu again
            c.wait_line('DOOM key 2 down 1', 30, mk)
            # ---- MENU: the HMI takes the screen back, Doom pauses ----
            mk = c.console_mark()
            c.key('MENU')
            lost = c.wait_line('DOOM focus lost', 30, mk)
            pmn = e.settle('doom-menu', post, quiet=4, cap=60)
            p = c.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60)
            t.C('MENU: the HMI main menu is back, Doom paused (screen_owned 0, status "paused")', bool(lost) and rdiff(pm0, pmn, MENU_BOX, 0) < 200
                and sel_row(pmn) == row0 and re.search(r'name="doom" [^\n]* state=1 [^\n]*screen_owned=0 status="paused"', p),
                'diff vs menu %d px, row %s | %s' % (rdiff(pm0, pmn, MENU_BOX, 0), sel_row(pmn), (lost or '')[:60]))
            # ---- Open again, then kill -9 while it is shown ----
            mk = c.console_mark()
            e.to_app('doom', 'again')
            c.key('enter')
            shown = c.wait_line('DOOM focus: our displayable shown', 60, mk)
            c.wait_line('DOOM f=', 60, c.console_mark())           # frames presented while shown again
            again = e.shot('doom-again')
            t.C('Open again: the same Doom is shown again (no second start)', bool(shown) and pdiff(pg, again) > 50000
                and not c.lines('DOOM UP pid=', mk), 'vs page %d px' % pdiff(pg, again))
            mk = c.console_mark()
            c.sh('kill -9 %s' % pid, 60)
            died = c.wait_line('app doom: DIED', 30, mk)
            t.C('kill -9 doom: the supervisor reports the death and shows the HMI\'s displayable again', bool(died) and 'HMI displayable shown again' in (died or ''),
                (died or '')[-120:])
            c.key('MENU')
            pk = e.settle('doom-killmenu', again, quiet=4, cap=60)
            c.rot(1)
            pr = e.settle('doom-killrot', pk)
            t.C('HMI usable after the kill: MENU + rotate', sel_row(pk) == row0 and sel_row(pr) == (row0 or 0) + 1,
                'row %s -> %s, diff vs menu %d px' % (sel_row(pk), sel_row(pr), rdiff(pm0, pk, MENU_BOX, 0)))
        st = c.status()
        text = c.console_since(st['ready_mark'] or 0)
        tt = c.sh('/usr/bin/pidin -p HmiMain', 60)
        t.C('HmiMain alive throughout, no watchdog reset', 'HmiMain' in tt and st['resets'] == 0 and 'Watchdog failure ' not in text and 'CIC-IOC-RESET' not in text,
            'resets %d' % st['resets'])
        t.save('doom-console.txt', '\n'.join(c.lines('DOOM') + c.lines('CICSUP')))
    return t.finish()
