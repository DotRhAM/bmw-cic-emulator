"""Native Android Auto, the platform's app `aa`: without the phone (aa-route, aa-conf, aa-ui) and with it (aa)."""
import os
import re
import shutil
import time

from .. import console
from ..features import aa as aa_feature
from ..screen import nonblack, pdiff, rdiff, sel_row
from .harness import Test

AA_FAIL = ('cicaalive not installed.', 'Error; resources released.', 'Timeout', 'CIC not responding', 'Cannot communicate',
           'not compatible', 'services missing', 'Unexpected', 'busy with another', 'refused', 'Could not')
AA_WAIT, AA_SETTLE, KEY_WAIT, MIN_PX, MIN_RAIL = 420, 10, 6.0, 5000, 300
D = '/mnt/hbuser/cicapps/apps/aa'                                # the app's directory (platform: apps/<name>)
ROUTE = D + '/naaroute'
SHIMLOG = '/dev/shmem/cicapps-shim.log'

ROUTE_RE = re.compile(r'ROUTE (\w[\w-]*) VP1 (src=\S+ cap=\S+ mode=\S+ vp=\S+ dim=\S+ std=\S+ bri=\S+ con=\S+ sat=\S+ dirty=\S+)')
# screen mode -> (sx sy sw sh dx dy dw dh), as naad (aap_paths.h AAP_GEOM_* + Native); full with the default full_margins
GEO = {'normal': (0, 0, 720, 360, 256, 0, 960, 480), 'centred': (0, 0, 720, 360, 160, 0, 960, 480), 'left': (0, 0, 720, 360, 0, 0, 960, 480),
       'right': (0, 0, 720, 360, 320, 0, 960, 480), 'stretched': (0, 0, 720, 360, 0, 0, 1280, 480), 'full': (0, 0, 720, 270, 0, 0, 1280, 480),
       'native': (0, 0, 720, 480, 377, 0, 718, 480)}


def cpu_s(txt: str, name: str):
    """total CPU seconds (utime + stime) of the process from `pidin -p NAME times`; None if not found.
    QNX 6.3 format: pid name sid start-date start-time utime stime cutime cstime"""
    tot = None
    for l in txt.splitlines():
        if name not in l:
            continue
        f = re.findall(r'(?<![:\d])(\d+\.\d+)', l)
        if len(f) >= 4:
            tot = (tot or 0) + float(f[-4]) + float(f[-3])
    return tot


def route_state(c, tag: str = 'status', binary: str = ROUTE):
    """`naaroute status` (read-only): the capture state of VP1 as a string, or None"""
    t = c.sh('%s status' % binary, 60)
    m = [x.group(2) for x in ROUTE_RE.finditer(t) if x.group(1) == tag]
    return m[-1] if m else None


def route_ours(mode: str = 'normal') -> str:
    """what `naaroute set` must have put on VP1 for a screen mode (default naa.conf: full route, WEAVE, B/C/S kept)"""
    return 'src=1 cap=1 mode=WEAVE vp=0,0,720,%d dim=720x576' % {'full': 270, 'native': 480}.get(mode, 360)


def conf_file(t: Test, lines: list[str]) -> str:
    path = os.path.join(t.out, 'aa-test.conf')
    t.save('aa-test.conf', '\n'.join(lines) + '\n')
    return path


# ---------------------------------------------------------------- aa-route
def run_route(t: Test) -> int:
    """the route module without the phone: guest commands only (naaroute / vctl), HmiMain is up"""
    if t.skip('aa', 'the whole aa-route group'):
        return t.finish()
    log = []

    def run(c, cmd):
        out = c.sh(cmd, 60)
        log.append('$ ' + cmd + '\n' + out)
        return out
    with t.emu(enable_apps=True) as e:
        c = e.ctl
        s0 = route_state(c)
        t.C('status: capture state readable (dev-videoctrl found, firmware check passed)', s0 and 'dirty=0x0' in s0, s0)
        out = run(c, ROUTE + ' check; echo RC=$?')
        t.C("check: the car's dev-videoctrl accepted by its code signature", 'RC=0' in out and 'firmware ok: car dev-videoctrl' in out, out.strip().splitlines()[0] if out.strip() else '')
        out = run(c, ROUTE + ' set; echo RC=$?')
        s2 = route_state(c)
        t.C('set: AA route on VP1 (Root order: source, input size, viewport, deinterlace, capture, update)', 'RC=0' in out and s2 and s2.startswith(route_ours('normal')), s2)
        out = run(c, ROUTE + ' restore; echo RC=$?')
        s3 = route_state(c)
        t.C('restore: capture state identical to before', 'RC=0' in out and s3 == s0, s3)
        out = run(c, ROUTE + ' restore; echo RC=$?')
        t.C('restore without a record does nothing', 'nothing recorded' in out and route_state(c) == s0)
        # the HMI (Root) builds its own connection on the capture while AA holds it: rear-view camera = VP1 input 0, PAL crop
        run(c, ROUTE + ' set')
        run(c, '/usr/bin/vctl 1 src 0 vp 0,0,720,576 cap 1')
        out = run(c, ROUTE + ' restore; echo RC=$?')
        s4 = route_state(c)
        t.C('HMI took the capture during AA: restore leaves the HMI connection, puts back only the deinterlace mode',
            'RC=0' in out and s4 and s4.startswith('src=0 cap=1 mode=BOB vp=0,0,720,576'), s4)
        out = run(c, ROUTE + ' set; echo RC=$?')
        t.C('set while the HMI uses the capture: refused, nothing changed', 'RC=5' in out and route_state(c) == s4 and 'restore: nothing recorded' in run(c, ROUTE + ' restore'))
        run(c, '/usr/bin/vctl 1 cap 0')                           # the HMI ends its connection
        s5 = route_state(c)
        t.C('afterwards the capture is as before', s5 == s0, s5)
        # another client changes one of our fields while AA holds the capture
        out = run(c, '%s set; /usr/bin/vctl 1 mode 2; %s restore; echo RC=$?' % (ROUTE, ROUTE))
        s6 = route_state(c)
        t.C('a field the HMI changed after set is left as is (deinterlace changed by another client)', 'RC=0' in out and 'mode=ODD' in (s6 or ''), s6)
        run(c, '/usr/bin/vctl 1 mode 0')
        out = run(c, 'echo route=di > %s/route.conf; %s set; echo RC=$?' % (D, ROUTE))
        s7 = route_state(c)
        run(c, '%s restore; rm %s/route.conf' % (ROUTE, D))
        s8 = route_state(c)
        t.C('route=di (deinterlace only, for a DSP connection the HMI made itself): only the mode changes, restored after',
            'RC=0' in out and s7 == s0.replace('mode=BOB', 'mode=WEAVE') and s8 == s0, '%s / %s' % (s7, s8))
        tt = run(c, '/usr/bin/pidin -p naaroute; /usr/bin/pidin -p HmiMain')
        t.C('HmiMain alive, no naaroute left running', 'HmiMain' in tt and 'naaroute ' not in tt.replace('-p naaroute', ''))
        t.save('aa-route.txt', '\n'.join(log))
    return t.finish()


