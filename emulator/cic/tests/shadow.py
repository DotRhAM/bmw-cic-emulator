"""Shadow mode.  `shadow`: REPLAY acceptance (no car): recorded car data -> emulator/cic/features/shadow_bridge.py -> cic-hostpipe 0x06400000 -> guest mirror-rx ->
fake-mtp (-i) / fake-ch4 (-I) -> HmiMain.  Checks: menu drawn; mirror-rx up; recorded knob events move the menu by the recorded net
detents; HmiMain received the recorded statuses (fake-mtp out log); mirror store answers; recorded ch4 reads reach the emulated
/dev/ipc/ioc/ch4 (guest p_ch4); the car-side tap p_mirror runs in the guest against fake-ch4 (opens read-only, records); HmiMain's own
request gets the reply recorded for it, with its own handle and the recorded delay (made-up exchange); HmiMain alive.
The report of which fake values were replaced by recorded ones is written to the run directory.
`shadow-offline`: the bridge's selftest and tests/test_shadow.py (receive-only transports), no emulator, no car."""
import json
import os
import re
import time

import paths

from .. import console
from ..features import shadow as feature
from ..screen import nonblack, pdiff, sel_row
from .harness import Test

SPEC = ','.join([
    'most:' + os.path.join(paths.CAPTURES, 'cic7331-idle.log') + '@1:04:08.0-1:05:08.0',      # first 60 s of the idle capture: car statuses (05.00, E0.00 clock, ...)
    'most:' + os.path.join(paths.CAPTURES, 'cic7331-km.log') + '@1:19:33.0-1:19:37.0',        # 4 recorded knob detents (0x8000..0x8003)
    'ch4:' + os.path.join(paths.CH4_RECORDINGS, 'hex-knob-20261216.out'),                          # 177 recorded ch4 reads (12 s)
    'ch2:' + os.path.join(paths.DUMPS, 'hdd-20261217/hbuser/tmp/a26-ch2-act.out'),           # 15 recorded ch2 reads (decode only)
    'session:' + os.path.join(paths.ROOT, 'tests/shadow-replies.mirror'),                           # made-up: a request with its reply, a long status
])


