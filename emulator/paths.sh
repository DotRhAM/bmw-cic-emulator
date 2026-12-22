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
SNAPSHOTS=$VAR/snapshots; RUNS=$VAR/runs; SUITE=$RUNS/suite; CTL=$VAR/ctl
PRIVATE=$ROOT/private; DUMPS=$PRIVATE/dumps; CAPTURES=$PRIVATE/captures
THIRD_PARTY=$ROOT/third_party; DOWNLOADS=$THIRD_PARTY/downloads; SDK=$DOWNLOADS/qnx632-sdk; SSHD_BUNDLE=${CIC_SSHD_BUNDLE:-$VAR/sshd-bundle}
AA_SOURCES=${CIC_AA_SOURCES:-$THIRD_PARTY/bmw-cic-androidauto}; MBEDTLS=$AA_SOURCES/third_party/mbedtls
EMULATOR=$ROOT/emulator; QEMU_PATCHES=$EMULATOR/qemu/patches
GUEST=$EMULATOR/guest; GUEST_DRIVERS=$GUEST/drivers; GUEST_FAKES=$GUEST/fakes; GUEST_STARTUP=$GUEST/startup; GUEST_UNIT=$GUEST/unit; GUEST_BOOT=$GUEST/boot; GUEST_TOOLS=$GUEST/tools
AA_HOST=$EMULATOR/aahost; IMAGE_BUILDER=$EMULATOR/image; IMAGE_BASE=$IMAGE_BUILDER/base; EMU_ENV_FILE=$EMULATOR/emu.env
FIRMWARE=$ROOT/firmware; PROFILES=$FIRMWARE/profiles; DEFAULT_PROFILE=f13-us; PROFILE_DIR=$PROFILES/$DEFAULT_PROFILE
CH4_RECORDINGS=$PROFILE_DIR/recordings/ch4; FW_TOOLS=$FIRMWARE/tools; LOCAL=$FIRMWARE/local; PROFILE=${CIC_PROFILE:-$DEFAULT_PROFILE}
profile_data() { if [ -f "$PROFILES/$1/profile.json" ]; then echo "$PROFILES/$1/data"; else echo "$LOCAL/$1"; fi; }
LOCAL_PROFILE=$(profile_data "$PROFILE")
CARFS=$LOCAL_PROFILE/carfs; INSTALLER_CARFS=$LOCAL_PROFILE/installer-carfs; AA_CARFS=$LOCAL_PROFILE/aa-carfs
CAR=$ROOT/car; CAR_INSTALLER=$CAR/installer; CAR_PLATFORM=$CAR/platform; CAR_APPS=$CAR/apps; CAR_AA=$CAR_APPS/aa; CAR_EXAMPLE=$CAR_APPS/example; CAR_TOOLS=$CAR/tools; CAR_MIRROR=$CAR_TOOLS/mirror
CAR_USB=$CAR/usb; CAR_CONNECT=$CAR_TOOLS/connect.py; CAR_ENV_FILE=$CAR_TOOLS/cic.env; CAR_SSH_KEY=$CAR_TOOLS/cic_client_ed25519; GUEST_MIRROR_RX=$GUEST_TOOLS/mirror-rx
TESTS=$ROOT/tests
SPECS=$IMAGES/specs; IMAGE_WORK=$IMAGES/work
# profile_dir NAME -- firmware/profiles/NAME (tracked) when it has a profile.json, else firmware/local/NAME (imported)
profile_dir() { if [ -f "$PROFILES/$1/profile.json" ]; then echo "$PROFILES/$1"; else echo "$LOCAL/$1"; fi; }
