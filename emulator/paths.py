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

# ---- code and data ----
EMULATOR = _j(ROOT, 'emulator')
QEMU_PATCHES = _j(EMULATOR, 'qemu', 'patches')
GUEST = _j(EMULATOR, 'guest')                   # code that runs inside the emulated CIC
GUEST_DRIVERS = _j(GUEST, 'drivers')            # devg-qsm501, qidle, display.conf, qsm501.conf (+ build/)
GUEST_FAKES = _j(GUEST, 'fakes')                # mtp, ch4, otf, eeprom, videoctrl (+ mtp/rules/)
GUEST_STARTUP = _j(GUEST, 'startup')            # the SH7785 board startup
GUEST_UNIT = _j(GUEST, 'unit')                  # unit-boot.sh, unit-trip
GUEST_BOOT = _j(GUEST, 'boot')                  # guest boot scripts (cic.sh, cic-naa.sh, cic-aa.sh, cic-doom.sh)
IMAGE_BUILDER = _j(EMULATOR, 'image')           # mkifs.py, spec builders, mkimg-*.sh
IMAGE_BASE = _j(IMAGE_BUILDER, 'base')          # base specs the builders start from
RUNNER = _j(EMULATOR, 'runner')                 # cic-play and the other runners, unit.py, guard.py
EMU_ENV_FILE = _j(RUNNER, 'emu.env')            # emulator-only account (gitignored)
FIRMWARE = _j(ROOT, 'firmware')
PROFILES = _j(FIRMWARE, 'profiles')             # <name>/profile.json + that profile's own inputs
DEFAULT_PROFILE = 'f13-us'
PROFILE_DIR = _j(PROFILES, DEFAULT_PROFILE)
CH4_RECORDINGS = _j(PROFILE_DIR, 'recordings', 'ch4')
FW_TOOLS = _j(FIRMWARE, 'tools')                # turn dump content into profile inputs (mkcoding_v.py, mkmtpqueue.py, ...)
LOCAL = _j(FIRMWARE, 'local')                   # material extracted from the user's car (gitignored)
LOCAL_PROFILE = _j(LOCAL, DEFAULT_PROFILE)
CARFS = _j(LOCAL_PROFILE, 'carfs')              # hmi/, ifs/, sdk/ ... extracted from the car dumps
INSTALLER_CARFS = _j(LOCAL_PROFILE, 'installer-carfs')   # the car's tools the unit image and the installer rehearsal use
EMU = _j(ROOT, 'emu')                           # component folders still to be moved by later steps
EMU_INSTALLER = _j(EMU, 'installer')
EMU_NAA = _j(EMU, 'naa')
EMU_AA = _j(EMU, 'aa')
EMU_MIRROR = _j(EMU, 'mirror')
EMU_M2 = _j(EMU, 'm2')                          # milestone folders whose files the base image specs still read
EMU_M3 = _j(EMU, 'm3')
EMU_M3B = _j(EMU, 'm3b')
EMU_M3C = _j(EMU, 'm3c')
EMU_M4 = _j(EMU, 'm4')
EMU_M4V = _j(EMU, 'm4v')
EMU_DOOM = _j(EMU, 'doom')
EMU_PLUGIN = _j(EMU, 'plugin')
EMU_TOOLS = _j(EMU, 'tools')
OUT = _j(ROOT, 'out')
PROBES = _j(ROOT, 'probes')
TESTS = _j(ROOT, 'tests')
ANALYSIS = _j(ROOT, 'analysis')
CONFIG = _j(ROOT, 'config')
SPECS = _j(IMAGES, 'specs')                     # generated image specs (JSON)
IMAGE_WORK = _j(IMAGES, 'work')                 # scratch of image builds (coding blocks, accounts)


def expand(s):
    """expand ${NAME} in a spec path to the value of paths.NAME (used by mkifs for the base specs)"""
    import re
    g = globals()
    return re.sub(r'\$\{([A-Z0-9_]+)\}', lambda m: g[m.group(1)] if isinstance(g.get(m.group(1)), str) else m.group(0), s)


def image(name):
    """path of a built image by file name"""
    return _j(IMAGES, name)


def run_dir(test, create=True):
    """default output directory of a test or runner: RUNS/<test>/"""
    d = _j(RUNS, test)
    if create:
        os.makedirs(d, exist_ok=True)
    return d
