#!/bin/ksh
# CIC READ-ONLY one-shot dump. Writes ONLY to /fs/usb0 (the stick). Never writes
# flash, never remounts rw, never changes the car. hbautorun = which trigger
# filename the CIC executed (so we learn the real trigger). A mkdir-lock makes the
# heavy dump run once even if several triggers fire.
PATH=/bin:/usr/bin:/sbin:/usr/sbin:/opt/bin:/mnt/EFS_RO/opt/bin:/mnt/EFS_RO/bin:/proc/boot
USB=/fs/usb0
LABEL="hbautorun"

# immediate marker: proves THIS trigger fired, even if the dump is locked/fails
echo "FIRED trigger=$LABEL at: $(date 2>&1)" >  "$USB/FIRED_$LABEL.txt" 2>&1
echo "id: $(id 2>&1)"                          >> "$USB/FIRED_$LABEL.txt" 2>&1
echo "pwd: $(pwd 2>&1)"                         >> "$USB/FIRED_$LABEL.txt" 2>&1

D="$USB/CICDUMP"
if ! mkdir "$D" 2>/dev/null ; then
  echo "dump already claimed by another trigger; exiting" >> "$USB/FIRED_$LABEL.txt" 2>&1
  exit 0
fi
mkdir -p "$D/info" "$D/files" "$D/flash" 2>/dev/null
LOG="$D/_LOG.txt"
T0=$(date +%s 2>/dev/null || echo 0)
step() { N=$(date +%s 2>/dev/null || echo 0); echo "[$(date 2>&1)] (+$((N - T0))s) $*" >> "$LOG" 2>&1; }
space() { echo "   df:" >> "$LOG" 2>&1; df -h >> "$LOG" 2>&1; }

echo "CICDUMP start trigger=$LABEL" > "$LOG" 2>&1
step "begin; uname=$(uname -a 2>&1)"

# ---------- A. recon (fast) ----------
step "recon: system info"
{ echo "## uname"; uname -a; echo "## id"; id; echo "## date"; date; } > "$D/info/system.txt" 2>&1
mount           > "$D/info/mount.txt"    2>&1
df -h           > "$D/info/df.txt"       2>&1
ls -l /         > "$D/info/root.txt"     2>&1
ls -l /dev      > "$D/info/dev.txt"      2>&1
ls -l /dev/fs0* > "$D/info/dev_fs0.txt"  2>&1
ls -l /mnt      > "$D/info/mnt.txt"      2>&1
ifconfig -a     > "$D/info/ifconfig.txt" 2>&1
netstat -an     > "$D/info/netstat.txt"  2>&1
netstat -rn     > "$D/info/route.txt"    2>&1
pidin           > "$D/info/pidin.txt"    2>&1
ps              > "$D/info/ps.txt"       2>&1
cat /etc/starter.cfg > "$D/info/starter.cfg" 2>&1
cat /etc/mcd.conf    > "$D/info/mcd.conf"    2>&1
cat /etc/passwd      > "$D/info/passwd.txt"  2>&1
cat /etc/shadow      > "$D/info/shadow.txt"  2>&1
cat /etc/inetd.conf  > "$D/info/inetd.conf"  2>&1
cat /etc/services    > "$D/info/services.txt" 2>&1
step "recon done"; space

# ---------- B. directory trees ----------
step "listings begin"
for p in /etc /proc/boot /bin /sbin /usr /mnt/EFS_RO /mnt/HBpersistence /mnt/persistency /mnt/logistics /mnt/equalizing /mnt/hbdebug /mnt/hbuser ; do
  n=$(echo "$p" | sed 's#/#_#g')
  ls -lR "$p" > "$D/info/tree$n.txt" 2>&1
done
step "listings done"; space

# ---------- C. file copies (most valuable first) ----------
grab() { step "copy $1 -> files/$2"; mkdir -p "$D/files/$2" 2>/dev/null; cp -R "$1" "$D/files/$2"/ >> "$LOG" 2>&1; }
grab /etc               etc
grab /proc/boot         proc_boot
grab /mnt/persistency   persistency
grab /mnt/HBpersistence HBpersistence
grab /bin               bin
grab /sbin              sbin
grab /usr/Hmi           usr_Hmi
grab /usr/bin           usr_bin
grab /usr/sbin          usr_sbin
grab /usr/lib           usr_lib
grab /mnt/EFS_RO        EFS_RO
grab /mnt/logistics     logistics
grab /mnt/equalizing    equalizing
grab /mnt/hbdebug       hbdebug
step "file copies done"; space

# ---------- D. raw flash partition images (device->file ONLY; last) ----------
for n in 0 1 2 3 4 5 6 7 ; do
  dev="/dev/fs0p$n"
  if test -e "$dev" ; then
    step "dump $dev -> flash/fs0p$n.img"
    cp "$dev" "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    ls -l "$D/flash/fs0p$n.img" >> "$LOG" 2>&1
    space
  fi
done

step "ALL DONE"
echo "CICDUMP complete trigger=$LABEL" >> "$LOG" 2>&1
