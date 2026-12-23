#!/bin/sh
# car/apps/status/build.sh -- the platform's status app (status.c), SH-4 QNX 6.3.2 SDK container: build/status.
# The versions come from car/platform/VERSION (the one source).  The screen uses Doom's display path (car/apps/doom: lmgr.c,
# qnx_backend.c, pixels.c; layermanager displayable 301), compiled from there; link-only stubs for the car's libgf and layermanager
# client.  Fails if the binary imports a forbidden call or an SH-4 helper with a non-standard calling convention.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
rm -f "$HERE/build/.ok"      # written again at the end: a successful build (car/platform/apppkg.py)
V=$CAR_PLATFORM/VERSION
PV=$(sed -n 's/^platform=//p' "$V"); IV=$(sed -n 's/^installer=//p' "$V")
[ -n "$PV" ] && [ -n "$IV" ] || { echo "no platform= / installer= in $V"; exit 1; }
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh -e PV="$PV" -e IV="$IV" -v "$SDK:/sdk:ro" -v "$CAR_PLATFORM:/plat:ro" \
    -v "$CAR_APPS/doom:/doom:ro" -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
SYMS=$(grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" /doom/qnx_backend.c /doom/lmgr.c | sort -u)
mk libgf.so.1 "$(echo "$SYMS" | grep "^gf_")"
mk libproject_qnxapp_collect_srvlayermanager_client.so "$(echo "$SYMS" | grep "^lmgr")"
F="-m4 -O2 -Wall -I/w -I/doom -I/plat"
mkdir -p obj
$X-gcc $F -DPLATFORM_VERSION="\"$PV\"" -DINSTALLER_VERSION="\"$IV\"" -c ../status.c -o obj/status.o
for o in lmgr qnx_backend pixels; do $X-gcc $F -c /doom/$o.c -o obj/$o.o; done
# -lgcc before libc: the SH-4 helpers with their own register conventions are linked in, never imported (car/platform/audit_helpers.py)
$X-gcc -m4 -O2 -o status obj/*.o -lgcc ./libgf.so.1 ./libproject_qnxapp_collect_srvlayermanager_client.so -L$QNX_TARGET/shle/lib -lc
U=$($X-nm -D -u status | awk "{print \$NF}")
BAD=$(echo "$U" | grep -E "^(system|popen|exec[lv]p?e?|fork|vfork|posix_spawn.*|spawn[lvp].*|slay|mount|umount|reboot|shutdown|dlopen|mmap_device_.*)$" || true)
[ -z "$BAD" ] || { echo "status: forbidden imports: $BAD"; exit 1; }
# devctl: only the read-only look at /proc in capstate.h (qnx_backend.o)
! $X-nm -u obj/status.o obj/lmgr.o obj/pixels.o | grep -w devctl || { echo "status: devctl outside capstate.h"; exit 1; }
HLP=$(echo "$U" | grep -E "_i4" || true)
[ -z "$HLP" ] || { echo "status: SH-4 helpers imported from libc (link libgcc): $HLP"; exit 1; }
$X-strip status
$X-readelf -d status | grep NEEDED
ls -l status
'
python3 -I "$CAR_PLATFORM/audit_helpers.py" "$HERE/build/status" >/dev/null || { python3 -I "$CAR_PLATFORM/audit_helpers.py" "$HERE/build/status"; exit 1; }
echo "status build ok (platform $PV, installer $IV)"
: > "$HERE/build/.ok"
