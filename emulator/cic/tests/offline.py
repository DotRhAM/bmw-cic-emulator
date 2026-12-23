"""Tests that need no emulator: the guard's offline regression tests and the machine audits of the built car binaries."""
import os
import subprocess
import sys

import paths

from .. import console
from .harness import Test


def _unittest(t: Test, label: str, path: str) -> None:
    r = subprocess.run([sys.executable, path, '-v'], capture_output=True, text=True, cwd=paths.ROOT)
    console.say(r.stderr[-4000:])
    last = (r.stderr.strip().splitlines() or ['?'])
    ran = next((l for l in last if l.startswith('Ran ')), '?')
    t.C('%s (%s, %s)' % (label, ran, last[-1]), r.returncode == 0)


def run_guard(t: Test) -> int:
    """connect.py's guard, offline: every known bypass refused, every flow of the project's own tools allowed, transports guarded alike"""
    _unittest(t, 'car/tools/test_guard.py: bypasses refused, legitimate flows allowed, known gap pinned', os.path.join(paths.CAR_TOOLS, 'test_guard.py'))
    _unittest(t, 'car/tools/test_connect_ssh.py: one guard for ssh and telnet, G1, transport selection', os.path.join(paths.CAR_TOOLS, 'test_connect_ssh.py'))
    return t.finish()


AUDITS = [
    ('helpers', os.path.join(paths.CAR_PLATFORM, 'audit_helpers.py')),
    ('shim', os.path.join(paths.CAR_PLATFORM, 'audit_shim.py')),
    ('route', os.path.join(paths.CAR_AA, 'audit_route.py')),
    ('p_mirror', os.path.join(paths.CAR_MIRROR, 'audit_p_mirror.py')),
]


def run_audits(t: Test) -> int:
    """the machine audits of the built car binaries (the builds run them too); every PASS/FAIL line is a check"""
    for name, path in AUDITS:
        if name == 'route' and t.skip('aa', 'route audit'):
            continue
        r = subprocess.run([sys.executable, '-I', path], capture_output=True, text=True, cwd=paths.ROOT)
        t.save('audit_%s.txt' % name, r.stdout + r.stderr)
        for line in r.stdout.splitlines():
            line = line.strip()
            if line.startswith(('PASS', 'FAIL')):
                t.C('%s: %s' % (name, line[5:].strip()), line.startswith('PASS'))
        t.C('%s audit: %s' % (name, (r.stdout.strip().splitlines() or ['no output'])[-1]), r.returncode == 0)
    return t.finish()