# ---------------------------------------------------------------- the rear-view camera (part of aa-conf)
CAM = (900, 0, 380, 480)                                          # where the played camera picture is: nowhere AA or the give-back would put it
CLEAR = '/usr/bin/sloginfo -c > /dev/null'                       # the system log: every client's layermanager calls
CAM_ON = '/usr/bin/vctl 1 src 0 vp 0,0,720,576 cap 1; %s; /usr/bin/vctl show %d,%d,%d,%d' % ((CLEAR,) + CAM)
CAM_OFF = '/usr/bin/vctl 1 cap 0'


def _camera(t: Test, e, run, ovl, pid):
    """AA is shown (screen = normal, more than REASSERT_MS ago).  vctl does what Root and HmiMain do for the camera: VP1 input 0, capture
    on, displayable 28 placed and shown.  The system log has every client's layermanager calls; `ovl` tells place and visibility."""
    c, aa = e.ctl, (256, 0, 960, 480)

    def calls() -> int:
        return run('/usr/bin/sloginfo').count('naad: lmgr')

    def placed(want, secs=60) -> bool:                            # asked from the unit: a log line can be mixed with another program's
        end = time.time() + secs
        while time.time() < end:
            if ovl() == want:
                return True
            time.sleep(1)
        return False

    def video(mk):
        return [l.split(' ', 2)[-1] for l in c.lines('NAAD', mk) if ' video: ' in l or ' route ' in l or ' KEY ' in l]

    run(CLEAR)
    time.sleep(5)
    t.C('the picture has been on for a while: naad shows nothing again, the HMI would win', calls() == 0 and ovl() == aa, str(ovl()))

    def takeover(what):
        mk = c.console_mark()
        run(CAM_ON)
        time.sleep(3)
        c.key('right')
        time.sleep(3)
        v, st, o, n = video(mk), route_state(c), ovl(), calls()
        left = run('/usr/bin/pidin -p cicaalive; /bin/ls /dev/shmem')
        t.C('camera %s: cicaalive stopped, route given up, camera untouched (capture, place, visible set), no key to the phone' % what,
            left.count('cicaalive') == left.count('-p cicaalive') and 'naaroute.state' not in left and st
            and st.startswith('src=0 cap=1 mode=BOB vp=0,0,720,576') and o == CAM and not any('KEY ' in l for l in v), '%s | %s | %s' % (o, st, ' | '.join(v)))
        t.C('camera %s: no layermanager call by naad since' % what, n == 0, '%d calls' % n)

    def back(what):
        mk = c.console_mark()
        run(CAM_OFF)
        up = placed(aa)
        t.C('camera off%s: the AA picture comes back by itself (route set, place, show)' % what,
            up and (route_state(c) or '').startswith(route_ours('normal')), '%s | %s' % (ovl(), ' | '.join(video(mk))))

    takeover('while AA is shown')
    back('')
    run(CAM_OFF.replace('cap 0', 'src 0 cap 1'))                   # once more, then again right after the picture is back
    time.sleep(2)
    run(CAM_OFF)
    placed(aa)
    takeover('right after the picture is back')
    mk = c.console_mark()
    run(CLEAR)
    c.key('MENU')
    lost = c.wait_line('focus lost', 30, mk)
    time.sleep(4)
    n, st, v = calls(), route_state(c) or '', video(mk)
    t.C('focus lost with the camera up: naad shows and moves nothing', lost and n == 0 and st.startswith('src=0 cap=1') and not any('place ' in l for l in v), '%d calls | %s' % (n, v))
    mk = c.console_mark()
    run(CAM_OFF)
    t.C('camera off without the focus: only the place of the video displayable is put back, no picture',
        c.wait_line('video: place 0,0 1280x480', 30, mk) and not any('route set' in l for l in video(mk)), ' | '.join(video(mk)))
    mk = c.console_mark()
    e.to_app('aa')
    if not c.wait_line('focus gained', 5, mk):
        e.nav('rot-8 w1 enter')
    shown = placed(aa)
    # naad stopped first (signal 23 = SIGSTOP), so that it dies still owning the screen, with the camera already up
    mk = c.console_mark()
    run('kill -23 %s; %s; kill -9 %s' % (pid, CAM_ON, pid))
    died = c.wait_line('app aa: DIED', 60, mk)
    time.sleep(1)
    o, st, log = ovl(), route_state(c) or '', run('/usr/bin/sloginfo')
    who = sorted(set(re.findall(r'(\w+): lmgr', log)))
    t.C('naad killed with the camera up: both restore hooks ran, neither they nor the supervisor covered or moved the camera',
        shown and died and '2/2 restore hooks ok' in died and "the screen is the HMI's" in died and o == CAM and st.startswith('src=0 cap=1 mode=BOB')
        and not {'naad', 'cicsup'} & set(who), '%s | %s | layermanager calls by %s | %s' % (o, st, who, died))
    run(CAM_OFF)


