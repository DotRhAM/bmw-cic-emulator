"""The HMI watchdog model (fake-mtp -W plays the car's MTP heartbeat watchdog and reset chain).
  kill     `slay HmiMain` (terminate): the dead HMI resets the unit at once; exactly one reset, the menu comes back, HmiMain runs again
  suspend  `slay -h HmiMain` (SIGSTOP): the hung HMI resets the unit 60-90 s later; same checks
  idle     no false trigger: menu, then idle plus an interaction every 60 s for 10 minutes; no reset, heartbeats answered, no failure"""
import time

from ..screen import nonblack
from .harness import Test

IDLE_SECS = 600


def run(t: Test) -> int:
    mode = t.mode or 'kill'
    if mode not in ('kill', 'suspend', 'idle'):
        raise SystemExit('watchdog --mode: kill, suspend or idle')
    with t.emu() as e:
        c = e.ctl
        p0 = e.shot('menu')
        t.C('HMI menu drawn', nonblack(p0) > 50000, 'nonblack %d' % nonblack(p0))
        mark = c.status()['ready_mark']
        if mode == 'idle':
            end = time.time() + IDLE_SECS
            n = 0
            while time.time() < end:
                time.sleep(60)
                n += 1
                for act in (('rot', 1), ('rot', -1)) if n % 2 else (('key', 'enter'), ('key', 'BACK')):
                    c.rot(act[1]) if act[0] == 'rot' else c.key(act[1])
                    time.sleep(4)
            text = c.console_since(mark)
            st = c.status()
            t.C('no reset in %d s of idling with %d interactions' % (IDLE_SECS, n), st['resets'] == 0)
            t.C('heartbeat watchdog exchanging requests and responses', text.count('Processed Heartbeat Response Message') > 0,
                '%d responses, %d restart lines' % (text.count('Processed Heartbeat Response Message'), text.count('Watchdog restart (or first start!)')))
            t.C('no watchdog failure', text.count('Watchdog failure ') == 0)
            return t.finish()
        cmd = '/bin/slay -h HmiMain' if mode == 'suspend' else '/bin/slay HmiMain'
        t_act = time.time()
        c.sh_nowait(cmd)
        end = time.time() + 400
        while time.time() < end and not c.status()['reboots']:
            time.sleep(0.5)
        st = c.status()
        t.C('%s: the unit resets exactly once' % cmd, st['resets'] == 1, 'resets %d, %.1f s after the action' % (st['resets'], (st['reboots'][0]['at_epoch'] - t_act) if st['reboots'] else -1))
        end = time.time() + 1000
        while time.time() < end and st['reboots'] and st['reboots'][0]['menu_back_epoch'] is None:
            time.sleep(1)
            st = c.status()
        back = st['reboots'][0]['menu_back_epoch'] if st['reboots'] else None
        t.C('after the reset the HMI menu is back', back is not None, 'menu back %.0f s after the reset' % (back - st['reboots'][0]['at_epoch']) if back else '')
        time.sleep(5)
        pa = e.shot('after')
        t.C('menu drawn after the reset', nonblack(pa) > 50000, 'nonblack %d' % nonblack(pa))
        t.C('HmiMain running again, still exactly one reset', e.alive() and c.status()['resets'] == 1)
    return t.finish()
