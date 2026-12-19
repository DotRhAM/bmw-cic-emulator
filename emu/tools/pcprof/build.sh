#!/bin/sh
# build pcprof.dylib (TCG plugin) against the patched QEMU tree; usage: -plugin emu/tools/pcprof/pcprof.dylib,out=/path/prefix
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/../../../emulator/paths.sh"
cc -O2 -shared -fPIC -undefined dynamic_lookup -I"$QEMU_SRC/include/plugins" $(pkg-config --cflags glib-2.0) \
   -o "$HERE/pcprof.dylib" "$HERE/pcprof.c" $(pkg-config --libs glib-2.0)
