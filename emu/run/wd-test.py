#!/opt/homebrew/bin/python3.14
"""HMI watchdog model tests (emu/m4-notes/watchdog-model.md).  Emulator only; one QEMU per run (headless).
  wd-test.py idle    [--secs 600]   no false trigger: menu, then idle + an interaction every 60 s for --secs; expects 0 resets,
                                    the MTP heartbeat watchdog exchanging requests/responses, no 'Watchdog failure'
  wd-test.py suspend                `slay -h HmiMain` (the car's slay, SIGSTOP) -> expects the reset, measures suspend->reset, menu back
  wd-test.py kill                   `slay HmiMain` (terminate)            -> same
  wd-test.py crash  [--resets 3]    image with the crash-on-create NopPlugin (G2 rehearsal): boot loop?  per boot: power-on -> console
                                    shell ('starting ksh'), -> HmiMain launched, -> plugin create(), -> reset; loop period
Options: --ifs, --tag, --no-hmi-watchdog (model the flag present), --wd-tick/--wd-grace (ms).  Result JSON: var/runs/wd-test/wd-<tag>.json."""
import argparse, json, os, sys, time, threading, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '../../emulator')); import paths
_src = open(os.path.join(HERE, 'cic-play.py')).read()            # as app-play.py: cic-play without its trailing main()
_g = {'__name__': 'cicplay', '__file__': os.path.join(HERE, 'cic-play.py')}
exec(compile(_src.rstrip()[:-len('main()')], os.path.join(HERE, 'cic-play.py'), 'exec'), _g)
Cic, Keys, SerialSink, nonblack, settle, qemu_slot = _g['Cic'], _g['Keys'], _g['SerialSink'], _g['nonblack'], _g['settle'], _g['qemu_slot']

class WdCic(Cic):
    """records host times of the per-boot milestones (power-on = QEMU start or the QMP system_reset)"""
    def __init__(s, a):
        s.boots = [{'power_on': time.time()}]
        Cic.__init__(s, a, window=False, console_port=0)
        s.t_start = s.boots[0]['power_on']
    def ioc_reset(s, line):
        s.boots[-1]['reset_line'] = time.time(); s._wtail = b''; s.boots.append({'power_on': time.time()}); b = s.boots[-1]
        Cic.ioc_reset(s, line)
        if getattr(s, 'rebringup_menu', True): b['menu_back'] = time.time()     # bring-up (script, menu, NM bootstrap) finished
    def _fan(s, b):
        Cic._fan(s, b)
        b = getattr(s, '_wtail', b'') + b; s._wtail = b[-300:]          # console bytes arrive a few at a time
        for key, tag in ((b'starting ksh', 'shell'), (b'M4-HMI-LAUNCHED\r', 'hmi_launched'), (b'M4-HMI-LAUNCHED\n', 'hmi_launched'),
                         (b'CIC-PLUGIN-LOADED', 'plugin_create'), (b'Registration complete', 'reg_complete'),
                         (b'Received first message', 'mtp_first_msg'), (b'Watchdog failure 1.', 'wd_fail1'),
                         (b'onNoClientDisconnectsUpdate', 'disconnect'), (b'performing reset', 'performing_reset')):
            if key in b and tag not in s.boots[-1]: s.boots[-1][tag] = time.time()
    def snap_facts(s): return {'boot0': rel(s.boots[0])}        # boot snapshot: the cold boot's milestones (emu/play-notes/snapshots.md)
    def snap_restore_facts(s, extra):
        s.boots[0] = dict({k: s.t_start + v for k, v in extra.get('boot0', {}).items()}, power_on=s.t_start, from_snapshot=s.t_start)
    def boot_cic(s, hmiargs='', script='cic.sh', start=0):
        ok = Cic.boot_cic(s, hmiargs, script, start)
        if getattr(s.a, 'mode', '') == 'crash':     # plugin create() writes the log first thing (emu/plugin/nop.cpp)
            s.typ('(/usr/bin/waitfor /dev/shmem/nop-plugin.log 900 >/dev/null 2>&1 && echo CIC-PLUGIN""-LOADED) &')
        if getattr(s.a, 'mode', '') == 'late':      # stand-in for a plugin that crashes AFTER 'Registration complete', every boot
            s.typ('(/bin/sleep %d; /bin/slay -s SEGV HmiMain) &' % s.a.late)
        return ok

