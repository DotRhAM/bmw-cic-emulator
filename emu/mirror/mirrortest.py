"""emu/mirror/mirrortest.py -- cic-play.py --test mirror: shadow-mode REPLAY acceptance (no car).  Loaded by cic-play with its globals.

Recorded car data -> emu/mirror/mirror.py -> cic-hostpipe 0x06400000 -> guest mirror-rx -> fake-mtp (-i) / fake-ch4 (-I) -> HmiMain.
Checks: menu drawn; mirror-rx up; recorded knob events move the menu by the recorded net detents; HmiMain received the recorded statuses
(fake-mtp out log); mirror store answers / state dump; recorded ch4 reads reach the emulated /dev/ipc/ioc/ch4 (guest p_ch4); the car-side
tap p_mirror itself runs in the guest against fake-ch4 (opens read-only, records); HmiMain alive.  Report: which fake values were
replaced by recorded ones (JSON + text in --out)."""
import json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../emulator')); import paths
ROOT = paths.ROOT
DEFAULT_SPEC = ','.join([
    'most:' + os.path.join(paths.CAPTURES, 'cic7331-idle.log') + '@1:04:08.0-1:05:08.0',      # first 60 s of the idle capture: car statuses (05.00, E0.00 clock, ...)
    'most:' + os.path.join(paths.CAPTURES, 'cic7331-km.log') + '@1:19:33.0-1:19:37.0',        # 4 recorded knob detents (0x8000..0x8003)
    'ch4:' + os.path.join(paths.CH4_RECORDINGS, 'hex-knob-20261216.out'),                          # 177 recorded ch4 reads (12 s)
    'ch2:' + os.path.join(paths.DUMPS, 'hdd-20261217/hbuser/tmp/a26-ch2-act.out'),           # 15 recorded ch2 reads (decode only)
])

