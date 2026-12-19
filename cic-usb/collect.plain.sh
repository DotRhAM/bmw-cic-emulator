#!/bin/ksh
# CIC one-shot COLLECT: proof-of-exec + full read-only capture to the USB stick.
# SAFETY: writes ONLY to /fs/usb0. Never writes to flash, never remounts rw,
# never starts/stops services, never modifies the car. All operations are reads
# or copies out to the stick. Ordered most-valuable-first so a full/early-stopped
# stick still yields the key data. Raw flash partition images come LAST.
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=/fs/usb0
D="$USB/CICDUMP"
LOG="$D/_LOG.txt"

mkdir -p "$D/info" "$D/files" "$D/flash" 2>/dev/null

log() { echo "[$(date 2>/dev/null)] $*" >> "$LOG" 2>&1; }
space() { echo "-- df after $1 --" >> "$LOG" 2>&1; df -h >> "$LOG" 2>&1; }

echo "CICDUMP start" > "$LOG" 2>&1
log "uname: $(uname -a 2>&1)"
log "id: $(id 2>&1)"

# ---------- A. system recon (text) ----------
{ echo "## uname"; uname -a; echo; echo "## id"; id; echo; echo "## date"; date; } > "$D/info/system.txt" 2>&1
mount                 > "$D/info/mount.txt"     2>&1
df -h                 > "$D/info/df.txt"        2>&1
ls -l /               > "$D/info/root.txt"      2>&1
ls -l /dev            > "$D/info/dev.txt"       2>&1
ls -l /dev/fs0*       > "$D/info/dev_fs0.txt"   2>&1
ls -l /mnt            > "$D/info/mnt.txt"        2>&1
ifconfig -a           > "$D/info/ifconfig.txt"  2>&1
netstat -an           > "$D/info/netstat.txt"   2>&1
netstat -rn           > "$D/info/route.txt"     2>&1
pidin                 > "$D/info/pidin.txt"      2>&1
pidin -F "%a %b %N %p" args > "$D/info/pidin_args.txt" 2>&1
ps                    > "$D/info/ps.txt"         2>&1
cat /etc/starter.cfg  > "$D/info/starter.cfg"    2>&1
cat /etc/mcd.conf     > "$D/info/mcd.conf"       2>&1
cat /etc/passwd       > "$D/info/passwd.txt"     2>&1
cat /etc/shadow       > "$D/info/shadow.txt"     2>&1
cat /etc/inetd.conf   > "$D/info/inetd.conf"     2>&1
cat /etc/services     > "$D/info/services.txt"   2>&1
log "recon done"; space recon

# ---------- B. targeted directory trees (cheap, complete map) ----------
for p in /etc /proc/boot /bin /sbin /usr /mnt/EFS_RO /mnt/HBpersistence /mnt/persistency /mnt/logistics /mnt/equalizing /mnt/hbdebug /mnt/hbuser; do
  n=$(echo "$p" | sed 's#/#_#g')
  ls -lR "$p" > "$D/info/tree$n.txt" 2>&1
done
log "listings done"; space listings

# ---------- C. file-level copies (readable without QNX-FS extraction) ----------
grab() {  # grab <src> <destsubdir>
  dst="$D/files/$2"
  mkdir -p "$dst" 2>/dev/null
  log "copy $1 -> files/$2"
  cp -R "$1" "$dst"/ >> "$LOG" 2>&1
  space "copy $2"
}
grab /etc                 etc
grab /proc/boot           proc_boot
grab /mnt/persistency     persistency
grab /mnt/HBpersistence   HBpersistence
grab /bin                 bin
grab /sbin                sbin
grab /usr/Hmi             usr_Hmi
grab /usr/bin             usr_bin
grab /usr/sbin            usr_sbin
grab /usr/lib             usr_lib
grab /mnt/EFS_RO          EFS_RO
grab /mnt/logistics       logistics
grab /mnt/equalizing      equalizing
grab /mnt/hbdebug         hbdebug
log "file copies done"

# ---------- D. raw flash partition images (authoritative; LAST, biggest) ----------
# READ ONLY: source is the device, destination is a file on the stick.
# Never the reverse. Each partition logged with size.
for n in 0 1 2 3 4 5 6 7; do
  dev="/dev/fs0p$n"
  if test -e "$dev" ; then
    log "dump $dev -> flash/fs0p$n.img"
    cp "$dev" "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    ls -l "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    space "fs0p$n"
  fi
done

log "ALL DONE"
echo "CICDUMP complete" >> "$LOG" 2>&1
