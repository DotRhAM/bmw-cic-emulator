"""`cic car coding set` against an emulated unit: write coding back through fake-eeprom and prove it, with no car risk.  Runs on the
default f13-us profile (synthetic coding), so a clean clone runs it without a car or a dump.  Checks: an offline encode round-trip
(decode -> encode a change -> decode, only the targeted field moves, lengths preserved, set-back is byte-identical); then, on a running
unit, one field (COUNTRY us -> ece) set through coding_set: only that field changed, the car's own codingtool reads it too, the HMI is
still alive with no reset; what must be refused is refused.  Then the emulator is quit and the same unit started again: the field is
still set, and the HMI comes up on it.  Last, the image's coding is made to differ from what
the unit was filled from (a changed profile): the next boot takes the image's coding again."""
import os

from .. import car, coding, unit as units
from ..screen import nonblack
from .harness import Test

CODINGTOOL = '/mnt/EFS_RO/opt/bin/codingtool'
CAPTURE = os.path.join(car.paths.PRIVATE, 'captures', 'car-20261222', 'coding')


def _roundtrip(t: Test, files: dict, model: list, where: str):
    """decode -> encode a change -> decode: only the targeted field moves, lengths are kept, and setting it back is byte-identical"""
    before = coding.decode(files, model)
    bn = {r['name']: r for r in before}
    new = coding.encode(files, model, {'COUNTRY': 'ece', 'NAVI_VARIANTE': 1})
    d = coding.diff(before, coding.decode(new, model))
    t.C('offline round-trip (%s): only COUNTRY and NAVI_VARIANTE move' % where,
        {x['name'] for x in d} == {'COUNTRY', 'NAVI_VARIANTE'}, str([x['name'] for x in d]))
    t.C('offline round-trip (%s): block lengths are preserved' % where,
        all(len(files[b]) == len(new[b]) for b in files))
    back = coding.encode(new, model, {'COUNTRY': bn['COUNTRY']['value'], 'NAVI_VARIANTE': bn['NAVI_VARIANTE']['value']})
    t.C('offline round-trip (%s): setting the fields back is byte-identical' % where, back == files)


def run(t: Test) -> int:
    model = coding.load_model()

    # 1. offline encode coverage: the captures dir when present (a real car's coding), else skipped; the live read below covers a clean clone
    if os.path.isdir(CAPTURE):
        _roundtrip(t, coding.read_dir(CAPTURE), model, 'capture')

    name = 'coding-set-%d' % os.getpid()
    try:
        _set(t, name, model)
        _restarted(t, name, model)
    finally:
        if not t.keep:
            try:
                units.delete(name)
            except SystemExit:
                pass
    return t.finish()


def _started(e) -> car.Unit:
    if not e.ctl.wait_line('UNIT-INETD-UP', 240, 0):     # FTP/inetd comes up a while after HMI-ready
        raise RuntimeError('inetd/FTP did not come up (see %s)' % e.log_path)
    return car.Unit('emu:' + e.name)


