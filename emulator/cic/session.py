"""`cic run`: one emulated unit from start to quit.  Builds the run (image, unit, features), boots it, serves the control socket and
passes the window's keys to the guest."""
import os
import signal
import sys
import threading
import time

import paths

from . import control, unit as units
from .config import cfg
from .features import aa as aa_feature, mirror as mirror_feature, naa as naa_feature
from .guest import Guest, Spec
from .keys import QemuKeySource
from .qemu import free_ports

IMAGES = {None: 'cic.ifs', 'naa': 'cic-naa.ifs', 'aa': 'cic-aa.ifs', 'mirror': 'cic-mirror.ifs'}
BUILD_HINT = {None: 'unit', 'naa': 'naa', 'aa': 'aa', 'mirror': 'mirror'}
APP_HELP = {
    'naa': 'Native Android Auto: CD/Multimedia (Enter), Left, rotate to "Android Auto", Enter, Enter on Open; MENU (key 1) leaves it, BACK held 1 s too.',
    'aa': 'Android Auto: CD/Multimedia (Enter), Left, rotate to "Android Auto", Enter, Enter on Connect; the picture appears in this window (MENU = key 1 leaves it).',
}


class Session:
    def __init__(self, name: str, spec: Spec, aa: aa_feature.AaHost | None, console_port: int, headless: bool):
        self.name, self.spec, self.aa, self.headless = name, spec, aa, headless
        self.done = threading.Event()
        self.console_port = console_port
        self.guest: Guest = None
        self.server: control.Server = None

    # ---- what the control socket reports ----
    def status(self, ready: bool) -> dict:
        g, u, sp = self.guest, self.spec.unit, self.spec
        s = g.snap
        return {'hmi_ready': ready, 'name': self.name, 'unit': u.name if u else None, 'ports': getattr(u, 'ports', None), 'ephemeral': u.ephemeral if u else None,
                'app': sp.app, 'out': sp.out, 'watchdog': sp.watchdog, 'console_port': self.console_port,
                'boot': {'launched': g.boot_ok, 'boot_s': g.boot_s, 'ready_s': round(g.ready_t - g.t_start, 1) if g.ready_t else None},
                'snapshot': {'mode': s.mode, 'action': s.action, 'why': s.why, 'saved': s.saved, 'restored': s.restored, 'health': g.snap_health, 'after': g.snap_after},
                'resets': len(g.resets), 'reboots': g.reboots, 'ready_mark': g.ready_mark,
                'aa': {'overlay': self.aa.ovl, 'relay_log': self.aa.relay_log, 'vlog': self.aa.vlog} if self.aa else None}

    def quit(self):
        self.done.set()

    # ---- the run ----
    def start_guest(self):
        self.guest = Guest(self.spec, self.console_port)
        self.guest.echo = True
        self.server = control.Server(self, control.socket_path(self.name))

    def boot_hmi(self):
        g, sp = self.guest, self.spec
        if g.wait_menu(cfg.boot.menu_wait):
            g.nm_bootstrap()
            self.server.ready.set()
            print('HMI ready (iDrive keys now drive the menu).', flush=True)
            if g.mirror:
                if cfg.mirror.autostart:
                    g.mirror.live()
                    print('Shadow mode: car state + controller events from %s now drive the HMI.' % sp.mirror_source, flush=True)
                else:
                    print('Shadow mode: waiting for `cic ctl mirror live`.', flush=True)
            if sp.app in APP_HELP:
                print(APP_HELP[sp.app], flush=True)

    def serve(self) -> int:
        g, sp = self.guest, self.spec
        print('booting the CIC%s ... console: nc localhost %d ; control: cic ctl%s ...  (socket %s)%s' % (
            ' (%s)' % sp.app if sp.app else '', self.console_port, '' if self.name == 'car' else ' --unit ' + self.name, self.server.path,
            '' if self.headless else '; type into the QEMU window (click it once if not focused).'), flush=True)
        if not g.boot_cic():
            print('boot failed')
            return 1
        threading.Thread(target=self.boot_hmi, daemon=True).start()
        if g.window:
            g.front()
            QemuKeySource(g.qkeys_path, self.server.keys, on_quit=self.done.set)
        try:
            while not self.done.is_set() and g.q.poll() is None:
                time.sleep(0.3)
        except KeyboardInterrupt:
            pass
        for n in list(self.server.keys.down):
            self.server.keys.release(n)
        return 0

    def finish(self):
        """end of the run: native-AA logs, the mirror report, then the machine, the helpers and the unit's guard report"""
        g, sp = self.guest, self.spec
        if g is None:
            return
        try:
            if sp.app == 'naa' and g.q.poll() is None:
                try:
                    got = naa_feature.pull_logs(g, os.path.join(sp.out, 'naa-logs'))
                    if got:
                        print('native AA logs copied to the Mac: %s' % ', '.join(got), flush=True)
                except Exception as e:
                    print('native AA log pull failed: %s' % e, flush=True)
            if g.mirror:
                filt = ''
                if g.q.poll() is None:
                    try:
                        filt = g.gsh('while read -r l; do case "$l" in *"MTP mirror"*|*"mirror answer"*|*"mirror:"*|*"err inject"*) echo "$l";; esac; done < /dev/shmem/mtp.log', 240)
                    except Exception:
                        pass
                self.mirror_report(g.mirror.stop(filt))
        finally:
            if self.server:
                self.server.close()
            g.stop()
            if self.aa:
                self.aa.stop()

    def mirror_report(self, rep: dict):
        import json
        m = mirror_feature.module()
        text = m.report_text(rep)
        print(text, flush=True)
        base = self.guest.mirror.br.out
        with open(base + '.report.json', 'w') as f:
            json.dump(rep, f, indent=1)
        with open(os.path.join(self.spec.out, 'mirror-report.txt'), 'w') as f:
            f.write(text + '\n')
        print('mirror session: %s (+ .report.json)' % base, flush=True)


