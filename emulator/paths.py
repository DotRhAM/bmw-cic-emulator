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
SUITE = _j(RUNS, 'suite')                       # one directory per `cic test` run
CTL = _j(VAR, 'ctl')                            # control sockets of running sessions

# ---- local-only inputs (gitignored) ----
PRIVATE = _j(ROOT, 'private')
DUMPS = _j(PRIVATE, 'dumps')
CAPTURES = _j(PRIVATE, 'captures')
THIRD_PARTY = _j(ROOT, 'third_party')
DOWNLOADS = _j(THIRD_PARTY, 'downloads')
SDK = _j(DOWNLOADS, 'qnx632-sdk')
AA_SOURCES = os.environ.get('CIC_AA_SOURCES') or _j(THIRD_PARTY, 'bmw-cic-androidauto')   # the AA repo (libcicaa, head-unit cert); with mbedTLS: the AA app
MBEDTLS = _j(AA_SOURCES, 'third_party', 'mbedtls')

SSHD_BUNDLE = os.path.abspath(os.environ.get('CIC_SSHD_BUNDLE') or _j(VAR, 'sshd-bundle'))   # OpenSSH for the CIC (installer input; car/installer/build-sshd.sh)

# ---- code and data ----
EMULATOR = _j(ROOT, 'emulator')
QEMU_PATCHES = _j(EMULATOR, 'qemu', 'patches')
GUEST = _j(EMULATOR, 'guest')                   # code that runs inside the emulated CIC
GUEST_DRIVERS = _j(GUEST, 'drivers')            # devg-qsm501, qidle, display.conf, qsm501.conf (+ build/)
GUEST_FAKES = _j(GUEST, 'fakes')                # mtp, ch4, otf, eeprom, videoctrl (+ mtp/rules/)
GUEST_STARTUP = _j(GUEST, 'startup')            # the SH7785 board startup
GUEST_UNIT = _j(GUEST, 'unit')                  # unit-trip (tripwire the unit image carries)
GUEST_BOOT = _j(GUEST, 'boot')                  # cic.sh (the one guest boot script), layermanager.cfg
GUEST_TOOLS = _j(GUEST, 'tools')                # our small guest tools (p_ch4)
IMAGE_BUILDER = _j(EMULATOR, 'image')           # mkifs.py, spec builders, mkimg-*.sh
IMAGE_BASE = _j(IMAGE_BUILDER, 'base')          # base specs the builders start from
AA_HOST = _j(EMULATOR, 'aahost')               # Mac side of native AA in the emulator: phone relay, video sink, car video model
EMU_ENV_FILE = _j(EMULATOR, 'emu.env')           # emulator-only account (gitignored; `cic` creates it when missing)
FIRMWARE = _j(ROOT, 'firmware')
PROFILES = _j(FIRMWARE, 'profiles')             # <name>/profile.json + that profile's own inputs
DEFAULT_PROFILE = 'f13-us'
PROFILE_DIR = _j(PROFILES, DEFAULT_PROFILE)
CH4_RECORDINGS = _j(PROFILE_DIR, 'recordings', 'ch4')
FW_TOOLS = _j(FIRMWARE, 'tools')                # turn dump content into profile inputs (mkcoding_v.py, mkmtpqueue.py, ...)


def profile_dir(name):
    """directory of a profile: firmware/profiles/<name> (tracked), else firmware/local/<name> (made by `cic firmware import` / `cic usb import`)"""
    d = _j(PROFILES, name)
    return d if os.path.isfile(_j(d, 'profile.json')) else _j(LOCAL, name)


def profile_data(name):
    """where a profile's firmware data lives: <profile dir>/data for a tracked profile (the default one ships PII-free example data), else the imported profile's own directory"""
    d = _j(PROFILES, name)
    return _j(d, 'data') if os.path.isfile(_j(d, 'profile.json')) else _j(LOCAL, name)


LOCAL = _j(FIRMWARE, 'local')                   # material imported from a car (gitignored); one directory per imported profile
PROFILE = os.environ.get('CIC_PROFILE') or DEFAULT_PROFILE   # the profile whose local inputs CARFS & co. name (mkimg-unit.sh sets it for `--profile`)
LOCAL_PROFILE = profile_data(PROFILE)           # the profile's data: firmware/profiles/<name>/data (tracked profile) or firmware/local/<name> (imported)
CARFS = _j(LOCAL_PROFILE, 'carfs')              # hmi/, ifs/, sdk/ ... extracted from the car dumps
INSTALLER_CARFS = _j(LOCAL_PROFILE, 'installer-carfs')   # the car's tools the unit image and the installer rehearsal use
AA_CARFS = _j(LOCAL_PROFILE, 'aa-carfs')        # io-usb + USB/audio libs of the car for the Android Auto images (firmware/tools/extract_aa_carfs.py)
CAR = _j(ROOT, 'car')                           # everything installed on, or talking to, a car
CAR_INSTALLER = _j(CAR, 'installer')            # base installer (payload/, stage.py, rehearse.py, build.sh)
CAR_PLATFORM = _j(CAR, 'platform')              # the ONE shim + the ONE supervisor every app runs on (+ app.sh, cicprobe)
CAR_APPS = _j(CAR, 'apps')                      # one directory per app: program(s) + app.conf + files.txt
CAR_AA = _j(CAR_APPS, 'aa')                     # native Android Auto, the first app (daemon, route module, naa.conf, notes/)
CAR_EXAMPLE = _j(CAR_APPS, 'example')           # the minimal example app of the platform
CAR_TOOLS = _j(CAR, 'tools')                    # connect.py (the guard), cictarget.py, ssh-deploy.sh, cic.env
CAR_USB = _j(CAR, 'usb')                        # the USB dump stick: dump.sh (the readable source), encode.py (copie_scr.sh encoder), README
CAR_MIRROR = _j(CAR_TOOLS, 'mirror')            # the read-only car tap p_mirror (+ audit, notes/)
CAR_CONNECT = _j(CAR_TOOLS, 'connect.py')
CAR_ENV_FILE = _j(CAR_TOOLS, 'cic.env')         # the car's login (gitignored; copy cic.env.example)
CAR_SSH_KEY = _j(CAR_TOOLS, 'cic_client_ed25519')   # default client key for the car (gitignored)
GUEST_MIRROR_RX = _j(GUEST_TOOLS, 'mirror-rx')  # emulator-only guest end of the mirror host pipe
TESTS = _j(ROOT, 'tests')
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
