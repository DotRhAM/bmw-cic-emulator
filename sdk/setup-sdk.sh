#!/bin/sh
# setup-sdk.sh -- stage the QNX 6.3.2 SDK *inside a throwaway i386 container*.
#
# The host SDK tree at /sdk is mounted READ-ONLY and is never written to.
# Everything below happens on the container's ephemeral overlay copy at
# /opt/QNXsdk (the path the gcc driver was built with --prefix=/opt/QNXsdk).
set -eu

SDK=${SDK:-/sdk}
PREFIX=${PREFIX:-/opt/QNXsdk}
QNX_HOST=$PREFIX/host/linux/x86

[ -d "$SDK/host/linux/x86" ] || {
    echo "FATAL: no SDK at $SDK (mount the tree read-only at /sdk)" >&2
    exit 1
}

# --- stage (idempotent, container-local) -----------------------------------
if [ ! -f "$PREFIX/.staged" ]; then
    mkdir -p "$PREFIX"
    cp -a "$SDK/." "$PREFIX/"
    touch "$PREFIX/.staged"
fi

# --- fixup 1: 11 absolute symlinks that point back at the Mac --------------
# host/linux/x86/usr/sh-unknown-nto-qnx6.3.0/bin/{ar,as,ld,...} were extracted
# with absolute targets under /Users/... Rewrite them to ../../bin/<target>.
n=0
for l in "$QNX_HOST"/usr/sh-unknown-nto-qnx6.3.0/bin/*; do
    [ -L "$l" ] || continue
    t=$(readlink "$l")
    case $t in
    /*)
        ln -sfn "../../bin/$(basename "$t")" "$l"
        n=$((n + 1))
        ;;
    esac
done
echo "fixup 1: rewrote $n absolute symlinks (expected 11)"

# --- fixup 2: bridge the driver's -B probe paths --------------------------
# The gcc driver probes $prefix/bin/ for as/ld and $prefix/lib/gcc-lib/ for
# cc1, but the SDK keeps both under $prefix/usr/. Add relative bridges.
mkdir -p "$QNX_HOST/lib"
ln -sfn ../usr/lib/gcc-lib "$QNX_HOST/lib/gcc-lib"   # cc1 / cc1plus / specs
ln -sfn usr/bin            "$QNX_HOST/bin"           # as / ld
echo "fixup 2: bridged \$QNX_HOST/{bin,lib/gcc-lib} -> usr/"

# --- fixup 3: qcc compiler-version selection (not used by this build) -----
printf 'DIR=3.3.5\n' > "$QNX_HOST/etc/qcc/gcc/default"
echo 'fixup 3: etc/qcc/gcc/default -> DIR=3.3.5'

# --- fixup 4: ntosh-* aliases (same binary; used by qcc-style invocations) -
ln -sfn sh-unknown-nto-qnx6.3.0-gcc "$QNX_HOST/usr/bin/ntosh-gcc-3.3.5"
ln -sfn sh-unknown-nto-qnx6.3.0-g++ "$QNX_HOST/usr/bin/ntosh-g++-3.3.5"
echo 'fixup 4: ntosh-gcc-3.3.5 / ntosh-g++-3.3.5 aliases created'

# --- smoke test ------------------------------------------------------------
"$QNX_HOST/usr/bin/sh-unknown-nto-qnx6.3.0-gcc" --version | head -1
echo "setup: OK"