# ---------------------------------------------------------------- aa-conf
def run_conf(t: Test) -> int:
    """the settings file (car/apps/aa/naa.conf) end to end, without the phone (libcicaa starts, logs, and waits for a USB phone).
    Run 1: naa.conf staged by `cic run --aa-conf` (screen native, logging on, audio usb, an invalid deinterlace, an unknown key, a keymap
    with one bad pair), Open from the HMI.  Run 2: naa.conf changed in the guest (invalid screen -> normal, logging off), the daemon
    stopped, Open again: the new values take effect.  Then the rear-view camera (played by vctl) takes the video capture while AA is
    shown, twice, once with the focus lost meanwhile, and once while naad is killed."""
    if t.skip('aa', 'the whole aa-conf group'):
        return t.finish()
    extra = ['dsp_patch = on', 'screen = native', 'logging = on', 'audio = usb', 'deinterlace = sideways', 'colour = red', 'keymap = 12:62, 15:9999']
    log = []

    with t.emu(enable_apps=True, aa_conf=conf_file(t, extra)) as e:
        c = e.ctl

        def run(cmd, secs=60):
            out = c.sh(cmd, secs)
            log.append('$ ' + cmd + '\n' + out)
            return out

        def ovl():
            m = re.search(r'OVL ctrl=0x[0-9a-f]+ stat=0x[0-9a-f]+ dst=(\d+),(\d+) size=(\d+),(\d+)', run('/usr/bin/vctl ovl'))
            return tuple(int(x) for x in m.groups()) if m else None

        def wait_up(mark, secs=90):
            return bool(c.wait_line(' UP pid=', secs, mark))
        for _ in range(3):                                        # again when another program's console output got mixed in
            out = run('/bin/cat %s/naa.conf' % D)
            if out.rstrip().endswith(extra[-1]):
                break
        t.C('cic staged naa.conf = the image default (commented) + the host lines at the end',
            '# naa.conf -- settings of native Android Auto' in out and out.rstrip().splitlines()[-1].strip() == extra[-1] and 'screen = native' in out,
            '%d lines, last: %s' % (len(out.splitlines()), out.rstrip().splitlines()[-1] if out.strip() else ''))
        # ---- run 1: Open ----
        e.to_app('aa')
        pg = e.shot('aaconf-page')
        mk = c.console_mark()
        c.key('enter')
        up = wait_up(mk)
        time.sleep(12)                                            # libcicaa: starts, logs, waits for a phone on USB
        L = c.lines('NAAD', mk)
        conf = [l for l in L if ' CONF ' in l]
        log.append('\n'.join(L))
        summ = next((l for l in conf if 'CONF screen=' in l), '')
        t.C('Open: naad started and read naa.conf (screen native, logging on, deinterlace default weave)',
            up and 'screen=native' in summ and 'logging=on' in summ and 'deinterlace=weave' in summ and 'keymap=2:4,8:23,9:19,10:20,11:21,12:62' in summ, summ)
        t.C('invalid value / unknown key / bad keymap pair: one log line each, default used, nothing stops',
            any("deinterlace = 'sideways' is not valid" in l and 'default weave' in l for l in conf) and any("unknown key 'colour'" in l for l in conf)
            and any("keymap pair '15:9999'" in l for l in conf) and any('session start' in l for l in L),
            ' | '.join(l.split(' CONF ', 1)[1] for l in conf if 'line' in l))
        out = run('/bin/ls %s; /bin/cat %s/full_video.txt %s/route.conf %s/gps.txt' % (D, D, D, D))
        t.C('flag files from naa.conf: full_video.txt "82 0 140 topleft", route.conf viewport 0,0,720,480 weave, logs.on, gps.txt off, no aaaudio.on',
            '82 0 140 topleft' in out and 'viewport=0,0,720,480' in out and 'deinterlace=weave' in out and 'route=full' in out and 'logs.on' in out
            and 'aaaudio.on' not in out and '\noff' in out.replace('\r', ''), ' '.join(out.split()))
        t.C('audio = usb: accepted, logged as not available in native AA yet, Bluetooth used',
            any('USB audio is not available in native AA yet' in l for l in conf) and 'audio=bt(usb requested)' in summ)
        o = ovl()
        t.C('screen = native: the video layer is placed through the layermanager (vctl ovl: dst 377,0 size 718x480)', o == (377, 0, 718, 480), str(o))
        out = run('/bin/cat %s/logs/cicaa.log; echo ===; /bin/cat %s/logs/naad.log' % (D, D), 120)
        t.C('logging = on: logs/cicaa.log (libcicaa) and logs/naad.log (naad, incl. the CONF lines) written', '=== libcicaa' in out and 'CONF screen=native' in out, '%d bytes' % len(out))
        mk2 = c.console_mark()
        c.key('right')
        time.sleep(4)
        kl = [l for l in c.lines('NAAD', mk2) if ' KEY ' in l]
        t.C('keymap from naa.conf: pad right (CIC 12) -> android 62', any('KEY 12 -> android 62' in l for l in kl), ' | '.join(kl))
        out = run(ROUTE + ' set; echo RC=$?')
        s1 = route_state(c)
        run(ROUTE + ' restore')
        t.C('the route module takes the crop from the generated route.conf (native: vp 0,0,720,480, WEAVE)', 'RC=0' in out and s1 and s1.startswith(route_ours('native')), s1)
        # ---- run 2: naa.conf edited on the unit, daemon stopped, Open again ----
        c.key('MENU')
        time.sleep(6)
        pid = next((l.split('pid=')[1].split()[0] for l in L if ' UP pid=' in l), None)
        run("echo 'screen = huge' > %s/naa.conf; echo 'dsp_patch = on' >> %s/naa.conf; echo 'logging = off' >> %s/naa.conf; kill %s; /bin/sleep 3; /bin/rm -f %s/logs/cicaa.log %s/logs/naad.log"
            % (D, D, D, pid, D, D))
        mk = c.console_mark()                                     # (the HMI may reopen the AA page itself on the way back: Open from there)
        e.to_app('aa')
        if not any(' UP pid=' in l for l in c.lines('NAAD', mk)):
            c.key('enter')
        up = wait_up(mk)
        time.sleep(12)
        L = c.lines('NAAD', mk)
        conf = [l for l in L if ' CONF ' in l]
        log.append('\n'.join(L))
        summ = next((l for l in conf if 'CONF screen=' in l), '')
        t.C('changed naa.conf takes effect at the next start: invalid screen -> default normal (logged), logging off',
            up and pid and not any(' UP pid=%s ' % pid in l for l in L) and any("screen = 'huge' is not valid" in l and 'default normal' in l for l in conf)
            and 'screen=normal' in summ and 'logging=off' in summ, summ)
        o = ovl()
        out = run('/bin/ls %s %s/logs' % (D, D))
        t.C('screen = normal: video layer at (dst 256,0 size 960x480); full_video.txt removed; logging off: no logs.on, no new cicaa.log / naad.log',
            o == (256, 0, 960, 480) and 'full_video.txt' not in out and 'logs.on' not in out and 'cicaa.log' not in out and 'naad.log' not in out
            and any('session start' in l for l in L), '%s | %s' % (o, ' '.join(out.split())))
        _camera(t, e, run, ovl, next((l.split('pid=')[1].split()[0] for l in L if ' UP pid=' in l), None))
        tt = run('/usr/bin/pidin -p HmiMain')
        t.C('HmiMain alive throughout (no reset)', 'HmiMain' in tt and c.status()['resets'] == 0)
        t.save('aa-conf.txt', '\n'.join(log))
    return t.finish()


