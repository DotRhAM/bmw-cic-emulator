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
GUEST=$EMULATOR/guest; GUEST_DRIVERS=$GUEST/drivers; GUEST_FAKES=$GUEST/fakes; GUEST_STARTUP=$GUEST/startup; GUEST_UNIT=$GUEST/unit; GUEST_BOOT=$GUEST/boot
IMAGE_BUILDER=$EMULATOR/image; IMAGE_BASE=$IMAGE_BUILDER/base; RUNNER=$EMULATOR/runner; EMU_ENV_FILE=$RUNNER/emu.env
FIRMWARE=$ROOT/firmware; PROFILES=$FIRMWARE/profiles; DEFAULT_PROFILE=f13-us; PROFILE_DIR=$PROFILES/$DEFAULT_PROFILE
CH4_RECORDINGS=$PROFILE_DIR/recordings/ch4; FW_TOOLS=$FIRMWARE/tools; LOCAL=$FIRMWARE/local; LOCAL_PROFILE=$LOCAL/$DEFAULT_PROFILE
CARFS=$LOCAL_PROFILE/carfs; INSTALLER_CARFS=$LOCAL_PROFILE/installer-carfs
EMU=$ROOT/emu; EMU_INSTALLER=$EMU/installer; EMU_NAA=$EMU/naa; EMU_AA=$EMU/aa; EMU_MIRROR=$EMU/mirror
EMU_M2=$EMU/m2; EMU_M3=$EMU/m3; EMU_M3B=$EMU/m3b; EMU_M3C=$EMU/m3c; EMU_M4=$EMU/m4; EMU_M4V=$EMU/m4v; EMU_DOOM=$EMU/doom; EMU_PLUGIN=$EMU/plugin; EMU_TOOLS=$EMU/tools
OUT=$ROOT/out; PROBES=$ROOT/probes; TESTS=$ROOT/tests; ANALYSIS=$ROOT/analysis; CONFIG=$ROOT/config
SPECS=$IMAGES/specs; IMAGE_WORK=$IMAGES/work
