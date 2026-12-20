"""The definitive boot tests: one cold boot from scratch per configuration.  Each checks the boot itself and saves the snapshot every other
test of that configuration starts from.  Checks: HMI launched, menu drawn, snapshot saved, health at HMI-ready (console + guest timer),
input-ready (rotate +1 moves exactly one row), HMI watchdog armed (a heartbeat answered after HMI-ready, no failure, no reset), HmiMain alive.
boot-naa also: the platform came up as on a car (the shim's boot hook fired once, the supervisor runs and declared the naa app)."""
import re
import time

from ..screen import nonblack, sel_row
from .harness import Test

# name -> options of the `cic run` it boots
VARIANTS = {
    'boot': {},
    'boot-installer': {'env': {'CIC_BOOT_NETDELAY': '20'}},      # the configuration of the installer and guard tests (telnet up sooner)
    'boot-naa': {'app': 'naa'},
}


def run(t: Test) -> int:
    with t.emu(snapshot='refresh', **VARIANTS[t.name]) as e:
        c = e.ctl
        st = c.status()
        t.C('cold boot: HMI launched', st['boot']['launched'], 'boot to launch %s s' % st['boot']['boot_s'])
        p0 = e.shot('menu')
        r0 = sel_row(p0)
        t.C('HMI menu drawn', nonblack(p0) > 50000, 'row %s, %s s to HMI-ready' % (r0, round(st['boot']['ready_s'] or 0)))
        snap = st['snapshot']
        t.C('snapshot saved', snap['saved'], str(snap['saved']))
        h = snap['health']
        t.C('health at HMI-ready: console answers, guest timer runs (sleep 1)', h.get('console_and_timer') and 0.8 < h.get('sleep1_host_s', 0) < 15, str(h))
        c.rot(1)
        r1 = sel_row(e.settle('rot', p0))
        t.C('input-ready: rotate +1 moves exactly one row', r0 is not None and r1 == r0 + 1, 'row %s -> %s' % (r0, r1))
        mark = st['ready_mark']
        armed = 'Watchdog restart (or first start!)' in c.console_since(0)
        n0 = c.console_since(mark).count('Processed Heartbeat Response Message')
        if armed:
            end = time.time() + 75
            while time.time() < end and c.console_since(mark).count('Processed Heartbeat Response Message') <= n0:
                time.sleep(1)
        text = c.console_since(mark)
        hb = text.count('Processed Heartbeat Response Message')
        t.C('HMI watchdog armed: heartbeat answered after HMI-ready, no failure, no reset',
            armed and hb > 0 and 'Watchdog failure ' not in text and 'CIC-IOC-RESET' not in text, 'armed %s, heartbeats answered %d' % (armed, hb))
        if t.name == 'boot-naa':
            platform(t, c)
        t.C('HmiMain still alive', e.alive())
    return t.finish()


def platform(t: Test, c):
    """the shim's boot hook (posted 20 s after the framework started the plugin) -> launcher -> boot.sh -> cicsup, once"""
    probe = ''
    end = time.time() + 120
    while time.time() < end:
        probe = c.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 30)
        if re.search(r'sup=[1-9]', probe) and 'name="naa"' in probe:
            break
        time.sleep(5)
    t.C('platform: boot hook fired once (boot=1), supervisor up, naa declared in its slot with its title',
        'platform boot=1 ' in probe and re.search(r'sup=[1-9]', probe) and 'name="naa" title="Android Auto"' in probe, ' | '.join(probe.split('\n')[:2]))
    logs = c.sh('/bin/cat /mnt/hbuser/cicapps/log/boot.log; echo ===; /bin/cat /mnt/hbuser/cicapps/log/cicsup.log; echo ===; /bin/cat /dev/shmem/cicapps-shim.log', 60)
    parts = (logs.replace('\r', '') + '\n===\n===').split('===')
    boot, sup, shim = parts[0], parts[1], parts[2]
    t.C('once per boot: one boot.sh run, one supervisor START, one shim launcher spawn',
        boot.count('boot.sh pid') == 1 and sup.count(' START pid') == 1 and shim.count('SHIM boot hook: launcher pid') == 1,
        'boot.sh %d, START %d, hook %d' % (boot.count('boot.sh pid'), sup.count(' START pid'), shim.count('SHIM boot hook: launcher pid')))
    t.save('platform-boot.txt', probe + '\n----\n' + logs)