def rel(b):
    t0 = b['power_on']; return {k: round(v - t0, 1) for k, v in b.items() if k != 'power_on'}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('mode', choices=['idle', 'suspend', 'kill', 'crash', 'late'])
    ap.add_argument('--late', type=int, default=20, help='late: seconds after the HMI launch until HmiMain gets SIGSEGV (each boot)')
    ap.add_argument('--ifs'); ap.add_argument('--tag', default='W1'); ap.add_argument('--secs', type=int, default=600)
    ap.add_argument('--resets', type=int, default=3); ap.add_argument('--no-hmi-watchdog', action='store_true')
    ap.add_argument('--wd-tick', type=int, default=30000); ap.add_argument('--wd-grace', type=int, default=60000)
    ap.add_argument('--snapshot', choices=['auto', 'off', 'refresh'], default=None,
                    help='boot snapshot for the FIRST boot (default auto for idle/suspend/kill: the subject is the reset after HMI-ready, '
                         'which is always a real reboot; off for crash/late: their subject is the boot loop)')
    ap.add_argument('--qemu', default=paths.QEMU_BIN)
    a = ap.parse_args()
    a.ifs = os.path.abspath(a.ifs or paths.image('cic-wdplug.ifs' if a.mode == 'crash' else 'cic-wd.ifs'))
    a.qemu = os.path.abspath(a.qemu); a.out = paths.run_dir('wd-test'); a.tag = 'wd-' + a.tag; a.script = 'cic.sh'; a.state = None; a.hmi_wd = 'car'
    a.menu_wait = 300; a.reg_extra = []; a.aa = False; a.doomargs = ''
    if a.snapshot is None: a.snapshot = 'off' if a.mode in ('crash', 'late') else 'auto'
    qemu_slot(4)
    emu = WdCic(a); res = {'mode': a.mode, 'ifs': os.path.basename(a.ifs), 'no_hmi_watchdog': a.no_hmi_watchdog}
    if a.mode in ('crash', 'late'): emu.rebringup_menu = False
    try:
        res['launched'] = emu.boot_cic(script='cic.sh')
        if a.mode in ('crash', 'late'):
            end = time.time() + (900 if a.mode == 'late' else 420)
            while time.time() < end and len(emu.boots) <= a.resets and emu.q.poll() is None: time.sleep(1)
            if len(emu.boots) <= a.resets:   # no (more) resets: look at what is left
                res['pidin'] = emu.gsh('/usr/bin/pidin -p HmiMain', 30)[-400:]
            time.sleep(20)
        else:
            res['menu'] = emu.wait_menu(a.menu_wait); emu.nm_bootstrap()
            p0 = emu.shotp('menu'); res['menu_nonblack'] = nonblack(p0) if p0 else 0
            res['menu_md5'] = hashlib.md5(open(p0, 'rb').read()).hexdigest() if p0 else None
            keys = Keys(SerialSink(emu.write), emu.speed)
            if a.mode == 'idle':
                end = time.time() + a.secs; n = 0
                while time.time() < end:
                    time.sleep(60); n += 1
                    for act in (('rot', 1), ('rot', 0)) if n % 2 else (('enter',), ('BACK',)):
                        (keys.sink(*act) if act[0] == 'rot' else keys.tap(act[0])); time.sleep(4)
                res['interactions'] = n
            else:
                cmd = '/bin/slay -h HmiMain' if a.mode == 'suspend' else '/bin/slay HmiMain'
                emu.boots[0]['action'] = time.time(); emu.typ(cmd); res['action'] = cmd
                end = time.time() + 400
                while time.time() < end and len(emu.boots) < 2: time.sleep(0.5)
                if len(emu.boots) >= 2:
                    end = time.time() + 600
                    while time.time() < end and not getattr(emu, 'reboot_t', None): time.sleep(1)
                    t = time.time()
                    while time.time() - t < 420 and 'menu_back' not in emu.boots[1]: time.sleep(1)
                    time.sleep(5); p1 = emu.shotp('after'); res['after_nonblack'] = nonblack(p1) if p1 else 0
                    res['menu_back_s'] = round(emu.boots[1].get('menu_back', time.time()) - emu.boots[1]['power_on'], 1)
    finally:
        txt = bytes(emu.out).decode('latin1')
        res['resets'] = len(emu.boots) - 1
        res['wd_restart_lines'] = txt.count('Watchdog restart (or first start!)')
        res['wd_hb_rsp_lines'] = txt.count('Processed Heartbeat Response Message')
        res['wd_fail_lines'] = txt.count('Watchdog failure ')
        res['ignoring_lines'] = txt.count('watchdog error, ignoring')
        res['boots'] = [rel(b) for b in emu.boots]
        if a.mode in ('suspend', 'kill') and 'action' in emu.boots[0] and 'reset_line' in emu.boots[0]:
            res['action_to_reset_s'] = round(emu.boots[0]['reset_line'] - emu.boots[0]['action'], 1)
        if a.mode in ('crash', 'late') and len(emu.boots) > 2:
            res['loop_period_s'] = [round(emu.boots[i + 1]['power_on'] - emu.boots[i]['power_on'], 1) for i in range(1, len(emu.boots) - 1)]
        res['speed_ratio'] = round(emu.speed(), 2)
        emu.stop()
        json.dump(res, open(os.path.join(a.out, '%s.json' % a.tag), 'w'), indent=1)
    print(json.dumps(res, indent=1))
main()