# ---------------------------------------------------------------- aa-ui
def run_ui(t: Test) -> int:
    """the settings on the HMI's Android Auto page, without the phone.  Before the first Open: the settings published by the supervisor
    (naad --settings) from naa.conf, changeable: Driver side pressed -> the supervisor stores it (naad --set), nothing starts.  Open ->
    naad declares its settings in shared memory and uses the stored value.  Screen and Logging changed with iDrive keys on the page ->
    naad rewrites naa.conf (only those values; comments and the other lines kept), applies them and the page shows the new values.
    naad killed -> page keeps the values; Open -> the new naad reads the file and the page shows the stored values.  HmiMain alive, no reset."""
    if t.skip('aa', 'the whole aa-ui group'):
        return t.finish()
    log = []
    with t.emu(enable_apps=True) as e:
        c = e.ctl

        def run(cmd, secs=120):
            out = c.sh(cmd, secs)
            log.append('$ ' + cmd + '\n' + out)
            return out

        def shim():
            return [l.strip() for l in run('/bin/cat ' + SHIMLOG).replace('\r', '\n').splitlines() if l.startswith('SHIM ')]

        def page_since(n0):
            L = shim()
            return L, L[n0:]

        def to_page(n0):                                          # MENU was pressed: back to the AA page (the HMI may reopen it by itself)
            e.to_app('aa')
            return page_since(n0)

        def press_slot(i, n0):                                    # focus walks Open -> Status -> slots; press until slot i reports
            for _ in range(3):
                e.nav('rot+1 w1 enter w3')
                L = shim()
                if any(l.startswith('SHIM setting %d ' % i) for l in L[n0:]):
                    return L
            return shim()
        def rendered(L, n, alive):
            return any(re.match(r'SHIM render (app )?page %d alive %d' % (n, alive), l) for l in L)
        mk0 = c.console_mark()
        e.to_app('aa')
        e.shot('aaui-0-before-open')
        L = shim()
        t.C('before the first Open: the settings from naa.conf are on the page (Normal / Off / Off / Left / patch Off), "Not running: Open starts it"',
            rendered(L, 5, 0) and all(x in L for x in ('SHIM Screen: Normal 0', 'SHIM Logging: Off 1', 'SHIM Autoconnect: Off 2', 'SHIM Driver side: Left 3', 'SHIM Video chip patch: Off 4'))
            and 'SHIM Not running: Open starts it 5' in L and not any('Settings appear after Open' in l for l in L), ' | '.join(L[-8:]))
        # ---- a change before any Open: the supervisor stores it through naad --set; nothing starts ----
        n0 = len(L)
        mk = c.console_mark()
        e.nav('rot+5 w1 enter w6')                                # focus Open -> Status -> Screen -> Logging -> Autoconnect -> Driver side
        c.wait_line("app aa: settings 'naad --set driver=1'", 60, mk)
        L = shim()
        e.shot('aaui-0b-set-before-open')
        conf = run('/bin/cat %s/naa.conf' % D).replace('\r', '')
        sup = c.lines('app aa:', mk, ('echo', 'kill'))
        nl = c.lines('NAAD', mk)
        t.C('Driver side pressed before any Open: page shows Right at once; the supervisor ran naad --set (naa.conf driver = right)',
            'SHIM setting 3 -> 1' in L[n0:] and 'SHIM Driver side: Right 3' in L[n0:] and any("settings 'naad --set driver=1' -> 0" in l for l in sup)
            and '\ndriver = right' in conf and any('SET driver = right: naa.conf written (naad not running' in l for l in nl), ' | '.join(sup[-2:] + nl[-1:]))
        ps = run('/usr/bin/pidin -p naad')
        t.C('nothing started for it: no naad process, no session, no route activity since boot',
            not any(' UP pid=' in l or 'session start' in l or 'route set' in l for l in c.lines('NAAD', mk0)) and 'naad ' not in ps.replace('-p naad', ''),
            ps.strip()[-80:])
        e.nav('rot-5 w1')                                         # back to Open
        # ---- Open: naad starts, declares, publishes from naa.conf (with the stored choice) ----
        mk = c.console_mark()
        c.key('enter')
        up = bool(c.wait_line(' UP pid=', 90, mk))
        c.wait_line('session ', 30, mk)
        Ln = c.lines('NAAD', mk)
        pid = next((l.split('pid=')[1].split()[0] for l in Ln if ' UP pid=' in l), None)
        t.C('Open: naad uses the value stored before the Open (CONF driver=right)', up and any('CONF screen=' in l and 'driver=right' in l for l in Ln),
            next((l for l in Ln if 'CONF screen=' in l), '')[:160])
        c.key('MENU')
        c.wait_line('focus lost', 30, mk)
        n0 = len(L)
        L, new = to_page(n0)
        e.shot('aaui-1-declared')
        t.C('Open: naad declared its settings in shared memory; the page shows them from naa.conf (Normal / Off / Off / Right)',
            up and any('SETTINGS declared 5' in l for l in Ln) and rendered(new, 5, 1)
            and all(x in new for x in ('SHIM Screen: Normal 0', 'SHIM Logging: Off 1', 'SHIM Autoconnect: Off 2', 'SHIM Driver side: Right 3')), ' | '.join(new))
        t.C('video chip patch off: the video DSP is not restarted, no cicaalive, and the page says why there is no picture',
            any('no picture: video patch is off' in l for l in new) and not c.lines('DSP reboot') and not any('cicaalive pid' in l for l in Ln),
            ' | '.join(l for l in new if 'Status' in l))
        # ---- change Screen and Logging with the iDrive on the page ----
        mk = c.console_mark()
        n0 = len(L)
        L = press_slot(0, n0)
        n1 = len(L)
        L = press_slot(1, n1)
        time.sleep(3)
        e.shot('aaui-2-changed')
        new = L[n0:]
        Ln = c.lines('NAAD', mk)
        log.append('\n'.join(Ln))
        t.C('page: Screen Normal -> Centred, Logging Off -> On (shown at once after each press)',
            'SHIM setting 0 -> 1' in new and 'SHIM setting 1 -> 1' in new and 'SHIM Screen: Centred 0' in new and 'SHIM Logging: On 1' in new, ' | '.join(new))
        summ = [l for l in Ln if 'CONF screen=' in l]
        t.C('naad: naa.conf written for both, applied now (no session runs): CONF screen=centred logging=on',
            any('SET screen = centred: naa.conf written (now)' in l for l in Ln) and any('SET logging = on: naa.conf written (now)' in l for l in Ln)
            and summ and 'screen=centred' in summ[-1] and 'logging=on' in summ[-1], ' | '.join(l for l in Ln if ' SET ' in l or 'CONF screen=' in l))
        with open(aa_feature.DEFAULT) as f:
            dflt = f.read()
        dl = dflt.strip('\n').split('\n')
        for _ in range(2):                                        # the cat shares the serial console with naad/shim log output: read
            c.wait_quiet(4)                                       # when it is quiet, and once more if a log line got mixed in
            cl = run('/bin/cat %s/naa.conf' % D).replace('\r', '').strip('\n').split('\n')
            if len(cl) == len(dl):
                break
        diff = [(x, y) for x, y in zip(dl, cl) if x != y]
        t.C('naa.conf on the unit: screen = centred, logging = on, driver = right; every other line (comments included) byte-identical',
            len(cl) == len(dl) and sorted(diff) == sorted([('screen = normal', 'screen = centred'), ('logging = off', 'logging = on'), ('driver = left', 'driver = right')]), '%d/%d lines, diff %s' % (len(cl), len(dl), diff))
        out = run('/bin/ls %s %s/logs' % (D, D))
        t.C('derived files: logs.on + logs/naad.log written at once, no naa.conf.tmp left', 'logs.on' in out and 'naad.log' in out and 'naa.conf.tmp' not in out, ' '.join(out.split()))
        # ---- the page after leaving and coming back: naad's published state ----
        c.key('MENU')
        time.sleep(6)
        n0 = len(L)
        L, new = to_page(n0)
        e.shot('aaui-3-reentered')
        t.C('page re-entered: shows naad\'s published values (Centred, On), no "next connection" star',
            'SHIM Screen: Centred 0' in new and 'SHIM Logging: On 1' in new and not any(' *' in l for l in new), ' | '.join(new))
        # ---- naad killed: page greyed; Open: the new naad reads the stored values ----
        c.key('MENU')
        time.sleep(4)
        s_before = route_state(c)
        mk = c.console_mark()
        run('kill -9 %s; /bin/sleep 3' % pid)
        sup = c.lines('app aa:', mk, ('echo', 'kill'))
        log.append('\n'.join(sup))
        t.C("supervisor: naad DIED -> the app's restore hooks ran ('naaroute restore', 'naad --restore'), screen given back, capture state unchanged",
            any('DIED status=0x' in l and '2/2 restore hooks ok' in l for l in sup) and any("hook 'naaroute restore' -> 0" in l for l in sup)
            and any("hook 'naad --restore' -> 0" in l for l in sup) and route_state(c) == s_before, ' | '.join(sup))
        n0 = len(L)
        L, new = to_page(n0)
        e.shot('aaui-4-notrunning')
        t.C('naad dead: the page keeps the last values (changeable through the supervisor) with "Not running: Open starts it"',
            rendered(new, 5, 0) and 'SHIM Not running: Open starts it 5' in new and 'SHIM Screen: Centred 0' in new, ' | '.join(new))
        e.nav('rot-8')                                            # the HMI keeps the cursor on the (now disabled) row: back up to Open
        mk = c.console_mark()
        c.key('enter')
        up = bool(c.wait_line(' UP pid=', 90, mk))
        time.sleep(8)
        Ln = c.lines('NAAD', mk)
        summ = [l for l in Ln if 'CONF screen=' in l]
        c.key('MENU')
        time.sleep(6)
        n0 = len(L)
        L, new = to_page(n0)
        e.shot('aaui-5-restarted')
        t.C('Open after the death: new naad reads naa.conf (screen=centred logging=on) and the page shows it live again',
            up and summ and 'screen=centred' in summ[0] and 'logging=on' in summ[0] and rendered(new, 5, 1)
            and 'SHIM Screen: Centred 0' in new, (summ[0] if summ else '') + ' | ' + ' | '.join(new))
        tt = run('/usr/bin/pidin -p HmiMain')
        t.C('HmiMain alive throughout, no watchdog reset', 'HmiMain' in tt and c.status()['resets'] == 0, str(c.status()['reboots']))
        t.save('aa-ui.txt', '\n'.join(log))
    return t.finish()