def run(name: str = 'car', profile: str = paths.DEFAULT_PROFILE, headless: bool = False, app: str | None = None, naa_conf: str | None = None,
        mirror: str = '', fresh: bool = False, snapshot_mode: str = 'auto', watchdog: str = 'car', ephemeral: bool = False,
        out: str | None = None, image: str | None = None) -> int:
    """start a unit and serve it until it is quit; returns the exit status"""
    if naa_conf and app != 'naa':
        raise SystemExit('--naa-conf needs --app naa')
    if mirror and app != 'mirror':
        raise SystemExit('--mirror needs --app mirror')
    if app == 'mirror' and not mirror:
        raise SystemExit('--app mirror needs --mirror car|SOURCE[,SOURCE...]')
    if naa_conf:
        if not os.path.isfile(naa_conf):
            raise SystemExit('--naa-conf %s: no such file' % naa_conf)
        naa_conf = os.path.abspath(naa_conf)
    ifs = os.path.abspath(image or paths.image(IMAGES[app]))
    if not os.path.isfile(ifs):
        raise SystemExit('image %s is missing: build it with `cic image build %s`' % (ifs, BUILD_HINT[app]))
    qemu_bin = paths.QEMU_BIN
    if not os.path.isfile(qemu_bin):
        raise SystemExit('QEMU %s is missing: build it with `cic qemu build`' % qemu_bin)
    out = os.path.abspath(out) if out else os.path.join(paths.RUNS, 'run', time.strftime('%Y%m%dT%H%M%S'))
    os.makedirs(out, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))        # kill/pkill: still run the finally blocks (QEMU, relay, sink)
    with open(ifs, 'rb') as f:
        has_unit_stack = b'etc/hddmgr.conf' in f.read()            # only the unit image carries the car's HDD/flash/network stack
    unit = units.Unit(name, prof=profile, fresh=fresh, ephemeral=ephemeral) if has_unit_stack else None
    spec = Spec(ifs=ifs, qemu=qemu_bin, out=out, window=not headless, unit=unit, snapshot=snapshot_mode, app=app, watchdog=watchdog,
                naa_conf=naa_conf, mirror_source=mirror)
    aa = None
    sess = None
    try:
        if unit:
            ports = unit.start()
            if not ephemeral:
                spec.state_path = unit.state                       # the settings state lives in the unit
            if not unit.meta['factory_done'] and not os.path.exists(unit.seed):
                unit.build_seed()
            spec.qextra += unit.qemu_args(factory=not unit.meta['factory_done'])
            console_port = ports['console']
            print(unit.banner(), flush=True)
        else:
            console_port = free_ports(1)[0]
            print('[cic] image %s has no unit stack (flash, HDD, network): no network, no persistent disks' % os.path.basename(ifs), flush=True)
        if app in ('naa', 'aa'):
            aa = aa_feature.AaHost(out, cfg.aa.phone_port)
            spec.qextra += aa.qemu_args()
        if app == 'naa':
            spec.naa_lines = naa_feature.lines_for(naa_conf)
        if app == 'mirror':
            spec.mirror = mirror_feature.session(mirror, os.path.join(out, 'mirror.mirror'))
            spec.qextra += spec.mirror.qemu_args()
        sess = Session(name, spec, aa, console_port, headless)
        sess.start_guest()
        return sess.serve()
    finally:
        if sess:
            sess.finish()
        elif aa:
            aa.stop()
        if unit:
            console = bytes(sess.guest.console).decode('latin1') if sess and sess.guest else ''
            unit.stop(console)
