# Sourceable POSIX sh: project locations, the same names as emulator/paths.py.  Usage from a script:
#   HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/<relative path to>/emulator/paths.sh"
# ROOT is found by walking up from the calling script's directory to the first directory holding emulator/paths.sh.
# Optional environment overrides: CIC_VAR (generated state), CIC_QEMU (qemu-system-sh4 binary).
_d=$(cd "$(dirname "$0")" 2>/dev/null && pwd)
while [ ! -f "$_d/emulator/paths.sh" ]; do
    { [ -z "$_d" ] || [ "$_d" = / ]; } && { echo "paths.sh: project root not found above $0" >&2; return 1 2>/dev/null || exit 1; }
    _d=$(dirname "$_d")
done
ROOT=$_d; unset _d
VAR=${CIC_VAR:-$ROOT/var}
QEMU_DIR=$VAR/qemu; QEMU_SRC=$QEMU_DIR/src; QEMU_BUILD=$QEMU_DIR/build
QEMU_BIN=${CIC_QEMU:-$QEMU_BUILD/qemu-system-sh4}
IMAGES=$VAR/images; UNITS=$VAR/units; PROFILE_CACHE=$VAR/profile-cache; EPHEMERAL=$VAR/eph
SNAPSHOTS=$VAR/snapshots; RUNS=$VAR/runs; SUITE=$VAR/suite
PRIVATE=$ROOT/private; DUMPS=$PRIVATE/dumps; CAPTURES=$PRIVATE/captures
THIRD_PARTY=$ROOT/third_party; DOWNLOADS=$THIRD_PARTY/downloads; SDK=$DOWNLOADS/qnx632-sdk; SSHD_BUNDLE=${CIC_SSHD_BUNDLE:-$DOWNLOADS/sshd-bundle}
EMULATOR=$ROOT/emulator; QEMU_PATCHES=$EMULATOR/qemu/patches
EMU=$ROOT/emu; EMU_RUN=$EMU/run; EMU_UNIT=$EMU/unit; EMU_IFS=$EMU/ifs; EMU_INSTALLER=$EMU/installer
EMU_NAA=$EMU/naa; EMU_AA=$EMU/aa; EMU_MIRROR=$EMU/mirror; EMU_CARFS=$EMU/carfs; EMU_M4=$EMU/m4; EMU_M4V=$EMU/m4v
PROBES=$ROOT/probes; TESTS=$ROOT/tests; ANALYSIS=$ROOT/analysis; CONFIG=$ROOT/config