def run_mirror(a, g):
    Cic, settle, sel_row, nonblack, pdiff, qemu_slot = g['Cic'], g['settle'], g['sel_row'], g['nonblack'], g['pdiff'], g['qemu_slot']
    M = g['_mirror']()
    res = {'ok': False, 'test': 'mirror', 'tag': a.tag}; chk = []
    def C(name, ok, extra=''):
        chk.append((name, bool(ok), extra)); print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)
    a.state = None                                     # tests never read or write the user's settings state
    a.mirror = a.mirror or DEFAULT_SPEC
    if not qemu_slot(): print('no QEMU slot'); return 1
    a.mirror_out = a.mirror_out or os.path.join(a.out, 'cic-%s-mirror.mirror' % a.tag)
    ms = g['mirror_session'](a)
    emu = Cic(a, window=a.window, console_port=0); emu.mirror = ms
    rep = None; filt = ''
    try:
        mark = len(emu.out)
        res['launched'] = emu.boot_cic(script=a.script, start=mark)
        C('guest end of the host pipe up (mirror-rx)', emu.wait_for('MIRROR-RX up', 20, mark) and ms.br.feeder.connected_ev.wait(20),
          'feeder connected=%s' % ms.br.feeder.connected_ev.is_set())
        res['menu_seen'] = emu.wait_menu(a.menu_wait)
        emu.nm_bootstrap(); p0 = emu.shotp('mmenu'); r0 = sel_row(p0)
        C('HMI menu drawn', res['menu_seen'] and nonblack(p0) > 50000, 'row %s' % r0)
        emu.typ('/usr/bin/p_ch4 --seconds 45 > /dev/shmem/pch4.out &')
        emu.typ('/usr/bin/p_mirror -s 45 -c 4,2 > /dev/shmem/pmir.out &'); time.sleep(2)
        t_live = time.time(); ms.live()
        # expected net detents of the recording = what the bridge derives (independent of the emulator)
        exp = M.Bridge(); rp = M.Replay([x for x in a.mirror.split(',') if x], exp, speed=1e6); exp.prime(rp.initial_most()); exp.go_live()
        rp.start(); rp.done.wait(30); net = sum(d for _, d in exp.model.rot_events)
        end = time.time() + 40
        while len(ms.br.model.rot_events) < len(exp.model.rot_events) and time.time() < end: time.sleep(0.5)
        time.sleep(3); p1 = settle(emu, 'mrot', p0, quiet=4, cap=60); r1 = sel_row(p1)
        C('recorded knob events move the emulated menu by the recorded net detents', r0 is not None and r1 is not None and r1 - r0 == net,
          'recorded net %+d detents (%d events), row %s -> %s, diff %d px' % (net, len(exp.model.rot_events), r0, r1, pdiff(p0, p1)))
        ms.rp.done.wait(max(5, 75 - (time.time() - t_live)))
        time.sleep(max(0, 50 - (time.time() - t_live)))           # p_ch4 / p_mirror in the guest end after 45 s
        ms.br.mdump(); ms.br.stats_probe(); time.sleep(3)
        filt = emu.gsh('while read -r l; do case "$l" in *"MTP mirror"*|*"mirror answer"*|*"mirror:"*|*"err inject"*) echo "$l";; esac; done < /dev/shmem/mtp.log', 240)
        cnt = emu.gsh('n=0; m=0; k=0; while read -r l; do case "$l" in *"MTP out"*"fb=E0 inst=00 fkt=0515"*) n=$((n+1));; *"MTP out"*"fb=05 inst=00 fkt=0220"*) m=$((m+1));; '
                      '*"MTP out"*"fb=E5 inst=01 fkt=0C10"*) k=$((k+1));; esac; done < /dev/shmem/mtp.log; echo "CNT E0515=$n S0220=$m C10=$k"', 240)
        m = re.search(r'CNT E0515=(\d+) S0220=(\d+) C10=(\d+)', cnt); e515, s220, c10 = (int(x) for x in m.groups()) if m else (0, 0, 0)
        st = re.search(r'MTP mirror stat functions=(\d+) forwarded=(\d+) answered=(\d+) dropped=(\d+)', filt)
        fns, fwd, ans, drop = (int(x) for x in st.groups()) if st else (0, 0, 0, 0)
        C('fake-mtp holds the car state (mirror store)', fns >= 10 and 'unknown command' not in filt, 'functions=%d forwarded=%d answered=%d dropped=%d' % (fns, fwd, ans, drop))
        C('HmiMain received the recorded statuses', e515 >= 3 and s220 >= 50,
          'delivered to HmiMain: E0.00 0x515 (car clock) x%d, 05.00 0x220 x%d, E5.01 0xC10 x%d' % (e515, s220, c10))
        pc = emu.gsh('while read -r l; do case "$l" in *"PCH4 summary"*) echo "$l";; esac; done < /dev/shmem/pch4.out', 120)
        mm = re.search(r'messages=(\d+)', pc); nmsg = int(mm.group(1)) if mm else 0
        C('recorded ch4 reads reach the emulated /dev/ipc/ioc/ch4 (guest p_ch4)', nmsg >= 170, pc.strip()[:200])
        pm = emu.gsh('n=0; while read -r l; do case "$l" in "PMIR R 4 "*) n=$((n+1));; "PMIR I "*) echo "$l";; esac; done < /dev/shmem/pmir.out; echo "PMIRR4=$n"', 120)
        mr = re.search(r'PMIRR4=(\d+)', pm); nr = int(mr.group(1)) if mr else 0
        C('car tap p_mirror in the guest: ch4 opened O_RDONLY|O_NONBLOCK, every read recorded', 'open ch=4 rc=0 flags=O_RDONLY|O_NONBLOCK' in pm and nr >= 170,
          '%d ch4 records; %s' % (nr, ' | '.join(l for l in pm.splitlines() if 'open ch=' in l or 'end reason' in l)[:300]))
        m2 = len(emu.out); emu.typ('/usr/bin/pidin; echo PIDIN-DONE'); emu.wait_for('HmiMain', 150, m2); time.sleep(1)
        C('HmiMain still alive', 'HmiMain' in bytes(emu.out[m2:]).decode('latin1'))
        res['guest_mirror_lines'] = filt.strip().splitlines()[-60:]
    finally:
        rep = ms.stop(filt); emu.stop()
        res['checks'] = chk; res['ok'] = bool(chk) and all(o for _, o, _ in chk)
        jp = os.path.join(a.out, 'cic-%s-mirror-report.json' % a.tag); json.dump(rep, open(jp, 'w'), indent=1)
        open(os.path.join(a.out, 'cic-%s-mirror-report.txt' % a.tag), 'w').write(M.report_text(rep) + '\n')
        print(M.report_text(rep)); res['report'] = jp
    print(json.dumps({k: v for k, v in res.items() if k != 'guest_mirror_lines'}, indent=1))
    print('%d/%d' % (sum(1 for _, o, _ in chk if o), len(chk))); return 0 if res['ok'] else 1
