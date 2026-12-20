"""`cic test`: runs the acceptance tests.  Boot tests first (one cold boot from scratch per configuration, each saves the snapshot the
other tests of that configuration start from), then every other test, up to --jobs at a time and never more than the machine-wide QEMU
limit.  Prints wall time per test and in total; logs and summary.json go to var/runs/suite/<time>/."""
import json
import os
import re
import subprocess
import sys
import time

import paths

from .config import cfg
from .qemu import running_machines
from .tests import REGISTRY


def _launch(name: str, out: str, keep: bool, mode: str | None):
    cmd = [sys.executable, '-m', 'cic.tests', name, '--out', os.path.join(out, name)] + (['--keep'] if keep else []) + (['--mode', mode] if mode and name == 'watchdog' else [])
    log = open(os.path.join(out, name + '.log'), 'w')
    return subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log


def _snapshots(out: str, name: str) -> list[str]:
    """what each `cic run` of the test did with snapshots (restore, create or cold)"""
    found = []
    base = os.path.join(out, name)
    for root, _, files in os.walk(base):
        for name in files:
            if name.endswith(('cic-run.log', 'cic-run.txt')):
                with open(os.path.join(root, name), errors='replace') as f:
                    found += re.findall(r'\[snapshot\] (restore|create|cold):', f.read())
    return found


def _run_phase(names: list[str], jobs: int, out: str, keep: bool, mode: str | None, res: dict):
    pending, running = list(names), {}
    while pending or running:
        for n, (p, t0, log) in list(running.items()):
            if p.poll() is None:
                continue
            log.close()
            with open(os.path.join(out, n + '.log'), errors='replace') as f:
                txt = f.read()
            m = re.findall(r'^(\d+)/(\d+)$', txt, re.M)
            r = res[n] = {'rc': p.returncode, 'wall_s': round(time.time() - t0), 'checks': '%s/%s' % m[-1] if m else None, 'boots': _snapshots(out, n)}
            print('%-15s rc=%s %4d s  %-8s boots %s' % (n, r['rc'], r['wall_s'], r['checks'], r['boots']), flush=True)
            del running[n]
        while pending and len(running) < jobs and running_machines() < cfg.qemu.max_machines:
            n = pending.pop(0)
            p, log = _launch(n, out, keep, mode)
            running[n] = (p, time.time(), log)
            time.sleep(2)                                      # staggered: units claim their port slots one after the other
        time.sleep(1)


def run(names: list[str], jobs: int = 4, phone: bool = False, keep: bool = False, mode: str | None = None) -> int:
    unknown = [n for n in names if n not in REGISTRY]
    if unknown:
        print('unknown test(s): %s\navailable: %s' % (', '.join(unknown), ', '.join(REGISTRY)))
        return 2
    needs_phone = [n for n in names if REGISTRY[n][2] == 'phone']
    if needs_phone and not phone:
        print('%s need the phone: add --phone (adb forward tcp:5277 tcp:5277 first)' % ', '.join(needs_phone))
        return 2
    chosen = names or [n for n, (_, _, kind) in REGISTRY.items() if kind != 'phone' or phone]
    out = os.path.join(paths.SUITE, time.strftime('%Y%m%dT%H%M%S'))
    os.makedirs(out, exist_ok=True)
    boots = [n for n in chosen if REGISTRY[n][2] == 'boot']
    # explicitly named tests that need a snapshot still start from it when one exists, else they make it (their first run)
    rest = [n for n in chosen if REGISTRY[n][2] != 'boot']
    res: dict = {}
    t0 = time.time()
    if boots:
        print('boot tests (cold boot from scratch, save the snapshots)', flush=True)
        _run_phase(boots, jobs, out, keep, mode, res)
    t1 = time.time()
    if rest:
        print('tests (from the snapshots)', flush=True)
        _run_phase(rest, jobs, out, keep, mode, res)
    total = time.time() - t0
    summary = {'boot_s': round(t1 - t0), 'tests_s': round(time.time() - t1), 'total_s': round(total), 'jobs': jobs, 'tests': res}
    with open(os.path.join(out, 'summary.json'), 'w') as f:
        json.dump(summary, f, indent=1)
    print('suite: boot tests %d s, tests %d s, total %d s (%.1f min); logs %s' % (t1 - t0, time.time() - t1, total, total / 60, out), flush=True)
    return 0 if res and all(r['rc'] == 0 for r in res.values()) else 1
