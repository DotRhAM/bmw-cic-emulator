"""What every acceptance test is built from: a `Test` that collects checks, and `Emu`, one `cic run` process driven only through
its control socket (the same interface a user has) and the unit API."""
import json
import os
import subprocess
import sys
import time

from .. import control, screen, unit as units
from ..qemu import wait_for_slot


class Emu:
    """one `cic run --headless` process; use as a context manager.  The run is up (HMI ready) inside the `with` block."""
    def __init__(self, test: 'Test', label: str, name: str, app: str | None = None, ephemeral: bool = True, fresh: bool = False,
                 snapshot: str = 'auto', env: dict | None = None, mirror: str = '', naa_conf: str | None = None, image: str | None = None,
                 watchdog: str = 'car', wait_ready: bool = True, slots: int | None = None, delete_unit: bool = True):
        self.test, self.name, self.ephemeral, self.delete_unit = test, name, ephemeral, delete_unit
        self.out = os.path.join(test.out, label)
        os.makedirs(self.out, exist_ok=True)
        cmd = [sys.executable, '-m', 'cic', 'run', name, '--headless', '--out', self.out, '--snapshot', snapshot, '--watchdog', watchdog]
        for flag, val in (('--app', app), ('--mirror', mirror), ('--naa-conf', naa_conf), ('--image', image)):
            if val:
                cmd += [flag, val]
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

    def alive(self, process: str = 'HmiMain') -> bool:
        return process in self.ctl.sh('/usr/bin/pidin', 150)


class Test:
    """checks of one test and where its files go"""
    def __init__(self, name: str, out: str, keep: bool = False, mode: str | None = None):
        self.name, self.out, self.keep, self.mode = name, out, keep, mode
        os.makedirs(out, exist_ok=True)
        self.checks: list = []
        self.result: dict = {'test': name}
        self.n = 0

    def C(self, name: str, ok, extra: str = ''):
        self.checks.append((name, bool(ok), extra))
        print('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra), flush=True)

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
        ok = bool(self.checks) and all(o for _, o, _ in self.checks)
        self.result.update(ok=ok, checks=self.checks)
        with open(os.path.join(self.out, 'result.json'), 'w') as f:
            json.dump(self.result, f, indent=1)
        print('%d/%d' % (sum(1 for _, o, _ in self.checks if o), len(self.checks)), flush=True)
        return 0 if ok else 1
