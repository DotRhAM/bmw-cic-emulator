#!/bin/sh
# emu/plugin/build.sh -- build the no-op HMI plugin (NopPlugin.so) and its crash variant (NopPluginCrash.so).
# SH-4 QNX 6.3.2 toolchain as emu/m2/build.sh (SDK mounted read-only, no licence step).
# Links against LINK-ONLY stub libraries whose SONAMEs match the unit's (the car's libs have no section headers,
# so ld rejects them); HmiMain's loader binds the real libAppFramework/libCoreFramework/libecpp-ne at dlopen.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh \
    -v "$ROOT/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
mkstub() { so=$1; shift; { echo ".text"; echo ".align 2"; for n in "$@"; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$so.s
  sh-unknown-nto-qnx6.3.0-as -little -o stub-$so.o stub-$so.s
  sh-unknown-nto-qnx6.3.0-ld -EL -shared -soname $so -o $so stub-$so.o; }
mkstub libAppFramework.A.so _ZN3bmw9PluginAppC1ERNS_11IDispatcherENS_11BasicStringIcEERKNS_6BundleES7_
mkstub libCoreFramework.A.so _ZN3bmw11BasicStringIcEC1EPKc _ZN3bmw11BasicStringIcED1Ev
mkstub libecpp-ne.so.4 _Znwj
GCCLIB=$(sh-unknown-nto-qnx6.3.0-gcc -m4 -ml -fPIC -print-libgcc-file-name)
F="-m4 -ml -fPIC -Os -fno-exceptions -fno-rtti -fcheck-new -Wall"
for v in "NopPlugin:" "NopPluginCrash:-DNOP_CRASH"; do
  n=${v%%:*}; d=${v#*:}
  sh-unknown-nto-qnx6.3.0-g++ $F $d -c ../nop.cpp -o $n.o
  sh-unknown-nto-qnx6.3.0-ld -EL -shared -soname $n.so -z defs -o $n.so $n.o \
      libAppFramework.A.so libCoreFramework.A.so libecpp-ne.so.4 $QNX_TARGET/shle/lib/libc.so.2 $GCCLIB
  sh-unknown-nto-qnx6.3.0-strip $n.so
  sh-unknown-nto-qnx6.3.0-readelf -d $n.so | grep -E "NEEDED|SONAME"
  sh-unknown-nto-qnx6.3.0-readelf -S $n.so | grep -E "ctors|init_array" || echo "$n: no .ctors"
  sh-unknown-nto-qnx6.3.0-nm -D $n.so | grep -E " [TDB] |pluginAppInfo"
done
ls -l NopPlugin*.so
'
