"""What every acceptance test is built from: a `Test` that collects checks, and `Emu`, one `cic run` process driven only through
its control socket (the same interface a user has) and the unit API."""
import json
import os
import re
import subprocess
import sys
import time

from .. import console, control, screen, unit as units
from ..features import apps as apps_feature
from ..qemu import free_ports, wait_for_slot


APPS_ENTRY = 'enter w20 left w8 rot+2 w2 s:list enter w12'      # CD/Multimedia -> the platform's entry "Apps"


class Emu:
    """one `cic run --headless` process; use as a context manager.  The run is up (HMI ready) inside the `with` block."""
    def __init__(self, test: 'Test', label: str, name: str, enable_apps: bool = False, ephemeral: bool = True, fresh: bool = False,
                 snapshot: str = 'auto', env: dict | None = None, shadow: str = '', aa_conf: str | None = None, image: str | None = None,
                 watchdog: str = 'car', wait_ready: bool = True, slots: int | None = None, delete_unit: bool = True, phone: bool = False,
                 profile: str | None = None):
        self.test, self.name, self.ephemeral, self.delete_unit = test, name, ephemeral, delete_unit
        self.out = os.path.join(test.out, label)
        os.makedirs(self.out, exist_ok=True)
        cmd = [sys.executable, '-m', 'cic', 'run', name, '--headless', '--out', self.out, '--snapshot', snapshot, '--watchdog', watchdog]
        for flag, val in (('--shadow', shadow), ('--aa-conf', aa_conf), ('--image', image)):
            if val:
                cmd += [flag, val]
        if profile:
            cmd += ['--profile', profile]
        if enable_apps:
            cmd.append('--enable-apps')
            if not phone:                 # never the phone's forward on 5277: a free port nobody listens on (no session can start)
                env = dict({'CIC_AA_PHONE_PORT': str(free_ports(1)[0])}, **(env or {}))
        if ephemeral:
            cmd.append('--ephemeral')
        if fresh:
            cmd.append('--fresh')
        self.cmd, self.env, self.wait_ready, self.slots = cmd, dict(os.environ, **(env or {})), wait_ready, slots
        self.log_path = os.path.join(self.out, 'cic-run.log')
        self.proc = None
        self.ctl: control.Client = None

    def __enter__(self) -> 'Emu':
        if not wait_for_slot(self.slots):
            raise RuntimeError('no free QEMU slot')
        self.log = open(self.log_path, 'w')
        self.proc = subprocess.Popen(self.cmd, stdout=self.log, stderr=subprocess.STDOUT, env=self.env)
        self.ctl = self._connect()
        if self.wait_ready and not self.ctl.wait_ready():
            raise RuntimeError('unit %s did not become ready (see %s)' % (self.name, self.log_path))
        return self

    def _connect(self, secs: float = 5400) -> control.Client:
        end = time.time() + secs
        while time.time() < end and self.proc.poll() is None:
            try:
                return control.Client(control.locate(self.name))
            except SystemExit:
                time.sleep(1)
        raise RuntimeError('unit %s did not start (see %s)' % (self.name, self.log_path))

    def __exit__(self, *exc):
        self.quit()

    def quit(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.ctl.send('quit', 30)
            except Exception:
                pass
            try:
                self.proc.wait(180)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(60)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        if getattr(self, 'log', None):
            self.log.close()
            self.log = None
        if not self.ephemeral and self.delete_unit and not self.test.keep:
            try:
                units.delete(self.name)
            except SystemExit:
                pass

    # -- helpers shared by the tests --
    def shot(self, name: str) -> str:
        p = self.ctl.shot(name)
        if not p:
            raise RuntimeError('screenshot %s failed' % name)
        return p

    def settle(self, name: str, ref: str | None, quiet: float = 4, cap: float = 90) -> str:
        return screen.settle(self.ctl.shot, name, ref, quiet, cap)

    def settle_big(self, name: str, ref: str, minpx: int, cap: float = 150, quiet: float = 4) -> str:
        return screen.settle_big(self.ctl.shot, name, ref, minpx, cap, quiet)

    def nav(self, seq: str, tag: str = 'nav'):
        """key sequence: rot+N / rot-N, key names, wN (wait N s), s:NAME (screenshot)"""
        for c in seq.replace(',', ' ').split():
            if c.startswith('rot'):
                self.ctl.rot(int(c[3:]))
                time.sleep(2)
            elif c.startswith('w') and c[1:].replace('.', '').isdigit():
                time.sleep(float(c[1:]))
            elif c.startswith('s:'):
                self.ctl.shot('%s-%s' % (tag, c[2:]))
            else:
                self.ctl.key(c)
                time.sleep(2)

    # -- the platform's Apps entry (--enable-apps) --
    def app_slots(self) -> list[tuple[int, str, str]]:
        """(slot, name, title) of the declared apps in slot order = the rows of the Apps list.  The first call waits for the
        supervisor's first complete scan ("apps: scan complete"): it declares apps one at a time and runs each app's --settings
        program in between, so a read during the scan sees only part of the list."""
        if not getattr(self, '_scanned', False):
            if not self.ctl.wait_line('apps: scan complete', 300, 0):
                raise RuntimeError('the supervisor did not finish its first app scan (see %s)' % self.log_path)
            self._scanned = True
        p = self.ctl.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60)
        return [(int(a), b, c) for a, b, c in re.findall(r'^slot (\d+) name="([^"]*)" title="([^"]*)"', p.replace('\r', ''), re.M)]

    def app_rows(self) -> list[str]:
        return [n for _, n, _ in self.app_slots()]

    def slot(self, name: str) -> str:
        """the app's line in the supervisor's shared memory, '' when it is not declared"""
        p = self.ctl.sh('/mnt/hbuser/cicapps/bin/cicprobe apps', 60).replace('\r', '')
        return next((l + ' ' for l in p.splitlines() if ' name="%s" ' % name in l), '')

    def app_pid(self, name: str) -> int:
        """the running app's pid from its slot (a console line can be cut); raises when it does not run: kill 0 would end the shell"""
        m = re.search(r' pid=([1-9]\d*) ', self.slot(name))
        if not m:
            raise RuntimeError('%s is not running: %s' % (name, self.slot(name)))
        return int(m.group(1))

    def shim_lines(self) -> list[str]:
        return [l.strip() for l in self.ctl.sh('/bin/cat /dev/shmem/cicapps-shim.log', 120).replace('\r', '\n').splitlines() if l.startswith('SHIM ')]

    def to_app(self, name: str, tag: str = 'nav'):
        """from the HMI main menu to the app's page: CD/Multimedia (the HMI may reopen the plugin's last page by itself), the entry
        "Apps"; with one app that is its page, with several a list whose row (slot order) is chosen"""
        slots = self.app_slots()
        if not any(n == name for _, n, _ in slots):              # restored from a snapshot taken before the supervisor declared it
            self.ctl.wait_line('app %s: declared in slot' % name, 120, 0)
            slots = self.app_slots()
        rows = [n for _, n, _ in slots]
        slot, title = next((k, t) for k, n, t in slots if n == name)
        # start from the main menu, confirmed: under load an earlier MENU may not have taken effect yet, and the Enter below would then
        # press the focused row of an app page (a setting) instead of opening CD/Multimedia
        self.ctl.key('MENU')
        self.ctl.wait_quiet(4)
        n0 = len(self.shim_lines())
        ref = self.shot('%s-main' % tag)
        self.ctl.key('enter')
        self.settle('%s-cd' % tag, ref, 4, 20)
        new = self.shim_lines()[n0:]
        rend = [l for l in new if l.startswith('SHIM render')]
        if not rend:
            self.nav(APPS_ENTRY.split(' ', 2)[2], tag)            # on CD/Multimedia: Left, the entry, Enter
            if len(rows) == 1:
                return
        elif len(rows) == 1 or ('SHIM Open %s %d' % (title, slot) in new and rend[-1].startswith('SHIM render app page')):
            return                                                # the reopened page is this app's
        elif not rend[-1].startswith('SHIM render page'):
            self.nav('BACK w6', tag)                               # another app's page: back to the list
        r = rows.index(name)
        for attempt in range(2):                                  # a key lost under load: the row press is confirmed by the shim's log
            n1 = len(self.shim_lines())
            self.nav(('rot-4 w1 rot+%d w1 ' % r if r else 'rot-4 w1 ') + 'enter w8 s:%s' % name, tag)
            new = self.shim_lines()[n1:]
            if not any(l.startswith('SHIM render app page') for l in new):
                self.ctl.wait_quiet(4)                            # a slow HMI: let the screen settle, then read the log again
                new = self.shim_lines()[n1:]
            if any(l.startswith('SHIM render app page') for l in new):
                return
            console.warn('to_app %s: no app page after the row press (attempt %d): %s' % (name, attempt + 1, ' | '.join(new[-4:])))
            rend = [l for l in new if l.startswith('SHIM render')]
            if new and not (rend and re.match(r'SHIM render page \d+ apps', rend[-1])):
                return                                            # not on the list (e.g. a setting was pressed): never press again

    def alive(self, process: str = 'HmiMain') -> bool:
        return process in self.ctl.sh('/usr/bin/pidin', 150)