# ---------------------------------------------------------------- phone tests
def _match(ppm, ovl, geo, step=6):
    return aa_feature.ovl_match(ppm, ovl, geo, step, weave=True)


def run_aa(t: Test) -> int:
    """native AA with the phone: open AA from the HMI -> phone picture in the CIC window; rotate / press / pad / BACK reach the phone; MENU
    -> HMI menu and keys go to the HMI; reopen -> AA back; kill the daemon -> HMI usable; HmiMain alive; Connect -> first frame; CPU of naad"""
    if t.skip('aa', 'the whole aa group'):
        return t.finish()
    from ..config import cfg
    quiet = os.environ.get('NAA_QUIET') == '1'                    # NAA_QUIET=1: the CPU/latency numbers are taken with no other QEMU running
    if not aa_feature.wait_phone(cfg.aa.phone_port):
        console.bad('PHONE-BUSY')
        return 3
    conf = conf_file(t, ['logging = on', 'dsp_patch = on'])
    mode = aa_feature.value(aa_feature.lines_for(conf), 'screen', 'normal')
    geo = GEO[mode]
    dx, dw = geo[4], geo[6]
    box = (dx, 0, dx + dw, 480)
    rail = {'full': (0, 120, 128, 480), 'native': (377, 0, 457, 480)}.get(mode, (dx, 120, dx + 72 * dw // 720, 480))
    t.result['mode'] = mode
    with t.emu(enable_apps=True, aa_conf=conf, slots=1 if quiet else None, phone=True) as e:
        c = e.ctl
        aa = c.status()['aa']

        def times():
            return c.sh('/usr/bin/pidin -p naad times; /usr/bin/pidin -p HmiMain times', 60)

        def wait_pic(name, t0, cap):
            """poll screendumps until the AA picture (decoded phone frame through the car chain) is in the window"""
            while time.time() - t0 < cap:
                time.sleep(0.3)
                p = c.shot(name + '_t')
                if p and _match(p, aa['overlay'], geo, 16) > 0.6:
                    tt = time.time()
                    return tt, shutil.copy(p, p.replace(name + '_t', name))
                try:
                    rl = open(aa['relay_log']).read()
                except OSError:
                    rl = ''
                if 'phone->guest 0 B' in rl or 'phone connect failed' in rl:
                    console.bad('PHONE-NOT-ANSWERING: on the phone: reconnect USB, Android Auto settings -> menu -> Stop/Start head unit server; '
                          'on the Mac: adb forward tcp:5277 tcp:5277')
                    return None, None
            return None, None

        def keyshot(name, ref, act, wait):
            act()
            time.sleep(wait)
            p = c.shot('aa-' + name)
            return p, (rdiff(ref, p, box) if ref and p else -1), (rdiff(ref, p, rail) if ref and p else -1)
        pm0 = e.shot('menu')
        row0 = sel_row(pm0)
        t.C('HMI menu drawn', nonblack(pm0) > 50000 and row0 is not None, 'row %s' % row0)
        s0 = t.result['capture_before'] = route_state(c)
        e.to_app('aa')
        pg = e.shot('aa-page')
        # ---- Open -> picture in the window ----
        t_conn = time.time()
        mk = c.console_mark()
        c.key('enter')
        t_win, p0 = wait_pic('aa-first', t_conn, AA_WAIT)
        t_ss, t_rx, t_dec = (aa_feature.log_time(aa['relay_log'], 'session start'), aa_feature.log_time(aa['vlog'], 'first frame received'),
                             aa_feature.log_time(aa['vlog'], 'first frame decoded'))
        lat = t.result['latency_s'] = {k: (round(v - t_conn, 2) if v else None) for k, v in
                                       (('phone_session_start', t_ss), ('first_frame_received', t_rx), ('first_frame_decoded', t_dec), ('picture_in_window', t_win))}
        console.say('INFO latency after Open: %s' % lat)
        t.C('Open: daemon up (own process), session, phone picture in the CIC window', t_win is not None and c.lines('NAAD', mk, ('echo', 'kill')) and c.lines('app aa: started pid', mk, ('echo', 'kill')),
            'match %.2f | %s' % (_match(p0, aa['overlay'], geo) if p0 else 0, ' | '.join(c.lines('NAAD', mk)[:4])))
        if t_win is None:
            return t.finish()
        so = t.result['capture_aa'] = route_state(c)
        t.C('Open: route module set the AA route (videoctrl: DSP source, crop, WEAVE, capture on; firmware check passed)',
            so and so.startswith(route_ours(mode)) and any('route set -> 0' in l for l in c.lines('NAAD', mk)),
            'before %s | AA %s | %s' % (s0, so, ' | '.join(l for l in c.lines('NAAD', mk) if 'route' in l)[:200]))
        time.sleep(AA_SETTLE)
        # ---- CPU over a 30 s streaming window (guest time) ----
        c0 = times()
        time.sleep(30)
        c1 = times()
        dn = (cpu_s(c1, 'naad') or 0) - (cpu_s(c0, 'naad') or 0)
        dh = (cpu_s(c1, 'HmiMain') or 0) - (cpu_s(c0, 'HmiMain') or 0)
        t.result['cpu_30s'] = {'naad_s': round(dn, 2), 'HmiMain_s': round(dh, 2)}
        t.save('aa-cpu.txt', c0 + '\n----\n' + c1)
        console.say('INFO guest CPU in 30 s of streaming: naad %.2f s, HmiMain %.2f s' % (dn, dh))
        # ---- iDrive -> phone ----
        pa = e.shot('aa-pre')
        mk = c.console_mark()
        steps = [('rotl', lambda: c.rot(-1)), ('rotr', lambda: c.rot(1)), ('press', lambda: c.key('enter')),
                 ('padright', lambda: c.key('right')), ('paddown', lambda: c.key('down')), ('back', lambda: c.key('BACK'))]
        prev, d = pa, {}
        for name, act in steps:
            p, dd, dr = keyshot(name, prev, act, KEY_WAIT)
            d[name] = (dd, dr)
            prev = p
        t.result['aa_diffs'] = d
        kl = [l for l in c.lines('NAAD', mk, ('echo', 'kill')) if ' KEY ' in l]
        t.save('aa-keys.txt', '\n'.join(kl))
        t.C('rotate ccw/cw reaches the phone (rail changes in the window)', d['rotl'][1] > MIN_RAIL and d['rotr'][1] > MIN_RAIL and any('rotary -1' in l for l in kl) and any('rotary +1' in l for l in kl),
            'rail ccw %d px, cw %d px' % (d['rotl'][1], d['rotr'][1]))
        t.C('press reaches the phone (picture changes)', d['press'][0] > MIN_PX and any('android 23 down' in l for l in kl), 'diff %d px' % d['press'][0])
        t.C('pad and BACK delivered to the phone (libcicaa input: DPAD_RIGHT 22, DPAD_DOWN 20, BACK 4)',
            all(any('android %d down' % k in l for l in kl) and any('android %d up' % k in l for l in kl) for k in (22, 20, 4)),
            'pad right %d px, pad down %d px, BACK %d px (window); %s' % (d['padright'][0], d['paddown'][0], d['back'][0], ' | '.join(kl[-6:])))
        pb = e.shot('aa-afterback')
        mb = _match(pb, aa['overlay'], geo)
        t.C('short BACK stays in AA (picture still shown)', mb > 0.6, 'match %.2f' % mb)
        # ---- MENU: HMI takes screen and keys ----
        mk = c.console_mark()
        c.key('MENU')
        pmn = e.settle('aa-menu', pb, quiet=4, cap=60)
        dmn = rdiff(pm0, pmn, (0, 60, 840, 480), 0)
        t.C('MENU: CIC main menu, AA hidden', dmn < 200 and sel_row(pmn) == row0 and any('focus lost' in l for l in c.lines('NAAD', mk)), 'diff vs menu before AA %d px, row %s' % (dmn, sel_row(pmn)))
        sm = route_state(c)
        t.C('MENU: route restored (capture state identical to before Open)', sm == s0 and any('route restore -> 0' in l for l in c.lines('NAAD', mk)), 'before %s | after MENU %s' % (s0, sm))
        k0 = len([l for l in c.lines('NAAD') if ' KEY ' in l])
        c.rot(1)
        pr = e.settle('aa-menu-rot', pmn)
        r1 = sel_row(pr)
        k1 = len([l for l in c.lines('NAAD') if ' KEY ' in l])
        t.C('at the menu: rotate moves the menu one row, the phone gets nothing', r1 == (row0 or 0) + 1 and k1 == k0, 'row %s -> %s, AA keys +%d' % (row0, r1, k1 - k0))
        c.rot(-1)
        time.sleep(3)
        # ---- reopen ----
        e.to_app('aa', 'nav2')
        t_re = time.time()
        c.key('enter')
        t_rw, _ = wait_pic('aa-reopen', t_re, 60)
        t.result['reopen_s'] = round(t_rw - t_re, 2) if t_rw else None
        t.C('reopen: AA picture back (same daemon, same session)', t_rw is not None and len(c.lines('app aa: started pid', 0, ('echo', 'kill'))) == 1, 'picture after %s s' % t.result['reopen_s'])
        sr = route_state(c)
        t.C('reopen: AA route set again', sr and sr.startswith(route_ours(mode)), sr)
        # ---- daemon killed while shown ----
        pid = next((l.split('pid=')[1].split()[0] for l in c.lines('NAAD +', 0, ('echo', 'kill')) if 'pid=' in l), None)    # first NAAD line carrying the pid
        mk = c.console_mark()
        c.sh('kill -9 %s' % pid, 60)
        time.sleep(6)
        pkd = e.shot('aa-killed')
        # independent of the phone picture's content: the supervisor's own report, the capture state from dev-videoctrl,
        # and the window's video area against the page before Open (only the shim's status label differs)
        sk = route_state(c)
        ov = re.search(r'OVL ctrl=0x([0-9a-f]+) stat=0x([0-9a-f]+)', c.sh('/usr/bin/vctl ovl', 30))
        ovoff = bool(ov) and not int(ov.group(1), 16) & 1 and not int(ov.group(2), 16) & 2
        t.C('kill -9 naad: supervisor restores (capture state as before Open, video DSP stopped, picture gone), HmiMain untouched',
            c.lines('app aa: DIED', mk, ('echo', 'kill')) and any("hook 'naaroute restore' -> 0" in l for l in c.lines('app aa:', mk, ('echo', 'kill')))
            and sk == s0 and ovoff, 'capture %s | %s | %s' % (sk, ov.group(0) if ov else 'no overlay state', ' | '.join(c.lines('app aa:', mk, ('echo', 'kill'))[-3:])))
        c.rot(1)
        time.sleep(4)
        pk2 = e.settle('aa-afterkill', pkd, quiet=4, cap=60)
        # the rows under "Open" are ours (status label + settings slots + hint): compared outside them
        lab = rdiff(pg, pk2, (190, 128, 720, 480), 0)
        dk = pdiff(pg, pk2) - lab
        t.C('first key after the kill: shim leaves the AA page, HMI page as before Open', dk == 0, 'diff %d px outside the status/settings rows (rows %d px)' % (dk, lab))
        c.key('MENU')
        pm2 = e.settle('aa-killmenu', pk2, quiet=4, cap=60)
        c.rot(1)
        pm3 = e.settle('aa-killrot', pm2)
        t.C('HMI usable after the kill: MENU + rotate', sel_row(pm2) == row0 and sel_row(pm3) == (row0 or 0) + 1, 'row %s -> %s' % (sel_row(pm2), sel_row(pm3)))
        out = t.save('aa-pidin.txt', c.sh('/usr/bin/pidin -p HmiMain; /usr/bin/pidin -p naad', 60))
        t.C('HmiMain alive throughout (same process, no reset)', 'HmiMain' in out and c.status()['resets'] == 0, 'resets %d' % c.status()['resets'])
        t.save('aa-console.txt', '\n'.join(c.lines('NAAD') + c.lines('CICSUP') + c.lines('ROUTE')))
        t.save('aa-shim.txt', c.sh('cat ' + SHIMLOG, 120))
        t.save('aa-cicaa.txt', c.sh('cat %s/logs/cicaa.log' % D, 120))
        t.result['frames_total'] = aa_feature.frames_decoded(aa['overlay'])
    return t.finish()
