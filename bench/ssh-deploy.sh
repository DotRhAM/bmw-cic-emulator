#!/bin/sh
# ssh-deploy.sh -- lay out and start sshd on the CIC, from files uploaded to
# /mnt/hbuser/tmp. Run ON THE UNIT, as root, in the car.
#
# Deliberately manual and non-persistent: nothing here survives a reboot, and
# the rollback is `ssh-deploy.sh stop`. No boot hooks, no /etc changes, no flash.
#
# Absolute tool paths, because this image has no useful PATH: chmod and sleep
# live under /mnt/EFS_RO, not /bin.
set -u

CHMOD=/mnt/EFS_RO/opt/bin/chmod
SLEEP=/mnt/EFS_RO/bin/sleep
SRC=/mnt/hbuser/tmp
DST=/mnt/hbuser/openssh
CONF="$DST/etc/sshd_config"

say() { echo "== $*"; }
need() { [ -f "$1" ] || { echo "MISSING: $1"; exit 1; }; }

case "${1:-start}" in
stop)
    say "stopping sshd"
    [ -f "$DST/sshd.pid" ] && kill "$(cat "$DST/sshd.pid")" 2>/dev/null
    pidof sshd >/dev/null 2>&1 && kill $(pidof sshd) 2>/dev/null
    pkill -f entropy-pool >/dev/null 2>&1
    rm -f "$DST/sshd.pid"
    say "sshd running now: $(pidof sshd 2>/dev/null || echo none)"
    say "rollback complete -- telnet/ftp only"
    ;;

start)
    say "layout in $DST"
    mkdir -p "$DST/sbin" "$DST/libexec" "$DST/bin" "$DST/etc" || exit 1
    for f in sbin/sshd libexec/sshd-session libexec/sshd-auth bin/entropy-pool \
             etc/sshd_config etc/authorized_keys etc/ssh_host_ed25519_key \
             etc/ssh_host_ed25519_key.pub entropy-pool-once.bin; do
        need "$SRC/$(basename "$f")"
        cp "$SRC/$(basename "$f")" "$DST/$f" || exit 1
    done

    say "modes (FTP strips the exec bit; sshd aborts without it)"
    $CHMOD 755 "$DST/sbin/sshd" "$DST/libexec/sshd-session" \
                "$DST/libexec/sshd-auth" "$DST/bin/entropy-pool" || exit 1
    $CHMOD 600 "$DST/etc/ssh_host_ed25519_key" "$DST/etc/authorized_keys"

    say "listen address in the config"
    grep -n "ListenAddress\|HostKey\|PidFile\|AuthorizedKeys\|StrictModes\|UsePAM" "$CONF" || true

    say "entropy pool first (sshd needs it; the pool file is consumed once)"
    "$DST/bin/entropy-pool" "$DST/entropy-pool-once.bin" > /tmp/egd.log 2>&1 &
    $SLEEP 2
    cat /tmp/egd.log

    say "config test (sshd -t) -- silent means OK"
    "$DST/sbin/sshd" -f "$CONF" -t && echo "  config OK" || {
        echo "  config FAILED -- do not start; see the message above"; exit 1; }

    say "starting sshd"
    "$DST/sbin/sshd" -f "$CONF"
    $SLEEP 2
    say "processes"
    pidof sshd 2>/dev/null && pidof entropy-pool 2>/dev/null
    say "done -- from the Mac: ssh -i <client-key> root@169.254.199.99"
    ;;
*)
    echo "usage: sh ssh-deploy.sh [start|stop]"; exit 2
    ;;
esac
