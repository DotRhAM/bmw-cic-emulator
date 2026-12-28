"""`cic car coding read` against an emulated unit: read the live Cod_Master files over FTP (READ-ONLY) and decode them by
feature name.  Runs on the default f13-us profile (synthetic coding), so a clean clone can run it without a car or a dump.
Checks: every block read, the whole feature table decodes, known synthetic settings read back by name, and --save writes a
byte-exact capture that --vs/diff reports as unchanged (the read is byte-accurate)."""
import os

from .. import car, coding
from .harness import Test


def run(t: Test) -> int:
    with t.emu() as e:                               # default profile f13-us
        c = e.ctl
        if not c.wait_line('UNIT-INETD-UP', 240, 0):  # FTP/inetd comes up a while after HMI-ready
            raise RuntimeError('inetd/FTP did not come up (see %s)' % e.log_path)

        u = car.Unit('emu:' + e.name)
        files = car.read_coding(u)
        t.C('all six Cod_Master files read over FTP', sorted(files) == sorted(coding.BLOCKS), '%d read' % len(files))

        rows = coding.decode(files)
        t.C('the whole feature table decodes', len(rows) == 642, '%d features' % len(rows))

        by = {r['name']: r for r in rows}
        rh = by.get('REMOTE_HMI')     # HMI block: the f13-us profile codes it active so the HMI loads plugins
        t.C('REMOTE_HMI reads active (the f13-us profile codes it)', bool(rh) and rh['value'] != 0, coding.show_alias(rh) if rh else 'absent')
        co = by.get('COUNTRY')        # System_Adjustment block: coding.args sets COUNTRY=us
        t.C('COUNTRY reads us (from coding.args)', bool(co) and co['alias'] == 'us', coding.show_alias(co) if co else 'absent')

        # --save (CLI path) writes the raw files; --vs/diff against that capture must be unchanged: the read is byte-accurate
        cap = os.path.join(t.out, 'capture')
        car.coding_read('emu:' + e.name, save=cap, block='HMI')
        d = coding.diff(rows, coding.decode(coding.read_dir(cap)))
        t.C('--save is byte-exact (read vs saved capture: 0 differ)', d == [], str(d[:3]))

        t.C('HMI alive, no reset', e.alive() and c.status()['resets'] == 0)
    return t.finish()
