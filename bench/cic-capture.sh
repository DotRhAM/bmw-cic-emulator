#!/bin/sh
# cic-capture.sh -- run a guarded on-unit script over SSH and keep EVERYTHING on the Mac.
#
#   bench/cic-capture.sh TAG [--push LOCAL]... [--run SCRIPT.ksh] [--pull REMOTE]...
#
# Every run writes, under private/captures/bench/:
#   <UTC>-<TAG>.log        full transcript: header, push sizes, script, unit output
#   <UTC>-<TAG>/<file>     each --pull'ed file (byte copy via `cat`)
#
# Classes (CLAUDE.md §2):
#   --push  PERSISTENT : writes only to /mnt/hbuser/tmp/<basename>; nothing else allowed
#   --run   whatever the script does -- it is scanned for halt triggers (§5) first
#            and REFUSED if any appears; display scripts must use p_guard themselves
#   --pull  READ-ONLY  : `cat` of a file under /mnt/hbuser/ or /tmp/
#
# Examples:
#   bench/cic-capture.sh pbench --push out/p_bench --push out/p_guard --run bench/pbench-run.ksh
#   bench/cic-capture.sh old-doom --pull /mnt/hbuser/tmp/doom.out --pull /mnt/hbuser/tmp/doomguard.out
#
# Credentials: car/tools/cic.env (CIC_HOST, CIC_SSH_USER|CIC_USER, CIC_SSH_KEY); environment
# wins. The key is only handed to ssh(1); no password is used; nothing secret is logged.
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd)
REMOTE_DIR=/mnt/hbuser/tmp
LDP='export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib'

die() { echo "cic-capture: $*" >&2; exit 1; }

cfg() { # $1=key -> value from env, else car/tools/cic.env (parsed, never sourced)
    eval "v=\${$1:-}"
    if [ -z "$v" ] && [ -f "$REPO/car/tools/cic.env" ]; then
        v=$(grep -E "^$1=" "$REPO/car/tools/cic.env" | tail -1 | cut -d= -f2- | tr -d "\"'")
    fi
    printf '%s' "$v"
}

[ $# -ge 1 ] || die "usage: $0 TAG [--push LOCAL]... [--run SCRIPT] [--pull REMOTE]..."
TAG=$1; shift
case "$TAG" in *[!A-Za-z0-9._-]*|'') die "TAG must be [A-Za-z0-9._-]" ;; esac

