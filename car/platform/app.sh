#!/bin/ksh
# app.sh -- add, update or remove ONE platform app on the HDD.  Installed by the base installer as /mnt/hbuser/cicapps/bin/app.sh;
# `cic car install NAME` / `cic car uninstall NAME` run it over ssh (car/platform/README.md).
#   ksh app.sh install NAME SRCDIR [--dry-run]   SRCDIR = the app's files as uploaded; copied to apps/NAME (the caller removes SRCDIR)
#   ksh app.sh uninstall NAME [--dry-run]        stop the app, remove apps/NAME
#   ksh app.sh list                              the supervisor's view (cicprobe apps) and what is on the disk
# WHAT THIS DOES TO THE UNIT (CLAUDE.md section 2):
#   PERSISTENT  only /mnt/hbuser/cicapps/apps/NAME (and its own log line in /mnt/hbuser/cicapps/log/app.log).  An update keeps the
#               files the app's app.conf names with keep= (its settings) and what the user chose in the status app: Off (DISABLE) and
#               start at boot (BOOT).  An upload never brings those two files: a new app is On and does not start at boot.  The running app is stopped first through its own kill
#               switch apps/NAME/DISABLE (the supervisor stops it and runs its restore hooks), never by signalling it from here.
#   NOT TOUCHED /mnt/EFS_RO (no mount, no flash write: the shim already shows every app the supervisor declares), /dev/fs0*,
#               /mnt/HBpersistence, starter/inetd configuration, the supervisor and every other app; no reboot.
B=/mnt/hbuser/cicapps; A=$B/apps; L=$B/log/app.log
CP=/bin/cp; MKDIR=/bin/mkdir; CAT=/bin/cat; RM=/usr/bin/rm; TOUCH=/usr/bin/touch; SYNC=/bin/sync
LS=/mnt/EFS_RO/bin/ls; SLEEP=/mnt/EFS_RO/bin/sleep; CHMOD=/mnt/EFS_RO/opt/bin/chmod; CMP=/mnt/EFS_RO/opt/bin/cmp; GREP=/mnt/EFS_RO/opt/bin/grep
PROBE=$B/bin/cicprobe
DRY=0
say() { echo "$*"; [ $DRY = 1 ] || echo "$*" >> $L 2>/dev/null; }
die() { say "ABORT: $*"; exit 1; }
act() { typeset d="$1"; shift; if [ $DRY = 1 ]; then say "DRY-RUN  [$d]  $*"; return 0; fi; say "RUN      [$d]  $*"; "$@"; }
# the result counts, not rm's status (the emulator's RAM stand-in drops an emptied directory under rm, which then reports a read error)
gone() { [ $DRY = 1 ] || [ ! -e "$1" ]; }
valid() { case "$1" in ''|.*|*[!a-z0-9_-]*) return 1;; esac; [ ${#1} -lt 16 ]; }
# the app's slot line in the supervisor's shared memory ("" when not declared)
slotline() { $PROBE apps 2>/dev/null | $GREP " name=\"$1\" "; }
running() { slotline "$1" | $GREP ' state=1 ' >/dev/null; }
# stop NAME: its kill switch, then wait (<= 15 s) until the supervisor reports it not running
stop_app() {
    [ -e $A/$1/app.conf ] || return 0
    act "the app's kill switch (the supervisor stops it, runs its restore hooks, starts it no more)" $TOUCH $A/$1/DISABLE || die "touch $A/$1/DISABLE"
    [ $DRY = 1 ] && return 0
    i=0; while running "$1" && [ $i -lt 15 ]; do $SLEEP 1; i=$((i + 1)); done
    running "$1" && die "$1 still running after 15 s (the supervisor did not stop it): nothing removed"
    say "stopped  $1"
    return 0
}
copy_tree() {   # copy_tree SRC DST : every file of SRC (depth <= 3), app.conf last (the supervisor declares an app by its app.conf)
    typeset s
    [ -d "$2" ] || act "mkdir" $MKDIR "$2" 2>/dev/null
    for s in $1/*; do
        [ -e "$s" ] || continue
        [ "${s##*/}" = app.conf ] && [ "$3" = top ] && continue
        if [ -d "$s" ]; then copy_tree $s $2/${s##*/} || return 1
        else act "copy" $CP "$s" "$2/${s##*/}" || return 1
             act "owner-writable (update/uninstall remove it)" $CHMOD u+w "$2/${s##*/}" || return 1
             [ $DRY = 1 ] || $CMP "$s" "$2/${s##*/}" >/dev/null 2>&1 || { say "verify failed: $2/${s##*/}"; return 1; }; fi
    done
    if [ "$3" = top ]; then act "copy (last: the supervisor declares the app now)" $CP "$1/app.conf" "$2/app.conf" || return 1
        act "owner-writable" $CHMOD u+w "$2/app.conf" || return 1; fi
    return 0
}

cmd=$1; name=$2; src=$3
for a in "$@"; do [ "$a" = --dry-run ] && DRY=1; done
[ "$src" = --dry-run ] && src=
[ -d $A ] || [ "$cmd" = list ] || die "$A missing: the platform is not installed (car/installer: install.sh)"
[ -x $PROBE ] || die "$PROBE missing: the platform is not installed"
case "$cmd" in
install)
    valid "$name" || die "app name '$name': 1-15 characters a-z 0-9 _ -"
    [ -n "$src" ] && [ -f "$src/app.conf" ] || die "no $src/app.conf: upload the app's files first"
    for f in BOOT DISABLE; do [ ! -e "$src/$f" ] || die "the upload holds $f: only the user sets it, on the CIC"; done
    say "== app.sh install $name from $src  dry-run=$DRY"
    chosen=
    if [ -e $A/$name/app.conf ]; then
        # settings the app keeps across an update: keep=FILE lines of the NEW app.conf, copied from the installed app into the upload
        $GREP '^keep=' "$src/app.conf" 2>/dev/null | while IFS== read k f; do
            case "$f" in ''|.*|*/*) say "ignored keep=$f (a plain file name of the app directory only)"; continue;; esac
            [ -f "$A/$name/$f" ] && act "keep $f (the installed app's)" $CP "$A/$name/$f" "$src/$f"
        done
        for f in BOOT DISABLE; do [ -e "$A/$name/$f" ] && chosen="$chosen $f"; done
        stop_app $name
        act "remove the old version" $RM -r $A/$name </dev/null; gone $A/$name || die "rm $A/$name"
        [ -z "$chosen" ] || act "mkdir" $MKDIR $A/$name || die "mkdir $A/$name"
        for f in $chosen; do act "keep the user's choice" $TOUCH $A/$name/$f || die "touch $A/$name/$f"; done
    fi
    copy_tree "$src" "$A/$name" top || die "copy failed: run  ksh $0 uninstall $name  then install again"
    act "sync (on the disk now)" $SYNC
    [ $DRY = 1 ] || { i=0; while [ -z "$(slotline $name)" ] && [ $i -lt 10 ]; do $SLEEP 1; i=$((i + 1)); done
        [ -n "$(slotline $name)" ] && say "declared $name: $(slotline $name | { read a b rest; echo slot $b; })" || say "NOTE $name is installed; the supervisor has not declared it yet (is it running? verify.sh)"; }
    say "== done: $name is on the HDD (no flash write).  HMI: CD/Multimedia -> the platform's entry -> Open";;
uninstall)
    valid "$name" || die "app name '$name'"
    [ -e $A/$name ] || { say "no $A/$name: nothing to do"; exit 0; }
    say "== app.sh uninstall $name  dry-run=$DRY"
    stop_app $name
    act "remove the app (its files and settings)" $RM -r $A/$name </dev/null; gone $A/$name || die "rm $A/$name"
    act "sync (on the disk now)" $SYNC
    [ $DRY = 1 ] || { i=0; while [ -n "$(slotline $name)" ] && [ $i -lt 10 ]; do $SLEEP 1; i=$((i + 1)); done
        [ -z "$(slotline $name)" ] && say "slot of $name freed" || say "NOTE the supervisor still lists $name (is it running? verify.sh)"; }
    say "== done: $name removed (no flash write)";;
list)
    $PROBE apps
    for d in $A/*; do [ -f $d/app.conf ] && echo "disk  ${d##*/}$([ -e $d/DISABLE ] && echo '  (DISABLE)')$([ -e $d/BOOT ] && echo '  (BOOT)')"; done;;
*)  echo "usage: ksh $0 install NAME SRCDIR | uninstall NAME | list  [--dry-run]"; exit 2;;
esac
exit 0
