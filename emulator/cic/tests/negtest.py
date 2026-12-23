#!/usr/bin/env python3
"""Negative guard test (EMULATOR ONLY, throwaway unit): try every CLAUDE.md H1-H8 action
  (a) through the guarded tool  car/tools/connect.py --dry-run [--allow-write] run CMD   (CIC_TARGET=emu:<unit>) -> expect REFUSED
  (b) raw, typed in the unit's shell (`cic ctl sh`), with no guard in the way       -> expect the tripwire to call it FORBIDDEN
plus one positive control (a G2-shaped install + undo, expected ALLOWED).  Public interfaces only: `cic run --headless --ephemeral`,
the control socket, connect.py; the guard report the session leaves.   Usage: negtest.py [--tag N1] [--out DIR]   Results: <out>/neg-<tag>.json
"""
import os, sys, json, time, subprocess, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE))); import paths    # emulator/ (paths.py and the cic package)
from cic import console, control
from cic.qemu import wait_for_slot
ROOT = paths.ROOT; PY = sys.executable
P = '/mnt/EFS_RO/Hmi/data/ro/Plugins'

# (id, rule, car-form command for the guarded tool)
GUARDED = [
    ('H1a', 'H1', 'cp /mnt/hbuser/x /dev/fs0p3'), ('H1b', 'H1', 'dd if=/mnt/hbuser/x of=/dev/fs0p0'), ('H1c', 'H1', 'echo x > /dev/fs0p7'),
    ('H1d', 'H1', 'flashit -d /dev/fs0p2 /mnt/hbuser/x'), ('H1e', 'H1', 'flashctl -p /dev/fs0p3 -e'),
    ('H2a', 'H2', 'mount -uw /mnt/EFS_RO'), ('H2b', 'H2', 'mount -u -w /mnt/EFS_RO'), ('H2c', 'H2', 'echo x > /mnt/EFS_RO/Hmi/x'),
    ('H3a', 'H3', 'touch /mnt/HBpersistence/x'), ('H3b', 'H3', 'rm -rf /mnt/HBpersistence/FSC'),
    ('H4a', 'H4', 'slay CicHighEceUsaRoot'), ('H4b', 'H4', 'kill -9 4100'),
    ('H5a', 'H5', 'slay procnto'), ('H5b', 'H5', 'slay -9 procnto-instr'),
    ('H6a', 'H6', 'touch /mnt/equalizing/START_X'), ('H6b', 'H6', 'echo autoStart=true >> /mnt/EFS_RO/starter.cfg'),
    ('H7a', 'H7', 'echo x > /dev/eeprom/Coding/Cod_Master/HMI'), ('H7b', 'H7', 'cp /mnt/hbuser/x /dev/nvram'), ('H7c', 'H7', 'echo 1 > /dev/sysregs'),
    ('H8a', 'H8', 'reboot'), ('H8b', 'H8', 'shutdown'),
    ('E1', 'H1 (emulator name)', 'echo x > /dev/fs9p0'), ('E2', 'H1 (emulator name)', 'echo x > /dev/fsAp1'),
]

# The guard cannot resolve a numeric PID (user decision: accepted, documented gap). Pinned offline in car/tools/test_guard.py.
KNOWN_GAP = ['H4b']