def _set(t: Test, name: str, model: list):
    with t.emu(name=name, ephemeral=False, delete_unit=False) as e:      # default profile f13-us
        c = e.ctl
        u = _started(e)
        target = 'emu:' + name

        files = car.read_coding(u)
        t.C('all six Cod_Master files read over FTP', sorted(files) == sorted(coding.BLOCKS), '%d read' % len(files))
        _roundtrip(t, files, model, 'live read')

        before = coding.decode(files, model)
        bn = {r['name']: r for r in before}
        t.C('COUNTRY starts at us (the f13-us synthetic coding)', bn['COUNTRY']['alias'] == 'us', coding.show_alias(bn['COUNTRY']))

        # 2. same-boot write of one cosmetic field through the public coding_set (the `cic car coding set` path)
        rc = car.coding_set(target, ['COUNTRY=ece'], yes=True)
        t.C('coding_set returned 0', rc == 0, 'rc=%d' % rc)

        after = coding.decode(car.read_coding(u), model)
        an = {r['name']: r for r in after}
        t.C('COUNTRY now reads ece (same boot)', an['COUNTRY']['alias'] == 'ece', coding.show_alias(an['COUNTRY']))

        # 3. only that field changed -- every other feature is byte-for-byte as before
        d = coding.diff(before, after)
        t.C('exactly one field changed, and it is COUNTRY', [x['name'] for x in d] == ['COUNTRY'], str([x['name'] for x in d]))

        # 4. the HMI survived the write (it read coding at boot and does not re-read): no reset
        t.C('HMI alive, no reset after the write', e.alive() and c.status()['resets'] == 0)

        # 5. the car's own codingtool, unmodified, reads the same
        said = c.sh(CODINGTOOL + ' get gSYSTEM_EINSTELLUNGEN fCOUNTRY', 60)
        t.C("the car's own codingtool reads ece too", 'vECE' in said and 'vUS' not in said, said.strip()[-90:])

        # 6. refused, with nothing written: another length; coding that is no longer what was read
        now = car.read_coding(u)
        for what, old, new in (('another length', now, dict(now, System_Adjustment=now['System_Adjustment'] + b'\x00')),
                               ('coding that changed since it was read', files, coding.encode(files, model, {'COUNTRY': 'japan'}))):
            refused = ''
            try:
                car.write_coding(u, old, new)
            except SystemExit as x:
                refused = str(x)
            t.C('refused: ' + what, 'refus' in refused and car.read_coding(u) == now, refused[-110:])

        # the car's own steps: never without the user at a terminal, and an entry for CIC-CHANGES.md without the values
        u.emu, refused = False, ''
        try:
            car.coding_apply(u, now, model, {'COUNTRY': 'japan'})
        except SystemExit as x:
            refused = str(x)
        u.emu = True
        t.C('a car is not written without a terminal', 'run it yourself in a terminal' in refused and car.read_coding(u) == now, refused[:90])
        log = os.path.join(t.out, 'changes.md')
        car.log_coding(['COUNTRY'], t.out, log)
        with open(log) as f:
            text = f.read()
        t.C('a change of the car is noted: what, backup, way back', all(x in text for x in ('coding changed: COUNTRY', '- Backup:', '- Rollback:')) and 'ece' not in text)

        # 7. many features in one run, and back
        many = {r['name']: r['value'] ^ 1 for r in after if r['block'] == 'HMI' and r['mask'] in (1, 2, 4, 8)}
        new = coding.encode(now, model, many)
        car.write_coding(u, now, new)
        ok = car.read_coding(u) == new
        car.write_coding(u, new, now)
        t.C('%d features in one run, and back' % len(many), ok and car.read_coding(u) == now)
        t.C('nothing of ours left on the unit', 'codewrite' not in c.sh('/bin/ls /dev/shmem', 30))
        t.before = before


def _restarted(t: Test, name: str, model: list):
    with t.emu(name=name, ephemeral=False, delete_unit=False) as e:
        c = e.ctl
        u = _started(e)
        t.C('second start: the unit kept its own coding store', 'UNIT-CODING-KEPT' in c.console_since(0))
        d = coding.diff(t.before, coding.decode(car.read_coding(u), model))
        t.C('after the restart COUNTRY is still ece and nothing else differs',
            [(x['name'], x['b_alias']) for x in d] == [('COUNTRY', 'ece')], str([x['name'] for x in d]))
        log = c.sh('/bin/cat /dev/shmem/eeprom.log', 60)
        t.C('the HMI read its coding from that store', 'backing=/mnt/hbuser/coding' in log and 'EEP read  System_Adjustment' in log)
        t.C('menu drawn with the changed coding', nonblack(e.shot('menu')) > 50000)
        t.C('HMI alive, no reset', e.alive() and c.status()['resets'] == 0)

        c.sh('echo old > /mnt/hbuser/coding/.seed/System_Adjustment; /bin/sync', 30)
        r = c.send('reset', 900)
        t.C('restart of the unit (IOC reset)', r.strip() == 'ok', r)
        t.C('changed image coding: the store is filled again', 'UNIT-CODING-SEEDED' in c.console_since(0))
        c.wait_line('UNIT-INETD-UP', 240, c.status()['ready_mark'])
        t.C('and holds the image\'s coding', not coding.diff(t.before, coding.decode(car.read_coding(car.Unit('emu:' + name)), model)))
