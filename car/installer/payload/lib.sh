# lib.sh -- shared by install.sh / uninstall.sh / verify.sh.  POSIX ksh (QNX 6.3.2 ksh), run as root from a telnet or ssh shell.
# Absolute tool paths only: the unit's PATH is effectively empty (car/tools/SSH-HANDOFF.md section 0).  Car paths, all proven present
# on this unit (docs/research/SSH-ON-CIC.md C6, archive/analysis/boot/ifs-directory-listing.txt, private/dumps/live-ftp-20261215/mnt/EFS_RO).
CAT=/bin/cat; CP=/bin/cp; MV=/bin/mv; MKDIR=/bin/mkdir; MOUNT=/bin/mount; SYNC=/bin/sync; KSH=/bin/ksh
RM=/usr/bin/rm; TOUCH=/usr/bin/touch; PIDIN=/usr/bin/pidin
LS=/mnt/EFS_RO/bin/ls; SLEEP=/mnt/EFS_RO/bin/sleep
CHMOD=/mnt/EFS_RO/opt/bin/chmod; CMP=/mnt/EFS_RO/opt/bin/cmp; GREP=/mnt/EFS_RO/opt/bin/grep
NETSTAT=/usr/bin/netstat; [ -x $NETSTAT ] || NETSTAT=/mnt/EFS_RO/opt/bin/netstat

# ---- fixed locations (never derived from input) ----
STAGE=/mnt/hbuser/cicapps-stage          # what stage.py uploaded over FTP (HDD)
APPS=/mnt/hbuser/cicapps                 # the platform on the HDD: supervisor, boot.sh, app.sh, config, logs, entropy pools, apps/
SSHD_DIR=/mnt/hbuser/openssh             # the car-proven sshd layout (compiled-in prefix; car/tools/SSH-HANDOFF.md)
BACKUPS=/mnt/hbuser/cicapps-backup       # Plugins tree backups (HDD)
EFS=/mnt/EFS_RO
PLUGINS=/mnt/EFS_RO/Hmi/data/ro/Plugins
PDIR=APP                                 # 3 characters: only 3-character plugin directories were seen to load (native-app-architecture.md 1.1)
TARGET=/mnt/EFS_RO/Hmi/data/ro/Plugins/APP   # the platform shim (car/platform): the only plugin, for every app
PLUGIN_FILES="CicApps.manifest CicApps.xml CicApps.so"
PROBE=$STAGE/bin/cicprobe; [ -x $PROBE ] || PROBE=$APPS/bin/cicprobe

DRY=0; YES=0; LOG=/dev/null
say()  { echo "$*"; echo "$*" >> $LOG; }
die()  { say "ABORT: $*"; say "Nothing further was changed by this step."; exit 1; }
# act DESCRIPTION CMD ARGS... : every change goes through here, so --dry-run prints exactly what would run
act() {
    typeset d="$1"; shift
    if [ $DRY = 1 ]; then say "DRY-RUN  [$d]  $*"; return 0; fi
    say "RUN      [$d]  $*"
    "$@"
}
ms() { $PROBE ms 2>/dev/null || echo 0; }
fsize() { $PROBE size "$1" 2>/dev/null || echo -1; }
same() { $CMP "$1" "$2" >/dev/null 2>&1; }       # byte compare (no hash tool on the unit)
confirm() {   # confirm "question" "EXPECTED-ANSWER"
    if [ $YES = 1 ]; then say "CONFIRM  $1 -> pre-answered by -y"; return 0; fi
    echo "$1"; echo "Type $2 to continue, anything else aborts:"
    read ans
    [ "$ans" = "$2" ] || die "not confirmed"
    echo "CONFIRM  $1 -> $ans" >> $LOG
}
efs_ro() { [ "$($PROBE ro $EFS 2>/dev/null)" = 1 ]; }
# G2 window: mount -uw ... always followed by sync + mount -ur, also when a step inside failed
g2_open()  { act "G2: sync before remount" $SYNC; act "G2: EFS_RO read-write (window opens)" $MOUNT -uw $EFS || return 1; G2T0=$(ms); return 0; }
g2_close() { act "G2: sync" $SYNC; act "G2: EFS_RO read-only (window closes)" $MOUNT -ur $EFS; G2T1=$(ms)
             [ $DRY = 1 ] || { efs_ro && say "G2: EFS_RO is read-only again (window $((G2T1 - G2T0)) ms)" || say "WARNING: EFS_RO is NOT read-only: run  $MOUNT -ur $EFS  now"; }; }