PUSH=""; PULL=""; RUN=""
while [ $# -gt 0 ]; do
    case "$1" in
        --push) [ $# -ge 2 ] || die "--push needs a file"; [ -f "$2" ] || die "no such file: $2"
                PUSH="$PUSH $2"; shift 2 ;;
        --pull) [ $# -ge 2 ] || die "--pull needs a path"
                case "$2" in /mnt/hbuser/*|/tmp/*) ;; *) die "--pull only under /mnt/hbuser/ or /tmp/: $2" ;; esac
                case "$2" in *..*|*[!A-Za-z0-9/._-]*) die "unsafe pull path: $2" ;; esac
                PULL="$PULL $2"; shift 2 ;;
        --run)  [ $# -ge 2 ] || die "--run needs a script"; [ -f "$2" ] || die "no such script: $2"
                RUN=$2; shift 2 ;;
        *) die "unknown argument: $1" ;;
    esac
done
[ -n "$PUSH$PULL$RUN" ] || die "nothing to do"

# --- halt-trigger scan (CLAUDE.md §5). Comments are ignored; everything else counts.
if [ -n "$RUN" ]; then
    HITS=$(grep -v '^[[:space:]]*#' "$RUN" | grep -nE \
        '/dev/fs0|fs0p|flashit|devf-generic|mount[[:space:]]+-u|mkqnx6fs|chkfsys|chkqnx6fs|rm[[:space:]]+-rf[[:space:]]+/mnt|(^|[^a-z_])slay([^a-z_]|$)|(^|[^a-z_])(reboot|shutdown|poweroff)([^a-z_]|$)|(^|[^a-z_])dd[[:space:]]|HBpersistence|EFS_RO/[^[:space:]]*[[:space:]]*>|NO_HMI_WATCHDOG|CicHighEceUsaRoot|procnto')
    [ -z "$HITS" ] || { echo "$HITS" >&2; die "REFUSED: halt trigger in $RUN (CLAUDE.md §5) -- needs the user, not this tool"; }
fi

HOST=$(cfg CIC_HOST); [ -n "$HOST" ] || HOST=169.254.199.99
USER_=$(cfg CIC_SSH_USER); [ -n "$USER_" ] || USER_=$(cfg CIC_USER); [ -n "$USER_" ] || USER_=root
KEY=$(cfg CIC_SSH_KEY); [ -n "$KEY" ] || KEY="$REPO/car/tools/cic_client_ed25519"
[ -f "$KEY" ] || die "SSH key not found (set CIC_SSH_KEY)"

SSH() { /usr/bin/ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
        -o BatchMode=yes -o ConnectTimeout=10 -o LogLevel=ERROR -o IdentitiesOnly=yes \
        -o ServerAliveInterval=5 -o ServerAliveCountMax=6 "$USER_@$HOST" "$@"; }

STAMP=$(date -u +%Y%m%dT%H%M%SZ)
OUTDIR="$REPO/private/captures/bench"
LOG="$OUTDIR/$STAMP-$TAG.log"
mkdir -p "$OUTDIR" || die "cannot create $OUTDIR"

log() { echo "$*" | tee -a "$LOG"; }

log "# cic-capture tag=$TAG utc=$STAMP host=$HOST user=$USER_"
log "# push=[${PUSH# }] run=[${RUN}] pull=[${PULL# }]"

SSH 'echo cic-capture-ok' 2>&1 | grep -q cic-capture-ok || die "SSH probe failed (is sshd started on the unit?)"

# --- push (PERSISTENT, /mnt/hbuser/tmp only)
for f in $PUSH; do
    name=$(basename "$f")
    size=$(wc -c < "$f" | tr -d ' ')
    sum=$(shasum -a 256 "$f" | cut -c1-16)
    log "## push $f -> $REMOTE_DIR/$name ($size B, sha256 ${sum}...) class=PERSISTENT"
    SSH "cat > $REMOTE_DIR/$name" < "$f" || die "push failed: $name"
    rsize=$(SSH "/bin/ls -l $REMOTE_DIR/$name" | awk '{print $5}')
    [ "$rsize" = "$size" ] || die "size mismatch for $name: local $size, unit ${rsize:-?}"
    log "   ok, unit size $rsize"
done

# --- run
if [ -n "$RUN" ]; then
    rname=$(basename "$RUN")
    log "## script $RUN"
    sed 's/^/   | /' "$RUN" >> "$LOG"
    SSH "cat > $REMOTE_DIR/$rname" < "$RUN" || die "push failed: $rname"
    log "## run $REMOTE_DIR/$rname  ($(date -u +%H:%M:%SZ))"
    SSH "$LDP; cd $REMOTE_DIR && /bin/sh ./$rname" 2>&1 | tee -a "$LOG"
    log "## run exit=$?  ($(date -u +%H:%M:%SZ))"
fi

# --- pull (READ-ONLY)
if [ -n "$PULL" ]; then
    mkdir -p "$OUTDIR/$STAMP-$TAG"
    for p in $PULL; do
        dst="$OUTDIR/$STAMP-$TAG/$(basename "$p")"
        if SSH "/bin/cat $p" > "$dst" 2>/dev/null; then
            log "## pull $p -> private/captures/bench/$STAMP-$TAG/$(basename "$p") ($(wc -c < "$dst" | tr -d ' ') B) class=READ-ONLY"
        else
            rm -f "$dst"; log "## pull $p FAILED (missing?)"
        fi
    done
fi
log "# done -> $LOG"
