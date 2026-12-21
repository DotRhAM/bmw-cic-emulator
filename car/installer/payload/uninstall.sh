#!/bin/ksh
# uninstall.sh -- remove what install.sh added, nothing else.
#   ksh /mnt/hbuser/cicapps-stage/uninstall.sh [--dry-run] [-y] [--keep-hdd] [--remove-sshd]
# WHAT THIS DOES TO THE UNIT (CLAUDE.md section 2):
#   PERSISTENT   creates /mnt/hbuser/cicapps/DISABLE first (the running supervisor stops sshd/entropy-pool/apps and exits
#                within ~1 s, running each app's restore hooks; it does nothing at later boots), then removes /mnt/hbuser/cicapps with
#                every installed app (unless --keep-hdd).
#                /mnt/hbuser/openssh is KEPT (it predates the installer: the manual SSH of car/tools/SSH-HANDOFF.md) unless --remove-sshd.
#   READ-ONLY    before the window: the live Plugins tree must match the Mac's backup (stage.py backup -> plugins-backup.txt; lib.sh
#                backup_check), as for the install (CLAUDE.md G2 "Before").  Run  stage.py backup  on the Mac first.
#   PERSISTENT+  (G2 procedure) removes ONLY /mnt/EFS_RO/Hmi/data/ro/Plugins/APP: its 3 named files, then the empty directory, inside
#                sync; mount -uw /mnt/EFS_RO; rm x3; rm -r <that dir>; sync; mount -ur /mnt/EFS_RO.
#                Refuses if the directory holds any file other than the 3 it installed.
#   NOT TOUCHED  every other EFS_RO file, /dev/fs0*, /mnt/HBpersistence, starter/inetd config, any system process; no reboot.
# After it: the USER reboots (CLAUDE.md H8); the HMI then boots exactly as before the install (rehearsed in the emulator).
. /mnt/hbuser/cicapps-stage/lib.sh || { echo "lib.sh missing"; exit 1; }
KEEP_HDD=0; RM_SSHD=0
for a in "$@"; do case "$a" in --dry-run) DRY=1;; -y) YES=1;; --keep-hdd) KEEP_HDD=1;; --remove-sshd) RM_SSHD=1;; *) echo "unknown option $a"; exit 2;; esac; done
STAMP=$($PROBE stamp 2>/dev/null); [ -n "$STAMP" ] || STAMP=0
while [ -e $STAGE/uninstall-$STAMP.log ]; do STAMP=$((STAMP + 1)); done
if [ $DRY = 1 ]; then LOG=/tmp/cicinst-uninstall-dryrun-$STAMP.log; else LOG=$STAGE/uninstall-$STAMP.log; fi
: > $LOG
T0=$(ms)
say "== cicapps uninstall  stamp $STAMP  dry-run=$DRY  log $LOG"
# ---- preflight (read-only) ----
for t in $CP $MKDIR $MOUNT $SYNC $RM $LS $CMP $TOUCH $GREP; do [ -x $t ] || die "tool $t not found"; done
efs_ro || die "$EFS is not read-only right now: stop and investigate before any flash step"
G2_NEEDED=0
if [ -d $TARGET ]; then
    for e in $TARGET/* $TARGET/.*; do
        n=${e##*/}; case "$n" in .|..|'*'|'.*') continue;; esac
        case " $PLUGIN_FILES " in *" $n "*) ;; *) die "$TARGET holds $n, which install.sh did not put there: refusing (remove it by hand under the G2 procedure)";; esac
    done
    G2_NEEDED=1
    backup_check || die "no verified backup of $PLUGINS on the Mac: nothing was changed (on the Mac: stage.py backup, then run this again)"
    confirm "G2 removal of $TARGET (user present, go-ahead for this action)" "G2"
    confirm "Stable power: engine running or a charger on the battery, for the whole flash step" "POWER"
else say "no $TARGET: nothing to remove on the flash"; fi
# ---- 1. stop the supervisor (kill switch) ----
if [ -d $APPS ]; then
    act "kill switch (supervisor stops its children and exits; does nothing at later boots)" $TOUCH $APPS/DISABLE
    if [ $DRY = 0 ]; then i=0; while [ $i -lt 10 ]; do SP=$($CAT /dev/shmem/cicsup.pid 2>/dev/null); [ -n "$SP" ] && kill -0 $SP 2>/dev/null || break; $SLEEP 1; i=$((i + 1)); done
        [ $i -lt 10 ] && say "supervisor not running" || say "WARNING: supervisor still running after 10 s (it will not start again at the next boot)"; fi
fi
# ---- 2. G2 removal ----
if [ $G2_NEEDED = 1 ]; then
    backup_check || die "the Plugins tree no longer matches the Mac's backup: nothing on the flash was changed"
    G2OK=1
    g2_open || die "mount -uw $EFS failed: nothing on the flash was changed"
    for f in $PLUGIN_FILES; do [ -f $TARGET/$f ] && { act "G2: remove our file" $RM $TARGET/$f || G2OK=0; }; done
    [ $G2OK = 1 ] && { act "G2: remove our (now empty) directory" $RM -r $TARGET || G2OK=0; }
    g2_close
    [ $G2OK = 1 ] || die "G2 removal incomplete: $($LS -la $TARGET 2>&1); EFS_RO is read-only again"
    [ $DRY = 1 ] || { [ -e $TARGET ] && die "$TARGET still exists" || say "G2: $TARGET removed"; }
fi
# ---- 3. HDD ----
if [ $KEEP_HDD = 0 ] && [ -d $APPS ]; then act "remove the supervisor tree (HDD)" $RM -r $APPS || die "rm $APPS"; fi
if [ $RM_SSHD = 1 ] && [ -d $SSHD_DIR ]; then act "remove sshd (HDD, --remove-sshd)" $RM -r $SSHD_DIR || die "rm $SSHD_DIR"; fi
act "sync (the HDD removal is on the disk before the user's reboot)" $SYNC
say "== uninstall done in $(( $(ms) - T0 )) ms.  The USER reboots; sshd/apps of this boot are already stopped."
if [ $G2_NEEDED = 1 ] && [ $DRY = 0 ]; then
cat <<EOF | while read l; do say "$l"; done
---- append to CIC-CHANGES.md (CLAUDE.md section 9) ----
## <YYYY-MM-DD HH:MM> - cicapps uninstall: plugin dir $PDIR removed (G2)
- Target:      $TARGET (fs0p3)$( [ $KEEP_HDD = 0 ] && echo ", $APPS (HDD)")
- Class:       PERSISTENT+ (G2) / PERSISTENT (HDD)
- Action:      ksh $STAGE/uninstall.sh  (log: $LOG)
- Backup:      on the Mac: $($GREP '^# mac ' $RECEIPT | { read h m p rest; echo $p; }) (stage.py backup; checked against the live tree right before the window)
- Rollback:    ksh $STAGE/install.sh (re-install)
- Verified:    after the reboot: HMI up, no APP in the plugin scan, no cicsup/sshd process
EOF
fi
exit 0
