"""tests/test_aa_phone_status.py -- native Android Auto, the phone's call state (car/apps/aa/phone-status.patch): the parser of the
PhoneStatus message as it is built into libcicaa, compiled for this machine from the patched source tree car/apps/aa/build/lib
(made by car/apps/aa/build.sh; skipped when it is not there or no C compiler is found).
No car, no emulator, no phone.   python3 -m unittest tests.test_aa_phone_status -v"""
import os, re, shutil, subprocess, tempfile, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
LIB = os.path.join(ROOT, 'car', 'apps', 'aa', 'build', 'lib', 'src', 'libcicaa')
# name, expected state, message bytes.  Call = field 1 (length-delimited); its field 1 = state; 3 = ended
CASES = [('empty message', 0, []),
         ('signal strength only', 0, [0x10, 0x03]),
         ('ringing, number and name skipped', 4, [0x0a, 0x10, 0x08, 0x04, 0x1a, 0x03, 0x31, 0x32, 0x33, 0x22, 0x02, 0x41, 0x42, 0x10, 0x00, 0x2a, 0x01, 0x6d, 0x10, 0x04]),
         ('in a call', 1, [0x0a, 0x04, 0x08, 0x01, 0x10, 0x05]),
         ('ended only', 0, [0x0a, 0x02, 0x08, 0x03]),
         ('ended, then on hold', 2, [0x0a, 0x02, 0x08, 0x03, 0x0a, 0x02, 0x08, 0x02]),
         ('length past the end', 0, [0x0a, 0x7f, 0x08, 0x01]),
         ('a call without a state', 0, [0x0a, 0x03, 0x1a, 0x01, 0x31])]


def text_of(name):
    with open(os.path.join(LIB, name)) as f:
        return f.read()


def cut(text, start, end):
    """the lines from the one matching start up to the one matching end (inclusive)"""
    m = re.search(r'^%s.*?^%s' % (start, end), text, re.S | re.M)
    if not m:
        raise AssertionError('not found in the libcicaa source: %s' % start)
    return m.group(0)


@unittest.skipUnless(os.path.isfile(os.path.join(LIB, 'aa_core.c')) and shutil.which('cc'), 'car/apps/aa/build/lib missing (sh car/apps/aa/build.sh) or no cc')
class TestPhoneStatus(unittest.TestCase):
    def test_call_state(self):
        core, audio = text_of('aa_core.c'), text_of('aa_audio.h')
        src = ['#include <stdio.h>', '#include <string.h>', '#include <stddef.h>', 'typedef struct aa { void (*lg)(const char *, ...); } aa_t;',
               cut(audio, r'static int audio_var\(', r'\}'), cut(audio, r'static int audio_uint\(', r'\}'),
               cut(core, r'static volatile int g_call;', r'\}'),          # ... up to the end of phone_status()
               'static void lg(const char *f, ...) { (void)f; }', 'int main(void) { aa_t a = { lg }; int bad = 0;']
        for name, want, msg in CASES:
            src.append('{ static const unsigned char m[] = { %s }; g_call = -1; phone_status(&a, m, %d); if (g_call != %d) { printf("%s: %%d\\n", g_call); bad = 1; } }'
                       % (', '.join(str(b) for b in msg) or '0', len(msg), want, name))
        src.append('return bad; }')
        self.assertIn('phone_status(aa_t *a', src[6])
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, 't.c'), 'w') as f:
                f.write('\n'.join(src) + '\n')
            subprocess.run(['cc', '-Wall', '-Werror', '-o', os.path.join(d, 't'), os.path.join(d, 't.c')], check=True)
            r = subprocess.run([os.path.join(d, 't')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, 'wrong call state for: ' + r.stdout)

    def test_never_logged(self):
        """a message of the phone status channel never reaches libcicaa's hex dump of unhandled messages (numbers, names)"""
        core = text_of('aa_core.c')
        d = core[core.index('static int dispatch('):]
        self.assertLess(d.index('if (ch == CH_PHONE)'), d.index('hexline(a, "AA unhandled body"'))
        self.assertRegex(d, r'if \(ch == CH_PHONE\) \{ if \(id == 0x8001\) phone_status\(a, b, n\); return 0; \}')


if __name__ == '__main__':
    unittest.main()
