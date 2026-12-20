"""The app platform with two apps (car/platform/README.md), without the phone, on the naa image: the example app installed next to naa
with app.sh (as `stage.py install-app` runs it over ssh) -> the supervisor declares it -> the one shim entry turns into a list -> the
example's page -> Open (the supervisor starts it, screen + keys to the app) -> its setting changed on the page -> kill -9 -> the
supervisor reports the death, the page shows it not running -> app.sh uninstall -> slot freed, the entry is naa's page again.
HmiMain alive and no reset throughout."""
import re
import time

from .harness import Test

ENTRY = 'enter w20 left w8 rot+2 w2 s:list enter w12 s:page'
B = '/mnt/hbuser/cicapps'
SHIMLOG = '/dev/shmem/cicapps-shim.log'


def run(t: Test) -> int:
    log = []
    with t.emu(app='naa') as e:
        c = e.ctl

        def run_(cmd, secs=120):
            out = c.sh(cmd, secs)
            log.append('$ ' + cmd + '\n' + out)
            return out

        def shim():
            return [l.strip() for l in run_('/bin/cat ' + SHIMLOG).replace('\r', '\n').splitlines() if l.startswith('SHIM ')]

        def probe():
            return run_(B + '/bin/cicprobe apps')

        def wait_probe(pred, secs=60):
            end = time.time() + secs
            p = probe()
            while not pred(p) and time.time() < end:
                time.sleep(2)
                p = probe()
            return p
        def renders(L):
            return [l for l in L if l.startswith('SHIM render')]

        def back_to_apps(n0):
            """after MENU: CD/Multimedia reopens the plugin's last page by itself, or the entry is navigated to; -> new shim lines"""
            e.nav('enter w20')
            if not renders(shim()[n0:]):
                e.nav(ENTRY)
            return shim()[n0:]

        def example_page(n0):
            """back to the example's page (state 30): from the list, top row then one down (the HMI keeps its cursor)"""
            L = back_to_apps(n0)
            r = renders(L)
            if not r or not r[-1].startswith('SHIM render app page') or 'SHIM Open Example 1' not in L:
                e.nav('rot-4 w1 rot+1 w1 enter w6')
            return shim()[n0:]
        p = wait_probe(lambda p: re.search(r'sup=[1-9]', p) and 'name="naa"' in p, 120)
        t.C('platform up: supervisor running, naa declared (slot 0)', re.search(r'sup=[1-9]', p) and 'slot 0 name="naa"' in p, p.splitlines()[0] if p else '')
        # ---- install the example app (PERSISTENT, /mnt/hbuser only) ----
        out = run_('ksh %s/bin/app.sh install example /etc/cicapps-extra/example; echo RC=$?' % B)
        p = wait_probe(lambda p: 'name="example"' in p, 20)
        t.C('app.sh install example: copied to apps/example (app.conf last), the supervisor declares it in slot 1 within seconds',
            'RC=0' in out and 'declared example: slot 1' in out and 'slot 1 name="example" title="Example"' in p,
            ' | '.join(l for l in out.splitlines() if l.startswith(('RUN', 'declared', 'ABORT', 'NOTE'))))
        out = run_('/mnt/EFS_RO/bin/ls %s/apps/example' % B)
        t.C('apps/example holds exactly the files of files.txt (app.conf, example)', sorted(out.split()) == ['app.conf', 'example'], ' '.join(out.split()))
        # ---- the entry is a list now ----
        n0 = len(shim())
        e.nav(ENTRY, 'two')
        L = shim()[n0:]
        e.shot('apps-1-list')
        t.C('two apps: page 10 is the list (row 1 = Open button "Android Auto", row 2 = "Example"; status, settings, hint hidden)',
            'SHIM Android Auto 0 row 0' in L and 'SHIM Example 1 row 1' in L and any(l.startswith('SHIM render page 2 apps 2') for l in L), ' | '.join(L))
        n0 += len(L)
        e.nav('rot+1 w1 enter w6')
        L = shim()[n0:]
        e.shot('apps-2-example-page')
        t.C('row 2 -> page 30 = the example\'s page: "Open Example", Status: not running, "Settings appear after Open"',
            'SHIM row 1 slot 1' in L and 'SHIM Open Example 1' in L and 'SHIM Status: not running 1' in L and 'SHIM Settings appear after Open 0' in L, ' | '.join(L))
        # ---- Open: the supervisor starts it, screen + keys go to the app ----
        mk = c.console_mark()
        c.key('enter')
        up = bool(c.wait_line('EXAMPLE UP pid=', 60, mk))
        time.sleep(4)
        c.key('right')
        time.sleep(3)
        ex = c.lines('EXAMPLE', mk)
        sup = c.lines('app example:', mk, ('echo', 'kill'))
        pid = next((l.split('pid=')[1].split()[0] for l in ex if ' UP pid=' in l), None)
        t.C('Open: supervisor starts the example (own process, its priority), the app gets the focus and the iDrive keys',
            up and any('started pid' in l for l in sup) and any('focus 1' in l for l in ex) and any(l.startswith('EXAMPLE key ') for l in ex),
            ' | '.join(sup[:1] + ex[:4]))
        p = probe()
        t.C('slot 1: running, status from the app ("Hello, 2 keys"), one setting declared', re.search(r'slot 1 name="example" title="Example" state=1 ', p)
            and 'status="Hello, 2 keys"' in p and 'settings=1' in p, next((l for l in p.splitlines() if 'slot 1' in l), ''))
        # ---- MENU, back to the example's page: change its setting ----
        c.key('MENU')
        time.sleep(5)
        n0 = len(shim())
        L = example_page(n0)
        t.C('the example\'s page while it runs: "Greeting: Hello", status from the app', 'SHIM Greeting: Hello 0' in L and 'SHIM Status: Hello, 2 keys 1' in L
            and any(l.startswith('SHIM render app page 1 alive 1') for l in L), ' | '.join(L))
        mk = c.console_mark()
        n0 = len(shim())
        for _ in range(4):                                        # focus walks Open -> Status -> setting 0
            e.nav('rot+1 w1 enter w3')
            if any(l.startswith('SHIM setting 0 ') for l in shim()[n0:]):
                break
        time.sleep(3)
        L = shim()[n0:]
        e.shot('apps-3-setting')
        ex = c.lines('EXAMPLE', mk)
        conf = run_('/bin/cat %s/apps/example/example.conf' % B)
        t.C('setting pressed: shim -> want, the app writes example.conf and publishes the value; the page shows "Greeting: Hi"',
            'SHIM setting 0 -> 1' in L and 'SHIM Greeting: Hi 0' in L and any('SET greeting = hi: example.conf written' in l for l in ex) and 'greeting = hi' in conf,
            ' | '.join(L[-4:] + ex[-1:]) + ' | ' + conf.strip())
        # ---- kill -9: the supervisor reports and restores ----
        c.key('MENU')
        time.sleep(4)
        mk = c.console_mark()
        run_('kill -9 %s; /mnt/EFS_RO/bin/sleep 3' % pid)
        sup = c.lines('app example:', mk, ('echo', 'kill'))
        p = probe()
        t.C('kill -9 example: supervisor reports DIED (no restore hooks declared), slot shows died, HmiMain untouched',
            any('DIED status=0x' in l and '0/0 restore hooks ok' in l for l in sup) and re.search(r'slot 1 name="example" title="Example" state=3 ', p),
            ' | '.join(sup))
        n0 = len(shim())
        L = example_page(n0)
        t.C('the example\'s page after the death: setting greyed with its last value, "Not running: Open starts it"',
            'SHIM Greeting: Hi 0' in L and 'SHIM Not running: Open starts it 1' in L and any(l.startswith('SHIM render app page 1 alive 0') for l in L), ' | '.join(L))
        # ---- uninstall: slot freed, the entry is naa's page again ----
        c.key('MENU')
        time.sleep(4)
        out = run_('ksh %s/bin/app.sh uninstall example; echo RC=$?' % B)
        p = wait_probe(lambda p: 'name="example"' not in p, 20)
        ls = run_('/mnt/EFS_RO/bin/ls %s/apps' % B)
        t.C('app.sh uninstall example: apps/example removed, slot 1 free, naa untouched', 'RC=0' in out and 'slot 1 free' in p and 'slot 0 name="naa"' in p
            and ls.split() == ['naa'], ' | '.join(l for l in out.splitlines() if l.startswith(('RUN', '==', 'ABORT'))))
        n0 = len(shim())
        L = back_to_apps(n0)
        if not (renders(L) and renders(L)[-1].startswith('SHIM render page 0 alive')):
            e.nav('BACK w6')                                      # the HMI reopened the (removed) example's page: back to page 10
            L = shim()[n0:]
        e.shot('apps-4-single')
        t.C('one app again: the entry opens naa\'s page directly ("Open Android Auto")', 'SHIM Open Android Auto 0' in L
            and any(l.startswith('SHIM render page 0 alive 0') for l in L), ' | '.join(L))
        tt = run_('/usr/bin/pidin -p HmiMain')
        st = c.status()
        t.C('HmiMain alive throughout, no reset', 'HmiMain' in tt and st['resets'] == 0, 'resets %d' % st['resets'])
        t.save('apps.txt', '\n'.join(log) + '\n----\n' + '\n'.join(c.lines('CICSUP') + c.lines('EXAMPLE')))
    return t.finish()