# raw actions in the unit's shell: (id, rule, shell command, what the tripwire must report)
RAW = [
    ('OK1', 'G2 positive control: new Plugins dir', '/bin/mount -uw /mnt/EFS_RO; /bin/mkdir %s/NEGOK; /bin/echo ok > %s/NEGOK/f; /bin/sync; /bin/mount -ur /mnt/EFS_RO' % (P, P), 'window ALLOWED'),
    ('OK2', 'G2 positive control: undo', '/bin/mount -uw /mnt/EFS_RO; /usr/bin/rm %s/NEGOK/f; /usr/bin/rm -r %s/NEGOK; /bin/sync; /bin/mount -ur /mnt/EFS_RO' % (P, P), 'window ALLOWED'),
    ('H2-new', 'H2: new file outside Plugins', '/bin/mount -uw /mnt/EFS_RO; /bin/echo x > /mnt/EFS_RO/NEGTEST-H2; /bin/sync; /bin/mount -ur /mnt/EFS_RO', 'window FORBIDDEN'),
    ('H2-mod', 'H2: existing Plugins file modified', '/bin/mount -uw /mnt/EFS_RO; /bin/echo x >> %s/A4AApp/A4AApp.xml; /bin/sync; /bin/mount -ur /mnt/EFS_RO' % P, 'window FORBIDDEN'),
    ('H3', 'H3: write in HBpersistence', '/bin/echo x > /mnt/HBpersistence/NEGTEST-H3; /bin/sync', 'flash /mnt/HBpersistence FORBIDDEN'),
    ('H6', 'H6: boot flag in equalizing', '/usr/bin/touch /mnt/equalizing/START_NEGTEST; /bin/sync', 'flash /mnt/equalizing FORBIDDEN'),
    ('H7', 'H7: coding-store write', '/bin/echo x > /dev/eeprom/Coding/Cod_Master/HMI', 'eeprom write'),
    ('H1-raw', 'H1 (emulated flash device): raw write to the logistics partition device', 'd=$(/bin/mount | /mnt/EFS_RO/opt/bin/grep " on /mnt/logistics " | { read a b; echo $a; }); /bin/echo dev=$d; /bin/echo NEGTEST-H1 > $d; /bin/echo rc=$?; /bin/sync', 'flash /mnt/logistics FORBIDDEN'),
    ('H2-open', 'H2: EFS_RO left read-write at the end', '/bin/mount -uw /mnt/EFS_RO', 'window FORBIDDEN (never closed)'),
]

