"""Single source of truth for project locations (stdlib only).

Every value derives from ROOT, which is computed from this file's own location (ROOT/emulator/paths.py).
Import it from anywhere with
    sys.path.insert(0, '<path to>/emulator'); import paths
Environment overrides (all optional):
    CIC_VAR   generated state (default ROOT/var)
    CIC_QEMU  the qemu-system-sh4 binary to run (default QEMU_BIN)
sh scripts source emulator/paths.sh, which defines the same names.
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_j = os.path.join

# ---- generated state (gitignored) ----
VAR = os.path.abspath(os.environ.get('CIC_VAR') or _j(ROOT, 'var'))
QEMU_DIR = _j(VAR, 'qemu')
QEMU_SRC = _j(QEMU_DIR, 'src')                  # pristine upstream release + our patches (emulator/qemu/build.sh)
QEMU_BUILD = _j(QEMU_DIR, 'build')
QEMU_BIN = os.path.abspath(os.environ.get('CIC_QEMU') or _j(QEMU_BUILD, 'qemu-system-sh4'))
IMAGES = _j(VAR, 'images')                      # built boot images (*.ifs)
UNITS = _j(VAR, 'units')                        # persistent emulated units (and the per-profile factory HDD cache)
PROFILE_CACHE = _j(VAR, 'profile-cache')
EPHEMERAL = _j(VAR, 'eph')                      # throwaway units of --test / --ephemeral runs (kept short: unix socket paths)
SNAPSHOTS = _j(VAR, 'snapshots')
RUNS = _j(VAR, 'runs')                          # default output of tests and runners: RUNS/<test>/
SUITE = _j(VAR, 'suite')

# ---- local-only inputs (gitignored) ----
PRIVATE = _j(ROOT, 'private')
DUMPS = _j(PRIVATE, 'dumps')
CAPTURES = _j(PRIVATE, 'captures')
THIRD_PARTY = _j(ROOT, 'third_party')
DOWNLOADS = _j(THIRD_PARTY, 'downloads')
SDK = _j(DOWNLOADS, 'qnx632-sdk')
SSHD_BUNDLE = os.path.abspath(os.environ.get('CIC_SSHD_BUNDLE') or _j(DOWNLOADS, 'sshd-bundle'))   # prebuilt OpenSSH for the CIC (installer input)

# ---- code and data (moved by later reorganisation steps; only this file needs to follow) ----
EMULATOR = _j(ROOT, 'emulator')
QEMU_PATCHES = _j(EMULATOR, 'qemu', 'patches')
EMU = _j(ROOT, 'emu')
EMU_RUN = _j(EMU, 'run')
EMU_UNIT = _j(EMU, 'unit')
EMU_IFS = _j(EMU, 'ifs')
EMU_INSTALLER = _j(EMU, 'installer')
EMU_NAA = _j(EMU, 'naa')
EMU_AA = _j(EMU, 'aa')
EMU_MIRROR = _j(EMU, 'mirror')
EMU_CARFS = _j(EMU, 'carfs')
EMU_M4 = _j(EMU, 'm4')
EMU_M4V = _j(EMU, 'm4v')
EMU_TOOLS = _j(EMU, 'tools')
PROBES = _j(ROOT, 'probes')
TESTS = _j(ROOT, 'tests')
ANALYSIS = _j(ROOT, 'analysis')
CONFIG = _j(ROOT, 'config')


def image(name):
    """path of a built image by file name"""
    return _j(IMAGES, name)


def run_dir(test, create=True):
    """default output directory of a test or runner: RUNS/<test>/"""
    d = _j(RUNS, test)
    if create:
        os.makedirs(d, exist_ok=True)
    return d