class Test:
    """checks of one test and where its files go"""
    def __init__(self, name: str, out: str, keep: bool = False, mode: str | None = None):
        self.name, self.out, self.keep, self.mode = name, out, keep, mode
        os.makedirs(out, exist_ok=True)
        self.checks: list = []
        self.skipped: list = []
        self.left_out = apps_feature.apppkg().available()[1]          # apps this run goes without (car/platform/apppkg.py)
        self.result: dict = {'test': name}
        self.n = 0

    def C(self, name: str, ok, extra: str = ''):
        self.checks.append((name, bool(ok), extra))
        (console.good if ok else console.bad)('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra))

    def skip(self, app: str, what: str) -> bool:
        """True when APP is left out: WHAT (checks that need it) is then reported as skipped, not run"""
        if app not in self.left_out:
            return False
        self.skipped.append((what, app))
        console.warn('SKIP %s: skipped: app %s left out' % (what, app))
        return True

    def emu(self, label: str | None = None, **kw) -> Emu:
        """a `cic run` of this test; own unit name so tests never meet: <test>-<n>-<pid>"""
        self.n += 1
        label = label or 'run%d' % self.n
        name = kw.pop('name', None) or '%s-%d-%d' % (self.name, self.n, os.getpid())
        return Emu(self, label, name, **kw)

    def save(self, name: str, text: str) -> str:
        with open(os.path.join(self.out, name), 'w') as f:
            f.write(text)
        return text

    def finish(self) -> int:
        ok = bool(self.checks or self.skipped) and all(o for _, o, _ in self.checks)
        self.result.update(ok=ok, checks=self.checks, skipped=self.skipped)
        with open(os.path.join(self.out, 'result.json'), 'w') as f:
            json.dump(self.result, f, indent=1)
        console.say('%d/%d' % (sum(1 for _, o, _ in self.checks if o), len(self.checks)))
        return 0 if ok else 1