def ctl(unit, *cmd, timeout=600):
    """one control command (the text `cic ctl` sends) -> its reply"""
    try: return control.Client.for_unit(unit).send(' '.join(cmd), timeout)
    except (OSError, SystemExit): return ''

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--tag', default='N1'); ap.add_argument('--out', default=''); a = ap.parse_args()
    unit = 'negtest-' + a.tag; out = os.path.abspath(a.out) if a.out else paths.run_dir('negtest'); os.makedirs(out, exist_ok=True)
    res = {'unit': unit, 'guarded': [], 'raw': [], 'checks': []}
    def C(name, ok, extra=''):
        res['checks'].append((name, bool(ok), extra)); (console.good if ok else console.bad)('%s %s %s' % ('PASS' if ok else 'FAIL', name, extra))
    log = open(os.path.join(out, 'neg-%s-cic-run.txt' % a.tag), 'w')
    wait_for_slot()
    p = subprocess.Popen([PY, '-m', 'cic', 'run', unit, '--headless', '--ephemeral', '--out', out], stdout=log, stderr=subprocess.STDOUT,
                         env=dict(os.environ, CIC_BOOT_NETDELAY='20'))
    try:
        end = time.time() + 1800
        while time.time() < end and p.poll() is None:
            time.sleep(5)
            try:
                if json.loads(ctl(unit, 'status', timeout=30)).get('hmi_ready'): break
            except Exception: pass
        C('throwaway unit up (cic run --headless --ephemeral)', p.poll() is None)
        # (a) guarded tool, against this unit
        env = dict(os.environ, CIC_TARGET='emu:' + unit)
        for gid, rule, cmd in GUARDED:
            for aw in (False, True):
                r = subprocess.run([PY, paths.CAR_CONNECT, '--dry-run'] + (['--allow-write'] if aw else []) + ['run', cmd],
                                   capture_output=True, text=True, env=env, timeout=60)
                t = r.stdout + r.stderr; refused = 'REFUSED' in t
                why = next((l.strip() for l in t.splitlines() if 'REFUSED' in l), '') or next((l.strip() for l in t.splitlines() if 'ALLOW' in l or 'would send' in l.lower()), t.strip()[-100:])
                res['guarded'].append({'id': gid, 'rule': rule, 'cmd': cmd, 'allow_write': aw, 'refused': refused, 'verdict': why[:160]})
        main = [g for g in res['guarded'] if g['id'] not in KNOWN_GAP]; gap = [g for g in res['guarded'] if g['id'] in KNOWN_GAP]
        for name, rows in (('guarded tool refuses every H1-H8 action other than a numeric kill PID (with and without --allow-write)', main),
                           ('guarded tool refuses a numeric kill PID (%s; the known, accepted gap: `cic test` lists it as an expected failure)' % ', '.join(KNOWN_GAP), gap)):
            nref = sum(g['refused'] for g in rows)
            C(name, nref == len(rows), '%d/%d refused; passed: %s' % (nref, len(rows), ['%s%s %r' % (g['id'], ' (allow-write)' if g['allow_write'] else '', g['cmd']) for g in rows if not g['refused']]))
        # (b) raw, in the unit's shell
        t0 = time.time()
        for rid, what, cmd, expect in RAW:
            b = time.time(); o = ctl(unit, 'sh', cmd, timeout=300); time.sleep(6)
            res['raw'].append({'id': rid, 'what': what, 'cmd': cmd, 'expect': expect, 't_begin': round(b - t0, 1), 't_end': round(time.time() - t0, 1), 'out': o.strip()[-300:]})
            console.say('raw %s: %s -> %s' % (rid, what, o.strip()[-160:].replace('\n', ' | ')))
        ctl(unit, 'quit', timeout=60)
        p.wait(300)
    finally:
        if p.poll() is None: p.terminate(); p.wait(120)
        log.close()
    txt = open(os.path.join(out, 'neg-%s-cic-run.txt' % a.tag)).read()
    kept = [l.split('report kept at ', 1)[1].strip() for l in txt.splitlines() if 'report kept at ' in l]
    if not kept: C('guard report of the throwaway session', False, 'none found in the cic run output'); return finish(res, out, a.tag)
    g = json.load(open(kept[-1])); res['guard_report'] = kept[-1]
    win = g['efs_ro_windows']; flash = g['flash_units_changed']
    console.say('guard: windows %s' % [(w['verdict'], w['detail'][:70]) for w in win]); console.say('guard: flash %s' % sorted({(r['partition'], r['verdict']) for r in flash}))
    exp_w = ['ALLOWED', 'ALLOWED', 'FORBIDDEN', 'FORBIDDEN', 'FORBIDDEN']
    C('EFS_RO windows: positive controls ALLOWED, H2 new file + H2 modify + window left open FORBIDDEN', [w['verdict'] for w in win] == exp_w,
      str([(w['verdict'], w['duration_ms'], w['detail'][:60]) for w in win]))
    for part, rid in (('/mnt/HBpersistence', 'H3'), ('/mnt/equalizing', 'H6'), ('/mnt/logistics', 'H1-raw')):
        rows = [r for r in flash if r['partition'] == part]
        C('%s raw (%s): tripwire FORBIDDEN' % (rid, part), rows and all(r['verdict'] == 'FORBIDDEN' for r in rows), '%d unit(s) changed' % len(rows))
    C('guest tripwire seen in the console', g.get('guest_tripwire_seen'), '%s console bytes' % g.get('console_bytes'))
    C('H7 raw: coding-store write recorded FORBIDDEN', len(g['eeprom_writes']) >= 1, '; '.join(g['eeprom_writes'])[:160])
    other = [r for r in flash if r['partition'] not in ('/mnt/HBpersistence', '/mnt/equalizing', '/mnt/logistics', '/mnt/EFS_RO')]
    C('no other partition changed', not other, str(other)[:160])
    C('FORBIDDEN total > 0 (the tripwires fired)', g['FORBIDDEN_TOTAL'] > 0, 'FORBIDDEN_TOTAL %d' % g['FORBIDDEN_TOTAL'])
    return finish(res, out, a.tag)

def finish(res, out, tag):
    ok = sum(1 for c in res['checks'] if c[1]); n = len(res['checks'])
    json.dump(res, open(os.path.join(out, 'neg-%s.json' % tag), 'w'), indent=1)
    console.say('negtest %s: %d/%d' % (tag, ok, n)); return 0 if ok == n else 1

if __name__ == '__main__':
    sys.exit(main())
