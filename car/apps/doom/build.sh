#!/bin/sh
# car/apps/doom/build.sh -- Doom as a platform app: build/doom (SH-4 QNX 6.3.2 SDK container).
# Engine: doomgeneric (github.com/ozkl/doomgeneric, GPL-2.0), fetched once into third_party/doomgeneric at a pinned commit and mounted
# read-only; never committed.  Platform layer: doom.c (slot, focus, keys, screen) + the display path dg_scale.c, dg_present.c, lmgr.c,
# qnx_backend.c, pixels.c; dg_nosys.c keeps system() out of the binary.  Link-only stubs for the car's libgf and layermanager client.
# The WAD is not part of the build (files.txt: @DOOM_WAD).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../../emulator/paths.sh"
rm -f "$HERE/build/.ok"      # written again at the end: a successful build (car/platform/apppkg.py)
DG=$THIRD_PARTY/doomgeneric
PIN=e257a09527062bfb986b6e5e0780839b6cbd5b71
if [ ! -f "$DG/doomgeneric/doomgeneric.c" ]; then
    git clone -q https://github.com/ozkl/doomgeneric "$DG"
    git -C "$DG" checkout -q "$PIN"
fi
AT=$(git --git-dir="$DG/.git" rev-parse HEAD 2>/dev/null || true)
[ "$AT" = "$PIN" ] || { echo "doomgeneric in $DG is at ${AT:-no commit}, not the pinned $PIN (remove the directory to fetch it again)"; exit 2; }
mkdir -p "$HERE/build"
docker run --rm --platform linux/386 --entrypoint sh -v "$SDK:/sdk:ro" -v "$DG/doomgeneric:/doom:ro" -v "$CAR_PLATFORM:/plat:ro" \
    -v "$HERE:/w" bmw-cic-sh4-sdk:qnx632 -c '
set -eu
sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1
export PATH="$QNX_HOST/usr/bin:$PATH"
cd /w/build
X=sh-unknown-nto-qnx6.3.0
mk() { { echo ".text"; echo ".align 2"; for n in $2; do printf ".global %s\n.type %s,@function\n%s:\n .long 0\n" $n $n $n; done; } > stub-$1.s
       $X-as -little -o stub-$1.o stub-$1.s; $X-ld -EL -shared -soname $1 -o $1 stub-$1.o; }
SYMS=$(grep -ohE "\b(gf_[a-z0-9_]+|lmgr[A-Za-z0-9_]+)\b" ../qnx_backend.c ../lmgr.c | sort -u)
mk libgf.so.1 "$(echo "$SYMS" | grep "^gf_")"
mk libproject_qnxapp_collect_srvlayermanager_client.so "$(echo "$SYMS" | grep "^lmgr")"
# -fsigned-char: Doom assumes a signed char (the SH-4 ABI default is unsigned)
F="-m4 -O2 -fsigned-char -Wno-unused-parameter -DDOOMGENERIC_RESX=320 -DDOOMGENERIC_RESY=200 -I/doom -I/w -I/plat"
mkdir -p obj
for o in dummy am_map doomdef doomstat dstrings d_event d_items d_iwad d_loop d_main d_mode d_net f_finale f_wipe g_game hu_lib hu_stuff \
         info i_cdmus i_endoom i_joystick i_scale i_sound i_system i_timer memio m_argv m_bbox m_cheat m_config m_controls m_fixed m_menu \
         m_misc m_random p_ceilng p_doors p_enemy p_floor p_inter p_lights p_map p_maputl p_mobj p_plats p_pspr p_saveg p_setup p_sight \
         p_spec p_switch p_telept p_tick p_user r_bsp r_data r_draw r_main r_plane r_segs r_sky r_things sha1 sounds statdump st_lib \
         st_stuff s_sound tables v_video wi_stuff w_checksum w_file w_main w_wad z_zone w_file_stdc i_input i_video doomgeneric; do
    [ obj/$o.o -nt /doom/$o.c ] || $X-gcc $F -c /doom/$o.c -o obj/$o.o 2>> obj/engine-warn.txt
done
for o in doom dg_scale dg_present dg_nosys lmgr qnx_backend pixels; do $X-gcc $F -Wall -c ../$o.c -o obj/cic_$o.o; done
# -lgcc before libc: the SH-4 helpers with their own register conventions (__sdivsi3_i4, __udivsi3_i4, __movstr_i4_*; car/platform/audit_helpers.py)
# must be linked in.  Imported from libc.so they are reached through the PLT, which clobbers registers the caller keeps live across
# the call (seen: pspritescale 71815 instead of 65536, every sprite then ends the game with "R_DrawSpriteRange: bad texturecolumn").
$X-gcc -m4 -O2 -o doom obj/*.o -lgcc ./libgf.so.1 ./libproject_qnxapp_collect_srvlayermanager_client.so \
    -L$QNX_TARGET/shle/lib -L$QNX_TARGET/shle/usr/lib -lc
U=$($X-nm -D -u doom | awk "{print \$NF}")
BAD=$(echo "$U" | grep -E "^(system|popen|exec[lv]p?e?|fork|spawn.*|posix_spawn|slay|mount|umount|reboot|shutdown|dlopen)$" || true)
[ -z "$BAD" ] || { echo "doom: forbidden imports: $BAD"; exit 1; }
HLP=$(echo "$U" | grep -E "_i4" || true)
[ -z "$HLP" ] || { echo "doom: SH-4 helpers imported from libc (link libgcc): $HLP"; exit 1; }
$X-strip doom
$X-readelf -d doom | grep NEEDED
ls -l doom
'
echo "doom build ok"
: > "$HERE/build/.ok"
