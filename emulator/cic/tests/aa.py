"""Android Auto through the repo plugin path (AAPlugin in HmiMain + libcicaa), with the phone: display flow, the picture inside the CIC
window (SM501 host overlay), Connect -> first-frame latency, iDrive input, decoder crash recovery, MENU back to the menu, a phone
disconnect ending the session cleanly."""
import os
import shutil
import time

from ..config import cfg
from ..features import aa as aa_feature
from ..screen import rdiff, sel_row
from .harness import Test
from .naa import AA_ENTRY, AA_FAIL, AA_WAIT, AA_SETTLE, KEY_WAIT, MIN_PX, MIN_RAIL

AA_BOX, AA_RAIL = aa_feature.AA_BOX, aa_feature.AA_RAIL


def run(t: Test) -> int:
    if not aa_feature.wait_phone(cfg.aa.phone_port):                # the phone takes one AA session
        print('PHONE-BUSY')
        return 3
    with t.emu(app='aa') as e:
        c = e.ctl
        aa = c.status()['aa']

        def save(name, text):
            return t.save('aa-%s.txt' % name, text)

        def plog():
            return c.sh('cat /mnt/hbdebug/aap/logs/plugin.log', 60)

        def keyshot(name, ref, act, wait):
            act()
            time.sleep(wait)
            p = c.shot('aa-' + name)
            return p, (rdiff(ref, p, AA_BOX) if ref and p else -1), (rdiff(ref, p, AA_RAIL) if ref and p else -1)
        pm0 = e.shot('menu')
        row0 = sel_row(pm0)
        e.nav(AA_ENTRY)
        # ---- Connect -> first frame in the CIC window ----
        pg = e.shot('aa-page')
        t_conn = time.time()
        c.key('enter')
        t_win, txt, last_log = None, '', 0
        while time.time() - t_conn < AA_WAIT:
            time.sleep(0.3)
            p = c.shot('aa-wait')
            if t_win is None and p and aa_feature.ovl_match(p, aa['overlay'], step=16) > 0.6:
                t_win = time.time()
                shutil.copy(p, p.replace('aa-wait', 'aa-first'))
            if time.time() - last_log > 15 or t_win:
                last_log = time.time()
                txt = plog()
                if t_win and 'Player started.' in txt:
                    break
                if 'AA video -> start display' in txt and any(f in txt.split('AA video -> start display', 1)[1] for f in AA_FAIL):
                    break
            try:
                rl = open(aa['relay_log']).read()
            except OSError:
                rl = ''
            if 'phone->guest 0 B' in rl:                              # the phone accepted but never answered the VERSION_REQUEST
                print('PHONE-NOT-ANSWERING: the head unit server took the connection but sent nothing (twice). On the phone: Android Auto '
                      'settings -> menu -> Stop head unit server, then Start head unit server; on the Mac: adb forward tcp:5277 tcp:5277', flush=True)
                t.result['phone'] = 'not answering'
                t.C('phone answers (AA session starts)', False)
                return t.finish()
        save('plugin-flow', txt)
        t.result['flow_s'] = round(time.time() - t_conn)
        t_ss, t_rx, t_dec = (aa_feature.log_time(aa['relay_log'], 'session start'), aa_feature.log_time(aa['vlog'], 'first frame received'),
                             aa_feature.log_time(aa['vlog'], 'first frame decoded'))
        lat = t.result['latency_s'] = {k: (round(v - t_conn, 2) if v else None) for k, v in
                                       (('phone_session_start', t_ss), ('first_frame_received', t_rx), ('first_frame_decoded', t_dec), ('picture_in_window', t_win))}
        print('INFO latency after Connect: %s' % lat, flush=True)
        t.C('AA session delivers video (libcicaa ring has SPS/PPS)', 'AA video -> start display' in txt)
        t.C('display flow reaches "Player started."', 'Player started.' in txt, 'last lines: ' + ' | '.join(txt.strip().splitlines()[-4:]))
        time.sleep(AA_SETTLE)
        n0 = aa_feature.frames_decoded(aa['overlay'])
        time.sleep(5)
        n1 = aa_feature.frames_decoded(aa['overlay'])
        t.C('video decoded on the host (overlay frames advance)', n1 > n0, 'frames %d -> %d in 5 s' % (n0, n1))
        p0 = e.shot('aa')
        m0 = aa_feature.ovl_match(p0, aa['overlay'])
        t.C('AA picture inside the CIC window (AA page area = the decoded phone frame)', t_win is not None and m0 > 0.6,
            'match %.2f of sampled pixels, changed vs the page before Connect %d px' % (m0, rdiff(pg, p0, AA_BOX)))
        # ---- iDrive -> phone, seen in the CIC window ----
        steps = [('rotl', lambda: c.rot(-1)), ('rotr', lambda: c.rot(1)), ('press', lambda: c.key('enter')), ('padright', lambda: c.key('right')),
                 ('back', lambda: c.key('BACK')), ('gridrot', lambda: c.rot(1)), ('backhold', lambda: c.hold('BACK', 1.0))]
        prev, d = p0, {}
        for name, act in steps:
            p, dd, dr = keyshot(name, prev, act, KEY_WAIT)
            d[name] = (dd, dr)
            prev = p
        t.result['aa_diffs'] = d
        txt = save('plugin-keys', plog())
        keyl = [l for l in txt.splitlines() if l.startswith('KEY ')]
        t.C('iDrive keys reach the plugin (KEY lines)', any(l.startswith('KEY 13') or l.startswith('KEY 14') for l in keyl) and any(l.startswith('KEY 8') for l in keyl), ' | '.join(keyl[-12:]))
        t.C('rotate moves the AA focus in the CIC window (rail changes, ccw then cw)', d['rotl'][1] > MIN_RAIL and d['rotr'][1] > MIN_RAIL, 'rail diff ccw %d px, cw %d px' % (d['rotl'][1], d['rotr'][1]))
        t.C('press opens the focused item (AA picture changes in the CIC window)', d['press'][0] > MIN_PX, 'diff %d px' % d['press'][0])
        print('INFO pad right %d px, BACK %d px, rotate in the grid %d px, BACK held %d px (window AA area)' % (
            d['padright'][0], d['back'][0], d['gridrot'][0], d['backhold'][0]), flush=True)
        # ---- host decoder dies mid-session: vidsink restarts it, the picture comes back, the guest never notices ----
        pid = None
        for l in open(aa['vlog']):
            if 'decoder pid' in l:
                pid = int(l.split('decoder pid')[1].split()[0])
        if pid:
            os.kill(pid, 9)
        k0 = aa_feature.frames_decoded(aa['overlay'])
        time.sleep(12)
        k1 = aa_feature.frames_decoded(aa['overlay'])
        pk = e.shot('aa-afterkill')
        mk = aa_feature.ovl_match(pk, aa['overlay'])
        t.C('decoder killed: restarted, picture back in the window', pid and k1 > k0 and mk > 0.6, 'frames %d -> %d, match %.2f' % (k0, k1, mk))
        # ---- MENU while the session runs: the CIC menu covers the picture ----
        # (compared below the header band and left of the status panel: the HMI alternates "Main menu" and the clock in the header by itself)
        c.key('MENU')
        pmn = e.settle('aa-menu', pk, quiet=4, cap=60)
        dmn = rdiff(pm0, pmn, (0, 60, 840, 480), 0)
        omn = aa_feature.ovl_match(pmn, aa['overlay'])
        t.C('MENU: CIC main menu shown over the running session (picture hidden)', dmn < 200 and sel_row(pmn) == row0,
            'diff vs the menu before AA %d px (menu area), row %s (info: AA picture match %.2f, grey areas match by chance)' % (dmn, sel_row(pmn), omn))
        # ---- phone disconnect (USB unplug) ends the session; the HMI is normal afterwards ----
        t_dc = time.time()
        c.ok('aa disconnect')
        end = ''
        while time.time() - t_dc < 120:
            time.sleep(10)
            end = plog()
            if 'cicaalive exit status' in end.split('Player started.')[-1]:
                break
        save('plugin-end', end)
        tail = end.split('Player started.')[-1]
        t.C('disconnect: plugin stops the display and reaps cicaalive', 'cicaalive exit status' in tail, ' | '.join(tail.strip().splitlines()[-6:]))
        out = save('pidin', c.sh('/usr/bin/pidin -p HmiMain; /usr/bin/pidin -p cicaalive', 60))
        t.C('disconnect: cicaalive gone, HmiMain alive', 'HmiMain' in out and 'cicaalive' not in out.split('HmiMain', 1)[-1].split('\n', 1)[-1])
        c.key('MENU')
        pe = e.settle('aa-end-menu', pmn, quiet=4, cap=60)
        de = rdiff(pm0, pe, (0, 60, 840, 480), 0)
        t.C('after the session: MENU shows the normal menu frame', de < 200 and sel_row(pe) == row0, 'diff %d px, row %s' % (de, sel_row(pe)))
        c.rot(1)
        pr = e.settle('aa-end-rot', pe)
        r1 = sel_row(pr)
        t.C('after the session: the menu still takes the iDrive (rotate +1 moves one row)', row0 is not None and r1 == row0 + 1, 'row %s -> %s' % (row0, r1))
        save('cicaa', c.sh('cat /mnt/hbdebug/aap/logs/cicaa.log', 120))
        save('otf', c.sh('cat /dev/shmem/otf.log', 600))
        t.result['frames_total'] = aa_feature.frames_decoded(aa['overlay'])
    return t.finish()