def run(t: Test) -> int:
    M = feature.module()
    # the feeding starts when the test says so (control command `shadow live`), after the guest tools that record it are running
    with t.emu(shadow=SPEC, env={'CIC_SHADOW_AUTOSTART': '0'}) as e:
        c = e.ctl
        up = c.wait_line('MIRROR-RX up', 20)
        for _ in range(40):
            if json.loads(c.send('shadow status', 30))['connected']:
                break
            time.sleep(0.5)
        connected = json.loads(c.send('shadow status', 30))['connected']
        t.C('guest end of the host pipe up (mirror-rx)', up and connected, 'feeder connected=%s' % connected)
        p0 = e.shot('menu')
        r0 = sel_row(p0)
        t.C('HMI menu drawn', nonblack(p0) > 50000, 'row %s' % r0)
        c.sh_nowait('/usr/bin/p_ch4 --seconds 45 > /dev/shmem/pch4.out &')
        c.sh_nowait('/usr/bin/p_mirror -s 45 -c 4,2 > /dev/shmem/pmir.out &')
        time.sleep(2)
        t_live = time.time()
        c.ok('shadow live')
        # expected net detents of the recording = what the bridge derives (independent of the emulator)
        exp = M.Bridge()
        rp = M.Replay([x for x in SPEC.split(',') if x], exp, speed=1e6)
        exp.prime(rp.initial_most())
        exp.go_live()
        rp.start()
        rp.done.wait(30)
        net = sum(d for _, d in exp.model.rot_events)
        end = time.time() + 40
        while json.loads(c.send('shadow status', 30))['rot_events'] < len(exp.model.rot_events) and time.time() < end:
            time.sleep(0.5)
        time.sleep(3)
        p1 = e.settle('mrot', p0, quiet=4, cap=60)
        r1 = sel_row(p1)
        t.C('recorded knob events move the emulated menu by the recorded net detents', r0 is not None and r1 is not None and r1 - r0 == net,
            'recorded net %+d detents (%d events), row %s -> %s, diff %d px' % (net, len(exp.model.rot_events), r0, r1, pdiff(p0, p1)))
        end = time.time() + max(5, 75 - (time.time() - t_live))
        while not json.loads(c.send('shadow status', 30))['replay_done'] and time.time() < end:
            time.sleep(1)
        time.sleep(max(0, 50 - (time.time() - t_live)))           # p_ch4 / p_mirror in the guest end after 45 s
        c.ok('shadow dump')
        c.ok('shadow stats')
        time.sleep(3)
        filt = c.sh('while read -r l; do case "$l" in *"MTP mirror"*|*"mirror answer"*|*"mirror:"*|*"err inject"*) echo "$l";; esac; done < /dev/shmem/mtp.log', 240)
        cnt = c.sh('n=0; m=0; k=0; while read -r l; do case "$l" in *"MTP out"*"fb=E0 inst=00 fkt=0515"*) n=$((n+1));; *"MTP out"*"fb=05 inst=00 fkt=0220"*) m=$((m+1));; '
                   '*"MTP out"*"fb=E5 inst=01 fkt=0C10"*) k=$((k+1));; esac; done < /dev/shmem/mtp.log; echo "CNT E0515=$n S0220=$m C10=$k"', 240)
        m = re.search(r'CNT E0515=(\d+) S0220=(\d+) C10=(\d+)', cnt)
        e515, s220, c10 = (int(x) for x in m.groups()) if m else (0, 0, 0)
        st = re.search(r'MTP mirror stat functions=(\d+) forwarded=(\d+) answered=(\d+) dropped=(\d+)', filt)
        fns, fwd, ans, drop = (int(x) for x in st.groups()) if st else (0, 0, 0, 0)
        t.C('fake-mtp holds the car state (mirror store)', fns >= 10 and 'unknown command' not in filt, 'functions=%d forwarded=%d answered=%d dropped=%d' % (fns, fwd, ans, drop))
        t.C('HmiMain received the recorded statuses', e515 >= 3 and s220 >= 50,
            'delivered to HmiMain: E0.00 0x515 (car clock) x%d, 05.00 0x220 x%d, E5.01 0xC10 x%d' % (e515, s220, c10))
        pc = c.sh('while read -r l; do case "$l" in *"PCH4 summary"*) echo "$l";; esac; done < /dev/shmem/pch4.out', 120)
        mm = re.search(r'messages=(\d+)', pc)
        t.C('recorded ch4 reads reach the emulated /dev/ipc/ioc/ch4 (guest p_ch4)', int(mm.group(1)) >= 170 if mm else False, pc.strip()[:200])
        pm = c.sh('n=0; while read -r l; do case "$l" in "PMIR R 4 "*) n=$((n+1));; "PMIR I "*) echo "$l";; esac; done < /dev/shmem/pmir.out; echo "PMIRR4=$n"', 120)
        mr = re.search(r'PMIRR4=(\d+)', pm)
        nr = int(mr.group(1)) if mr else 0
        t.C('car tap p_mirror in the guest: ch4 opened O_RDONLY|O_NONBLOCK, every read recorded', 'open ch=4 rc=0 flags=O_RDONLY|O_NONBLOCK' in pm and nr >= 170,
            '%d ch4 records; %s' % (nr, ' | '.join(l for l in pm.splitlines() if 'open ch=' in l or 'end reason' in l)[:300]))
        e.nav('MENU w4 s:main', 'reply')
        c.rot(-(sel_row(os.path.join(e.out, 'shot-reply-main.ppm')) or 0))
        e.nav('w3 enter w10')                                      # CD/Multimedia: HmiMain asks 03.00 0x053 for the audio connection
        ex = c.sh('while read -r l; do case "$l" in *"MTP in"*"fb=03 inst=00 fkt=0053 op=6"*|*"MTP out"*"fb=03 inst=00 fkt=0053 op=D"*|*"MTP out len=1276"*) '
                  'echo "XR ${l##*MOST}";; esac; done < /dev/shmem/mtp.log', 240)
        rq = re.findall(r'XR .*op=6 .*?=([0-9A-F]{2} [0-9A-F]{2}) 00 9A t=(\d+)', ex)
        rp = re.findall(r'XR .*fkt=0053 op=D .*?=([0-9A-F]{2} [0-9A-F]{2}) t=(\d+)', ex)
        rp = [x for x in rp if rq and int(x[1]) >= int(rq[0][1])]                  # (the startup queue holds one too)
        dt = int(rp[0][1]) - int(rq[0][1]) if rp else -1
        t.C("HmiMain's own request gets the recorded reply, its own handle, the recorded delay", bool(rq and rp) and rq[0][0] == rp[0][0] and 380 <= dt < 5000,
            'request handle %s, reply handle %s after %d ms (recorded: 400)' % (rq[0][0] if rq else '-', rp[0][0] if rp else '-', dt))
        t.C('a recorded status of 1264 bytes reaches HmiMain', 'fb=FE inst=01 fkt=0123 op=C' in ex)
        t.C('HmiMain still alive', e.alive())
        report = os.path.join(e.out, 'shadow-report.txt')
    if os.path.exists(report):
        with open(report) as f:
            console.say(f.read())
    return t.finish()


def run_offline(t: Test) -> int:
    """the offline checks of shadow mode: the bridge's selftest (parsers, knob decoding, the guarded fixed remote command) and the
    receive-only unit tests (tests/test_shadow.py)"""
    import contextlib
    import io
    import subprocess
    import sys
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = feature.module().selftest()
    console.say(buf.getvalue().rstrip('\n'))
    for line in buf.getvalue().splitlines():
        if line.startswith(('PASS ', 'FAIL ')):
            t.C('selftest: ' + line[5:], line.startswith('PASS'))
    t.C('selftest OK', rc == 0)
    r = subprocess.run([sys.executable, '-m', 'unittest', 'tests.test_shadow', '-v'], cwd=paths.ROOT, capture_output=True, text=True)
    console.say(r.stderr[-3000:])
    t.C('tests/test_shadow.py: the car-facing transports are receive-only (%s)' % (r.stderr.strip().splitlines() or ['?'])[-1], r.returncode == 0)
    return t.finish()
