#!/opt/homebrew/bin/python3.14
"""The non-phone acceptance suite, fast (emu/play-notes/snapshots.md).  EMULATOR ONLY.

  suite.py [--jobs 4] [--only accept,nav,...] [--out DIR]

Phase 1: the DEFINITIVE boot tests: one cold boot from scratch per configuration the suite uses (unit image; unit image with the
rehearsal's --netdelay 20; native-AA image).  Each checks the boot itself and saves the snapshot (cic-play.py --test boot).
Phase 2: every other test, up to --jobs at a time (never more than 4 qemu-system-sh4 machine-wide); each starts from its
configuration's snapshot.  Only the reboots that are a test's subject boot for real (wd-test kill's watchdog reset, the settings
test's restart, the installer rehearsal's resets and second session).  mirror, m5-run and wd-test use images of their own: their
first run ever makes their snapshot, later runs start from it.
Prints per-test wall clock and the suite total; logs and a summary.json in --out (default var/suite/<time>/).
No phone: --test naa / aa / aacpu are not part of it."""
import argparse, json, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '../../emulator')); import paths
EMU, ROOT = paths.EMU, paths.ROOT
PY = '/opt/homebrew/bin/python3.14' if os.path.exists('/opt/homebrew/bin/python3.14') else sys.executable

def cp(*a): return [PY, os.path.join(HERE, 'cic-play.py')] + list(a)
BOOT = [('boot', cp('--test', 'boot')), ('boot-rehearsal', cp('--test', 'boot', '--netdelay', '20')), ('boot-naa', cp('--test', 'boot', '--naa'))]
TESTS = [('rehearse', [PY, os.path.join(EMU, 'installer', 'rehearse.py'), 'full']),       # longest first
         ('naaconf', cp('--test', 'naaconf')), ('naaui', cp('--test', 'naaui')), ('nav', cp('--test', 'nav')),
         ('settings', cp('--test', 'settings')), ('mirror', cp('--test', 'mirror')), ('displayoff', cp('--test', 'displayoff')),
         ('accept', cp('--test', 'accept')), ('naaroute', cp('--test', 'naaroute')),
         ('wd-kill', [PY, os.path.join(HERE, 'wd-test.py'), 'kill', '--ifs', paths.image('cic.ifs')]),
         ('m5', [PY, os.path.join(HERE, 'm5-run.py')])]

def qemus(): return int(subprocess.run('pgrep -x qemu-system-sh4 | wc -l', shell=True, capture_output=True, text=True).stdout.strip() or 0)

def run_phase(items, jobs, out, tag, res):
    pend = list(items); run = {}
    while pend or run:
        for n, (p, t0, f) in list(run.items()):
            if p.poll() is not None:
                f.close(); txt = open(os.path.join(out, n + '.log'), errors='replace').read()
                m = re.findall(r'^(\d+)/(\d+)$', txt, re.M) or re.findall(r'full: (\d+)/(\d+)', txt)
                if n == 'rehearse':           # its cic-play sessions log to the rehearsal's own file
                    try: txt += open(os.path.join(paths.RUNS, 'installer', '%s-%s-cicplay.txt' % (tag, n)), errors='replace').read()
                    except OSError: pass
                snap = re.findall(r'\[snapshot\] (restore|create|cold):', txt)
                r = res[n] = {'rc': p.returncode, 'wall_s': round(time.time() - t0), 'checks': '%s/%s' % m[-1] if m else None, 'boots': snap}
                if n == 'wd-kill':
                    try: w = json.load(open(os.path.join(paths.RUNS, 'wd-test', 'wd-%s-%s.json' % (tag, n)))); r['checks'] = 'resets %s, menu back %s s' % (w.get('resets'), w.get('menu_back_s'))
                    except (OSError, ValueError): pass
                print('%-15s rc=%s %4d s  %-10s boots %s' % (n, r['rc'], r['wall_s'], r['checks'], snap), flush=True); del run[n]
        while pend and len(run) < jobs and qemus() < 4:
            n, cmd = pend.pop(0); tg = '%s-%s' % (tag, n)
            if n == 'rehearse': cmd = cmd + ['--tag', tg]
            elif n == 'wd-kill': cmd = cmd + ['--tag', tg]
            else: cmd = cmd + ['--tag', tg, '--out', out]
            f = open(os.path.join(out, n + '.log'), 'w'); run[n] = (subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=HERE), time.time(), f)
            time.sleep(2)
        time.sleep(1)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--only', default=''); ap.add_argument('--out', default='')
    ap.add_argument('--tag', default='Q' + time.strftime('%H%M'))
    a = ap.parse_args()
    out = a.out or os.path.join(paths.SUITE, time.strftime('%Y%m%dT%H%M%S')); os.makedirs(out, exist_ok=True)
    only = set(x for x in a.only.split(',') if x)
    res = {}; t0 = time.time()
    print('phase 1: definitive boot tests (cold boot from scratch, save the snapshots)', flush=True)
    run_phase([x for x in BOOT if not only or x[0] in only or 'boot' in only], a.jobs, out, a.tag, res); t1 = time.time()
    print('phase 2: tests from the snapshots', flush=True)
    run_phase([x for x in TESTS if not only or x[0] in only], a.jobs, out, a.tag, res)
    tot = time.time() - t0
    summ = {'phase1_s': round(t1 - t0), 'phase2_s': round(time.time() - t1), 'total_s': round(tot), 'jobs': a.jobs, 'tests': res}
    json.dump(summ, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    print('suite: phase 1 %d s, phase 2 %d s, total %d s (%.1f min); logs %s' % (t1 - t0, time.time() - t1, tot, tot / 60, out), flush=True)
    return 0 if all(r['rc'] == 0 for r in res.values()) else 1

if __name__ == '__main__':
    sys.exit(main())
