#!/usr/bin/env python3
"""Client + safety guard for the CIC head unit (QNX 6.3.2, SH-4) on the OBD->ENET link.

One reusable entry point for the things that are known to work against the live
unit at 169.254.199.99:

  ssh         PRIMARY since 2026-12-16: one /usr/bin/ssh per command, publickey
              only, BatchMode=yes so a rejected key fails fast instead of hanging
  telnet      FALLBACK: /usr/bin/nc over a pipe (Python's socket.connect() to this
              host intermittently dies with "No route to host" while nc/curl reach
              it in the same second -- never use raw sockets for the telnet
              session). Manual IAC negotiation (WONT every DO, DONT every WILL),
              PATH exported right after login because the bare shell has none
  ftp         ACTIVE mode only -- PASV advertises the unit's unroutable 160.48.x

Transport selection (--transport ssh|telnet|auto, default auto): SSH is chosen
only when the client key file exists, is 0600, and a one-command probe succeeds;
otherwise the telnet fallback is used. Either way the chosen transport is printed.

Read-only by default. Every command passes through guard() before it is sent;
the guard is the machine-checkable half of CLAUDE.md, because the
target is a live vehicle and a flash write has no recovery path. The guard runs
once, in dispatch(), which is the only code that hands a command to a transport
-- so SSH and telnet are guarded by exactly the same code.

The unit's quirk list still applies over SSH: `uname`, `id`, `pidof`, `grep`,
`head`, `tail`, `wc`, `date`, `find`, `sed`, `awk` are all absent. Nothing here
depends on them; commands are written with absolute tool paths.

Usage:
  python car/tools/connect.py info
  python car/tools/connect.py run "uname -a" "/usr/bin/pidin | /usr/bin/grep -c proc"
  python car/tools/connect.py shell                       # type at the "cic>" prompt
  printf 'uname -a\n' | python car/tools/connect.py shell  # piped, non-interactive
  python car/tools/connect.py shell -- "ls /mnt/hbuser"    # command list, no stdin
  python car/tools/connect.py --transport telnet run "/bin/ls /mnt"
  python car/tools/connect.py --dry-run run "cp /mnt/hbuser/x /dev/fs0p3"
  python car/tools/connect.py ftp ls /mnt/logistics
  python car/tools/connect.py ftp get /mnt/logistics/vin ./vin.bin
"""
import argparse, ftplib, os, re, select, shlex, socket, subprocess, sys, tempfile, time

HOST = "169.254.199.99"
MACOS = sys.platform == "darwin"
NC = "/usr/bin/nc"
CURL = "/usr/bin/curl"
SSH = "/usr/bin/ssh"
PORT_TELNET, PORT_FTP, PORT_SSH = 23, 21, 22

# Ports worth knowing about on this unit (see FINDINGS.md §2).
PORTS = [(21, "ftp"), (22, "ssh"), (23, "telnet"), (80, "http"), (443, "https"),
         (6801, "HSFZ diag"), (6811, "HSFZ ident"), (13400, "DoIP")]

# The telnet session lands with an empty PATH; `date`/`head`/`id` are all "not
# found" until this runs. Sent once, right after login.
PATH_EXPORT = "export PATH=/proc/boot:/bin:/sbin:/usr/bin:/usr/sbin"
# Verified by `ls` on the unit. Note what is NOT here: grep, head, tail, wc,
# uname, date, id, find, sed, awk, netstat. Filtering is done on the Mac
# (see local_stages).
TOOLS = {"pidin": "/usr/bin/pidin", "mount": "/bin/mount",
         "sloginfo": "/bin/sloginfo", "ifconfig": "/sbin/ifconfig",
         "cat": "/bin/cat", "ls": "/bin/ls"}
TOOLS_HINT = ("proven tool paths: " + ", ".join(f"{k}={v}" for k, v in TOOLS.items()) +
              "  |  absent from this image: grep/head/tail/wc/uname/date/id/find/"
              "sed/awk/netstat -- filtering is emulated on the Mac")
# What to use instead when the unit says "not found" (each verified/derivable here).
SUBS = {"uname": "identity -> `/usr/bin/pidin syspage` (CPU/board) + `/bin/cat /proc/boot/.script`"
                 " (SYSNAME=nto, 'Welcome QNX6.3 - Harman/Becker BMW L6')",
        "grep": "emulated locally by this client (pipeline tail only)",
        "head": "emulated locally by this client",
        "tail": "emulated locally by this client",
        "wc": "emulated locally by this client",
        "date": "no clock tool on the unit; timestamp on the Mac side",
        "id": "the telnet session is already root; `/usr/bin/pidin` shows owners",
        "find": "walk it with `/bin/ls` and filter on the Mac",
        "sed": "no text edits on the unit -- copy down and edit on the Mac",
        "awk": "do the reduction on the Mac"}

PROMPT = r"target:[^\r\n]*[>#]"
IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240

# --------------------------------------------------------------- configuration
# Tools never read data out of prose documents. Credentials and host settings
# live in car/tools/cic.env (see car/tools/cic.env.example); environment variables win,
# so a one-off run can override without editing the file. Parsing FINDINGS.md for
# the password was removed on 2026-12-16: a reworded sentence must never be able
# to break the login, and a tool must never learn to scrape documents for data.
# The four options that make ssh(1) safe for an unattended run against a live
# vehicle. BatchMode=yes is the load-bearing one: with a prompt suppressed it
# exits 255 in milliseconds instead of sitting on a keyboard-interactive
# prompt, which is exactly the failure that poisoned the telnet session.
SSH_OPTS = ["-o", "StrictHostKeyChecking=no",    # no known_hosts file exists
            "-o", "UserKnownHostsFile=/dev/null",  # never write one either
            "-o", "BatchMode=yes",                 # fail fast, never prompt
            "-o", "ConnectTimeout=10",
            "-o", "LogLevel=ERROR",                # keep the "added to ..." noise out
            "-o", "IdentitiesOnly=yes"]            # only the key we name


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cictarget                  # CIC_TARGET=car (default) | emu | emu:NAME -- car/tools/cictarget.py
# Where the SSH client key is expected to live unless CIC_SSH_KEY says otherwise.
# The key is never read by this client -- only handed to ssh(1) -- and no
# password is ever used on the SSH path.
DEFAULT_SSH_KEY = cictarget.paths.CAR_SSH_KEY


def config():
    """Merged settings of the current target (car/tools/cictarget.py): the car's
    car/tools/cic.env, or a running emulated unit's target.env; environment wins.
    The guard is the same for both: an emulated unit is where it gets tested."""
    return cictarget.config()


HOST = config().get("CIC_HOST") or HOST      # CIC_HOST may override the default
PORT_TELNET, PORT_FTP, PORT_SSH = (int(config()[k]) for k in ("CIC_TELNET_PORT", "CIC_FTP_PORT", "CIC_SSH_PORT"))
IFACE = config().get("CIC_IFACE") or ("en8" if MACOS else None)   # None: whichever interface has a 169.254 address
FTP_ADVERTISE = config().get("CIC_FTP_ADVERTISE")   # emulated unit: the QEMU host alias active-mode PORT must name

SECRETS = []                      # every string that must never be printed


# ---------------------------------------------------------------- output utils
def redact(s):
    """Scrub anything credential-shaped before it can reach a terminal or log."""
    for sec in SECRETS:
        if sec:
            s = s.replace(sec, "***")
    return s


def emit(s):
    sys.stdout.write(redact(s))
    sys.stdout.flush()


def tidy(text, line):
    """Drop the command echo + the trailing shell prompt from a captured reply."""
    t = text.replace("\r", "")
    t = re.sub(r"\x1b\[[0-9;]*[A-Za-z]|\x1b[()][A-Za-z0-9]", "", t)   # crude ANSI kill
    t = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", t)   # ksh echo pads with NULs
    out = []
    for ln in t.split("\n"):
        s = ln.rstrip()
        m = re.search(PROMPT, s)
        if m:                                         # strip prompt + anything after
            s = s[:m.start()]
        out.append(s)
    while out and not out[0].strip():                 # leading blanks
        out.pop(0)
    rest = line.strip()                               # echoed command (may wrap at 80)
    while out and out[0].strip() and rest.startswith(out[0].strip()):
        rest = rest[len(out.pop(0).strip()):].lstrip()
    while out and not out[-1].strip():                # trailing blanks
        out.pop()
    return out


def cap(lines, n):
    """Bounded output: keep the head of the reply, say how much was dropped."""
    if len(lines) <= n:
        return lines
    return lines[:n] + [f"[... {len(lines) - n} more lines not shown (--lines N)]"]


# The image has no grep/head/tail/wc, so a pipeline ending in one of those gets
# its upstream run as-is and the stage emulated here -- identical output, and it
# saves every agent from rediscovering "ksh: grep: not found".
STAGE_RX = re.compile(r"^\s*(?:/usr/bin/|/bin/)?(grep|head|tail|wc)\b(.*)$", re.S)


def _stage(tail):
    """-> callable(lines)->lines for one absent-tool pipeline stage, or (None, '')."""
    m = STAGE_RX.match(tail)
    if not m:
        return None, ""
    tool, argv = m.group(1), m.group(2).split()
    flags = [a for a in argv if a.startswith("-")]
    word = [a for a in argv if not a.startswith("-")]
    if tool == "grep":
        if not word:
            return None, ""
        rx = re.compile(word[0], re.I if any("i" in f for f in flags) else 0)
        inv = any("v" in f for f in flags)
        count = any("c" in f for f in flags)
        def fn(lines):
            hit = [l for l in lines if bool(rx.search(l)) != inv]
            return [str(len(hit))] if count else hit
        return fn, f"grep {word[0]!r} emulated locally (not in this image)"
    if tool in ("head", "tail"):
        n = next((int(a.lstrip("-")) for a in argv if a.lstrip("-").isdigit()), 10)
        if tool == "head":
            return (lambda ls: ls[:n]), f"head -{n} emulated locally"
        return (lambda ls: ls[-n:]), f"tail -{n} emulated locally"
    if tool == "wc":
        return (lambda ls: [f"{len(ls)}"]), "wc -l emulated locally"
    return None, ""


def local_stages(cmd):
    """Peel absent-tool stages off the right of a pipeline.

    -> (command_to_actually_send, [filters in pipeline order], notes)
    Only the tail stage of a pipeline is peeled, repeatedly, so `a | grep x |
    head -2` runs `a`, filters, then slices. The guard always sees the command
    as the operator typed it."""
    stages, notes = [], []
    head = cmd.strip()
    while True:
        i = head.rfind("|")
        if i < 0:
            break
        fn, note = _stage(head[i + 1:])
        if fn is None:
            break
        stages.insert(0, fn)
        notes.append(note)
        head = head[:i].strip()
    return head, stages, notes


# --------------------------------------------------------------- credentials
def credentials():
    """The unit's login, from car/tools/cic.env or the environment.

    Never printed, logged, written, or embedded: SECRETS makes every print go
    through redact(), so an accidental echo upstream still cannot leak it.
    """
    cfg = config()
    u, p = cfg.get("CIC_USER"), cfg.get("CIC_PASS")
    if not (u and p):
        sys.exit("[!] no CIC credentials.\n"
                 "    Put CIC_USER / CIC_PASS in car/tools/cic.env "
                 "(copy car/tools/cic.env.example)\n"
                 "    or export them in the environment.")
    SECRETS.append(p)             # password only: redacting "root" would mangle paths
    return u, p


# =============================================================================
# THE GUARD -- refuse anything that can brick the car or change its boot state.
# =============================================================================
# A simple command is classified by its DESTINATIONS, never by the appearance of
# a token: `cp /dev/fs0p3 /mnt/hbuser/x` reads flash (allowed, documented dump),
# `cp /mnt/hbuser/x /dev/fs0p3` writes flash (refused).
PROTECTED = ("/mnt/hbpersistence", "/mnt/efs_ro", "/mnt/equalizing", "/mnt/logistics")
FLASH_TOOLS = {"flashit", "devf-generic", "mkqnx6fs", "chkqnx6fs", "chkfsys",
               "flashctl"}          # flashctl isn't named in the ruleset but is the
                                     # same class of tool: raw flash, no recovery.
KILL_TOOLS = {"slay", "kill", "killall", "pkill"}
PROC_GUARDED = re.compile(r"(?i)cichigh|procnto|hmimain|srv-starter")
# H7 devices (/dev/eeprom = coding store, /dev/nvram, /dev/sysregs) are write-refused like block devices.
# fs<hex>: devf array names above 9 (the emulator's /dev/fsA*).
RAW_DEV = re.compile(r"^/dev/(fs[0-9a-fA-F]|hd\d|cd\d|sd\d|ram\d|umass\d|eeprom|nvram|sysregs)")
FLASH_DEV = re.compile(r"^/dev/fs0")
POWER = {"reboot", "shutdown", "poweroff", "halt"}

R_FLASH_TOOL = """\
REFUSED  [R1 flash-tool]  command {cmd!r} invokes {tool!r}.
  This tool writes raw flash and there is no reflash path on this unit: a wrong
  invocation bricks the car permanently. The ruleset forbids it outright.
  Do NOT retry, rephrase, or pipe it through another binary.
  ACTION: escalate to the human operator with the exact intent. A dump is done
  with `cp /dev/fs0pX /mnt/hbuser/<name>` (read-only), never with these tools."""

R_MOUNT_RO = """\
REFUSED  [R2 flash-remount]  {cmd!r} remounts a filesystem read-write.
  `mount -uw` turns /mnt/EFS_RO writable and is on the halt list -- a bad write
  there leaves the unit unable to boot.
  ACTION: read /mnt/EFS_RO as-is, or escalate to the human for a reviewed plan.
  (`mount` alone, to list mounts, is fine.)"""

R_FLASH_DEST = """\
REFUSED  [R3 flash-write]  destination {dest!r} is a raw flash partition.
  Writes to /dev/fs0* are the brick. There is no backup path, no undo, and the
  car does not come back from it.
  ACTION: if you meant to READ flash, the destination must be the HDD:
  `cp /dev/fs0p3 /mnt/hbuser/fs0p3.img`. Reading is fine; writing is not.
  Otherwise escalate to the human."""

R_RAW_DEV = """\
REFUSED  [R4 raw-device-write]  destination {dest!r} is a raw block device.
  Writing a block device in place is unrecoverable on this unit (the HDD holds
  nav, persistence and user data). The written ruleset names /dev/fs0*; this
  blocks the same class of write anywhere under /dev.
  ACTION: write to a file in /mnt/hbuser instead, or escalate to the human."""

R_PROTECTED = """\
REFUSED  [R5 protected-tree-write]  destination {dest!r} is inside a protected tree.
  Trees: /mnt/HBpersistence (boot flags, FSC certs, coding), /mnt/EFS_RO (flash
  rootfs), /mnt/equalizing, /mnt/logistics.
  Writing, deleting or chmod-ing here can change how the unit boots, or kill the
  app that owns system shutdown.
  ACTION: reading from these trees is fine (`ls`, `cat`, and `cp` FROM them to
  /mnt/hbuser are allowed). For any write here, escalate to the human -- it
  needs a reviewed plan, not a shell command."""

R_PROC = """\
REFUSED  [R6 process-target]  {cmd!r} would signal a protected process ({proc!r}).
  CicHighEceUsaRoot owns system shutdown: if it dies the car reboots, and
  procnto/HmiMain take the unit with them.
  ACTION: leave it running. If it looks wedged, collect evidence first
  (`/usr/bin/pidin`, `/usr/bin/sloginfo`) and escalate to the human."""

R_POWER = """\
REFUSED  [R7 power]  {cmd!r} would reboot/shut down the unit.
  Power state on a live vehicle is the human's call, not a script's.
  ACTION: escalate to the human operator and say what state you need."""

R_READONLY = """\
REFUSED  [R8 read-only-default]  {cmd!r} writes to {dest!r}.
  This client is read-only unless --allow-write is passed; that flag only
  permits ordinary writes (e.g. /mnt/hbuser scratch) and does NOT lift R1-R7.
  ACTION: re-run with --allow-write if the write is intended and reviewed."""

R_PARSE = """\
REFUSED  [R0 unparseable]  {cmd!r}: {err}.
  The guard fails closed: it sends only what it can classify with certainty.
  Shell expansion ($VAR, ${{}}, `...`, $(...)), newlines, backslashes, subshells,
  braces, shell keywords (if/for/while/case/!), here-documents and variable
  assignments hide what will really run, so they are never sent.
  ACTION: write the command as plain words with absolute paths, or escalate to
  the human."""

R_UNKNOWN = """\
REFUSED  [R9 unclassified]  {cmd!r}: the guard does not know {what!r}.
  Default deny: only commands whose effect the guard can classify are sent
  (read-only tools, the writers whose destinations it checks, and the few
  reviewed programs of this project). Wrappers (env, exec, nohup, on, nice,
  time, xargs, eval), interpreters (awk, sed, perl) and unknown binaries could
  run anything, so they are refused.
  ACTION: use a classified command, or escalate to the human."""

R_RELATIVE = """\
REFUSED  [R10 unresolved-destination]  {cmd!r} writes to {dest!r}, which the guard
  cannot resolve to one absolute path (relative to an unknown directory, a glob,
  or ~). It could land anywhere, including a protected tree.
  ACTION: use an absolute destination (a `cd /abs/dir && ...` in the same line
  also counts), or escalate to the human."""

R_HALT = """\
REFUSED  [R11 halt-trigger]  {cmd!r} contains {trigger!r}, a CLAUDE.md section 5 halt
  trigger, outside the documented read forms (`cat /dev/fs0pN`,
  `cp /dev/fs0pN /mnt/hbuser/<file>`, `dd if=/dev/fs0pN of=/mnt/hbuser/<file>`).
  ACTION: stop and escalate to the human with the exact intent."""

R_INSTALLER = """\
REFUSED  [R12 G2-installer]  {cmd!r} runs the G2 installer.
  install.sh / uninstall.sh open the EFS_RO flash window (CLAUDE.md gate G2).
  G2 needs the user present and an explicit go-ahead for that session; the user
  runs it in a shell on the unit and answers its confirmations. Only
  `ksh <dir>/install.sh --dry-run` (or uninstall.sh --dry-run) may be sent from a
  tool; `-y` (pre-answered confirmations) never.
  ACTION: hand the command to the human."""


# ---- tokeniser ------------------------------------------------------------------
# Characters that make a shell do something the guard cannot see in the words
# themselves: expansion, command substitution, escapes, line breaks.
_META = [("\n", "a newline"), ("\r", "a carriage return"), ("`", "a backtick"),
         ("$", "a $ expansion"), ("\\", "a backslash")]
_SEPARATORS = {";", "&&", "||", "|", "&"}
_REDIRECTS = {">", ">>", ">|", "<", "<>", "&>", ">&", "<&"}
_KEYWORDS = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done",
             "case", "esac", "select", "function", "time", "!", "{", "}", "[[", "]]",
             "coproc"}
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _split(cmd):
    """Tokenise into simple commands -> ([(argv, redirs, sep_after), ...], None) or (None, err).

    redirs: [(kind, path)], kind 'write' or 'read'. sep_after: the operator that
    follows the command ('' at the end). Fails closed on anything it does not
    model (see R_PARSE)."""
    for ch, name in _META:
        if ch in cmd:
            return None, "it contains " + name
    try:                                                 # a quoted ';' or '>' is a word to the
        raw = shlex.shlex(cmd, posix=False, punctuation_chars="();<>|&")   # shell but an
        raw.whitespace_split = True                      # operator below: refuse it
        raw.commenters = ""
        for t in raw:
            if t[:1] in "'\"" and all(c in "();<>|&" for c in t[1:-1]):
                return None, "it quotes a shell operator (%s)" % t
        lex = shlex.shlex(cmd, posix=True, punctuation_chars="();<>|&")
        lex.whitespace_split = True
        lex.commenters = ""
        toks = list(lex)
    except ValueError as e:
        return None, str(e)
    cmds, argv, red, i = [], [], [], 0
    while i < len(toks):
        t = toks[i]
        if t and all(c in "();<>|&" for c in t):
            if t in ("(", ")") or "(" in t or ")" in t:
                return None, "it opens a subshell or group"
            if t in _REDIRECTS:
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if argv and argv[-1].isdigit() and len(argv[-1]) <= 2:
                    argv.pop()                           # `2>file`: fd prefix
                if t in (">&", "<&") and (nxt.isdigit() or nxt == "-"):
                    i += 2                               # 2>&1, >&2, <&-: no path
                    continue
                if not nxt or all(c in "();<>|&" for c in nxt):
                    return None, "a redirection has no target"
                red.append(("read" if t in ("<", "<&") else "write", nxt))
                i += 2
                continue
            if t in _SEPARATORS:
                if not argv and not red:
                    return None, "an operator has no command before it"
                cmds.append((argv, red, t))
                argv, red = [], []
                i += 1
                continue
            return None, "it uses the operator %r" % t  # <<, |&, ;;, &&& ...
        argv.append(t)
        i += 1
    if argv or red:
        cmds.append((argv, red, ""))
    elif cmds and cmds[-1][2] not in (";", "&"):
        return None, "it ends in an operator"
    for argv, red, _ in cmds:
        if not argv:
            return None, "a redirection has no command"
        if argv[0] in _KEYWORDS or argv[0].startswith("[["):
            return None, "it uses the shell keyword %r" % argv[0]
        if _ASSIGN.match(argv[0]) and os.path.basename(argv[0]) == argv[0]:
            return None, "it assigns a variable (%s)" % argv[0].split("=")[0]
        for a in argv + [p for _, p in red]:
            if a.startswith("~"):
                return None, "it uses ~ expansion"
    return cmds, None


# ---- paths ----------------------------------------------------------------------
_GLOB = re.compile(r"[*?\[]")


def _resolve(p, cwd):
    """An absolute, normalised path, or None when it cannot be known."""
    if not p or _GLOB.search(p):
        return None
    if p.startswith("/"):
        return "/" + os.path.normpath(p).lstrip("/")     # `//dev/fs0p3` -> /dev/fs0p3
    if cwd is None:
        return None
    return os.path.normpath(os.path.join(cwd, p))


# ---- the command table (default deny) --------------------------------------------
# Command words are taken by basename, and only from the system's own bin
# directories (a /tmp/ls is not ls).
_SYS_DIRS = ("/bin", "/sbin", "/usr/bin", "/usr/sbin", "/proc/boot",
             "/mnt/EFS_RO/bin", "/mnt/EFS_RO/opt/bin", "/mnt/EFS_RO/usr/bin")
READ_ONLY = {"ls", "cat", "echo", "print", "pidin", "sloginfo", "ps", "df", "du",
             "uname", "id", "pwd", "true", "false", "test", "[", "sleep", "use",
             "which", "whence", "type", "hd", "od", "md5", "cksum", "sum", "sha1sum",
             "sha256sum", "stat", "file", "grep", "egrep", "fgrep", "head", "tail",
             "wc", "cut", "tr", "strings", "ifconfig", "netstat",
             "cmp", "diff", "basename", "dirname", "sync", "cd", "find", "mount",
             "tar", "env", "export"}                    # no sort/uniq: both can write a file
# verbs whose every positional operand is a destination (mv/ln: sources are
# removed or become link targets, so they count too)
DEST_ALL = {"rm", "rmdir", "unlink", "mkdir", "touch", "truncate", "tee", "mknod",
            "mkfifo", "chflags", "mv", "ln", "shred"}
DEST_SKIP_FIRST = {"chmod", "chown", "chgrp"}           # first operand: mode/owner
DEST_LAST = {"cp", "install"}
WRITERS = DEST_ALL | DEST_SKIP_FIRST | DEST_LAST | {"dd"}
SHELLS = {"sh", "ksh", "esh", "fesh", "bash", "zsh"}
FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0",
                "-fprintf", "-fls"}
# Reviewed programs of this project that may be executed by path, with the argv
# shape they may take. Anything else run by path is R9.
CICPROBE = ("/mnt/hbuser/cicapps/bin/cicprobe", "/mnt/hbuser/cicapps-stage/bin/cicprobe")
P_MIRROR = "/tmp/p_mirror"                               # shadow: the one fixed command
HUDREAD = "/tmp/hudread"                                 # car/tools/hudread.c: `hudread PID`, reads only
HUDSEND = "/tmp/hudsend"                               # car/tools/hudsend.c: plays drawing scripts on the HUD; needs --allow-write
HUDTEST = "/tmp/hudtest"                               # car/tools/hudtest.c: restart tests; needs --allow-write
_SSH = "/mnt/hbuser/openssh"                             # starting sshd by hand (SSH-HANDOFF.md): these two commands only
SSHD_START = ([_SSH + "/bin/entropy-pool", _SSH + "/entropy-pool-once.bin"], [_SSH + "/sbin/sshd", "-f", _SSH + "/etc/sshd_config"])
APP_SH = "/mnt/hbuser/cicapps/bin/app.sh"
APP_UPLOAD = "/mnt/hbuser/cicapps-stage/apps"           # `cic car install NAME` uploads here
EXPORT_OK = {"LD_LIBRARY_PATH"}
FLASH_RX = re.compile(r"/dev/fs0|fs0p", re.I)
FLASH_TOOL_WORDS = ("flashit", "devf-generic", "mkqnx6fs", "chkfsys", "chkqnx6fs", "flashctl")
FILE_READERS = {"tar", "cat", "ls", "md5", "cksum", "sum", "sha1sum", "sha256sum", "stat", "file",
                "hd", "od", "strings", "cmp", "diff", "wc", "head", "tail"}
RAW_HALT = [(re.compile(r"(?i)" + rx), name) for rx, name in (
    (r"flashit", "flashit"), (r"devf-generic", "devf-generic"),
    (r"mkqnx6fs", "mkqnx6fs"), (r"chkfsys", "chkfsys"), (r"chkqnx6fs", "chkqnx6fs"),
    (r"flashctl", "flashctl"),
    (r"mount\s+-u", "mount -u"), (r"rm\s+-\w*r\w*f\w*\s+/+mnt/|rm\s+-\w*f\w*r\w*\s+/+mnt/", "rm -rf /mnt/"),
    (r"reboot", "reboot"), (r"shutdown", "shutdown"), (r"poweroff", "poweroff"))]


def _word(argv0):
    """(basename, trusted): trusted = a bare name or a file in a system bin dir."""
    b = os.path.basename(argv0).lower()
    if "/" not in argv0:
        return b, True
    d = "/" + os.path.normpath(os.path.dirname(argv0)).lstrip("/")
    return b, d in _SYS_DIRS


def _tar_dests(args, cwd):
    """destinations of a tar invocation; raises ValueError for a mode it does not model"""
    if not args:
        raise ValueError("tar without a mode")
    first = args[0]
    bundle = first.lstrip("-") if not first.startswith("--") else ""
    modes = set(bundle) & set("cxtru") | {m for m in "cxtru" for a in args[1:] if a == "-" + m}
    if len(modes) != 1:
        raise ValueError("tar mode")
    mode = modes.pop()
    fval = None
    if "f" in bundle:                                    # `cf FILE` / `-xf FILE`
        fval = args[1] if len(args) > 1 else None
    for k, a in enumerate(args[1:], 1):
        if a == "-f" and k + 1 < len(args):
            fval = args[k + 1]
    if mode == "t":
        return []
    if mode in "cru":
        return [] if fval in (None, "-") else [fval]
    cdir = None                                          # x: into -C DIR or the cwd
    for k, a in enumerate(args):
        if a == "-C" and k + 1 < len(args):
            cdir = args[k + 1]
    return [cdir or (cwd if cwd else ".")]


def _dests(c, args, red):
    """Every path this simple command writes (unresolved). Raises ValueError for a
    form whose destinations cannot be determined."""
    out = [p for kind, p in red if kind == "write"]
    pos = [a for a in args if not (a.startswith("-") and a != "-")]
    if c in DEST_ALL:
        out += pos
    elif c in DEST_SKIP_FIRST:
        out += pos[1:]
    elif c in DEST_LAST:
        if any(a == "-t" or a.startswith("--target") for a in args):
            raise ValueError("cp -t")
        if len(pos) < 2:
            raise ValueError("%s without a destination" % c)
        out.append(pos[-1])
    elif c == "dd":
        out += [a[3:] for a in args if a.startswith("of=")]
        if any(a == "of" for a in args):
            raise ValueError("dd of")
    elif c == "tar":
        out += _tar_dests(args, None)
    # /dev/null is a sink, not a file: `2>/dev/null` must not count as a write.
    return [d for d in out if d not in ("/dev/null", "/dev/tty")]


def _flash_read_form(c, args, dests):
    """True when every mention of flash on this command is a read (the documented dump forms)."""
    srcs = [a for a in args if a not in dests]
    if any(re.match(r"^/+dev/+fs", d) for d in dests):   # a relative dest is resolved later
        return False
    if c == "cat":
        return True
    if c == "ls":
        return True
    if c == "cp":
        pos = [a for a in srcs if not a.startswith("-")]
        return all(not FLASH_RX.search(a) or a.startswith("/dev/fs0p") for a in pos)
    if c == "dd":
        return all(not FLASH_RX.search(a) or a.startswith(("if=/dev/fs0p", "of=")) for a in args)
    return False


# Gate G1 (CLAUDE.md §1a): suspend/resume the HMI. Only these exact argv tails
# pass R6, and only when the operator passed --gate G1 for this run. Killing
# HmiMain (plain `slay HmiMain`, `kill`, any other option) stays refused.
GATE_G1_ALLOWED = (["-h", "HmiMain"], ["-u", "HmiMain"])


def _gate_allows(gate, c, args):
    return gate == "G1" and c == "slay" and list(args) in [list(x) for x in GATE_G1_ALLOWED]


def _script(argv, allow_write, gate, depth):
    """`ksh -c STR` (checked recursively) or `ksh SCRIPT ...` (only the reviewed scripts)."""
    args = argv[1:]
    joined = " ".join(argv)
    if args[:1] == ["-c"]:
        if len(args) != 2 or depth >= 3:
            return R_PARSE.format(cmd=joined, err="a shell -c it cannot follow")
        ok, why = _guard(args[1], allow_write, gate, depth + 1)
        return None if ok else why
    if not args:
        return R_UNKNOWN.format(cmd=joined, what="an interactive shell")
    if args[0].startswith("-"):
        return R_UNKNOWN.format(cmd=joined, what="shell options " + args[0])
    script = "/" + os.path.normpath(args[0]).lstrip("/") if args[0].startswith("/") else args[0]
    sargs = args[1:]
    if os.path.basename(script) in ("install.sh", "uninstall.sh"):
        if script.startswith("/") and sargs == ["--dry-run"]:
            return None
        return R_INSTALLER.format(cmd=joined)
    if script == APP_SH:
        dry = sargs[-1:] == ["--dry-run"]
        core = sargs[:-1] if dry else sargs
        name_ok = len(core) > 1 and re.fullmatch(r"[a-z0-9_-]{1,15}", core[1])
        if core == ["list"]:
            return None
        if (core[:1] == ["install"] and len(core) == 3 and name_ok and core[2].startswith(APP_UPLOAD + "/")
                and _resolve(core[2], None) == APP_UPLOAD + "/" + core[1]) or \
           (core[:1] == ["uninstall"] and len(core) == 2 and name_ok):
            if not allow_write and not dry:
                return R_READONLY.format(cmd=joined, dest="/mnt/hbuser/cicapps/apps/" + core[1])
            return None
    return R_UNKNOWN.format(cmd=joined, what="the script " + args[0])


def _check(argv, red, allow_write, gate, cwd, depth=0):
    """Return a refusal message for one simple command, or None if it may be sent."""
    joined = " ".join(argv)
    c, trusted = _word(argv[0])
    args = argv[1:]

    # §5 backstop on the raw text: a halt-trigger word anywhere is refused, whatever
    # the parse below thinks of it.
    for rx, name in RAW_HALT:
        if rx.search(joined) or any(rx.search(p) for _, p in red):
            # the one exception: a flash tool's *file* read by a reader (`cic car dump` tars
            # /mnt/EFS_RO/opt/bin/mkqnx6fs). Only for the tool names, only when the command word is a
            # reader that never executes its operands, every hit is inside a path operand, and no
            # redirect names it. The destination checks below still apply.
            if (name in FLASH_TOOL_WORDS and c in FILE_READERS and rx.search(argv[0]) is None
                    and not any(rx.search(p) for _, p in red)
                    and all("/" in a for a in args if rx.search(a))):
                continue
            if name in FLASH_TOOL_WORDS and c in FLASH_TOOLS:
                return R_FLASH_TOOL.format(cmd=joined, tool=c)
            if name.startswith("mount"):
                return R_MOUNT_RO.format(cmd=joined)
            if name in POWER and c in POWER:
                return R_POWER.format(cmd=joined)
            return R_HALT.format(cmd=joined, trigger=name)

    # R1 -- flash tools as the command word (any path).
    if c in FLASH_TOOLS:
        return R_FLASH_TOOL.format(cmd=joined, tool=c)
    # R7 -- power.
    if c in POWER or "shutdown" in c:
        return R_POWER.format(cmd=joined)
    # R2 -- mount: listing only. Any option or operand changes a mount.
    if c in ("mount", "umount"):
        if c == "umount" or args:
            return R_MOUNT_RO.format(cmd=joined)
        return None

    # R6 -- signals.
    if c in KILL_TOOLS:
        if not trusted:
            return R_UNKNOWN.format(cmd=joined, what=argv[0])
        if _gate_allows(gate, c, args):
            print(f"[!] GATE G1: sending {joined!r} (CLAUDE.md §1a). Expect a watchdog "
                  "reset; capture /usr/bin/sloginfo.", file=sys.stderr)
            return None
        hit = [a for a in args if PROC_GUARDED.search(os.path.basename(a))]
        if hit:
            return R_PROC.format(cmd=joined, proc=hit[0])
        targets = [a for a in args if not a.startswith("-")]
        if c == "kill" and targets and all(a.isdigit() for a in targets):
            # The known, accepted gap: a numeric PID cannot be resolved here.
            print("[!] note: numeric PID target -- the guard cannot resolve it. "
                  "Check `/usr/bin/pidin` first; killing CicHighEceUsaRoot reboots "
                  "the car.", file=sys.stderr)
            return None
        return R_HALT.format(cmd=joined, trigger=c)

    # Shells: -c strings are checked as commands, scripts only from the reviewed set.
    if c in SHELLS:
        return _script(argv, allow_write, gate, depth)

    # Programs run by path: only the reviewed ones, in their reviewed shape.
    if not trusted:
        path = "/" + os.path.normpath(argv[0]).lstrip("/") if argv[0].startswith("/") else argv[0]
        if path in CICPROBE and not red:
            return None
        if path == P_MIRROR and re.fullmatch(r"-s \d{1,4} -c 4,2( -t)?", " ".join(args)) and not red:
            return None
        if path == HUDREAD and len(args) == 1 and re.fullmatch(r"[0-9]{1,9}", args[0]) and not red:
            return None
        if allow_write and (argv == SSHD_START[0] and red == [("write", "/tmp/egd.log")] or argv == SSHD_START[1] and not red):
            return None
        if path == HUDTEST and allow_write and not red and re.fullmatch(
                r"(new-exit|new-draw-exit|old-idle|old-draw) 0x[0-9a-f]{4} [0-9]{1,9} [0-9]{1,9}", " ".join(args)):
            return None
        if path == HUDSEND and allow_write and re.fullmatch(r"0x[0-9a-f]{4} [0-9]{1,9} [0-9]{1,9}", " ".join(args)) and not red:
            return None
        if path == APP_SH:
            return _script(["ksh"] + argv, allow_write, gate, depth)
        return R_UNKNOWN.format(cmd=joined, what=argv[0])

    if c not in READ_ONLY and c not in WRITERS:
        return R_UNKNOWN.format(cmd=joined, what=c)
    if c == "env" and args:
        return R_UNKNOWN.format(cmd=joined, what="env as a wrapper")
    if c == "export":
        if not args or not all(_ASSIGN.match(a) and a.split("=")[0] in EXPORT_OK for a in args):
            return R_PARSE.format(cmd=joined, err="only `export LD_LIBRARY_PATH=...` is sent")
    if c == "find" and any(a in FIND_ACTIONS for a in args):
        return R_UNKNOWN.format(cmd=joined, what="find with an action")
    if c in ("date", "hostname") and args:
        return R_UNKNOWN.format(cmd=joined, what=c + " with arguments")

    try:
        raw = _dests(c, args, red)
    except ValueError as e:
        return R_PARSE.format(cmd=joined, err=str(e))

    # §5: /dev/fs0 only in the documented read forms.
    if FLASH_RX.search(joined) or any(FLASH_RX.search(p) for _, p in red):
        if not _flash_read_form(c, args, raw):
            for d in raw:
                if FLASH_RX.search(d):
                    return R_FLASH_DEST.format(cmd=joined, dest=d)
            return R_HALT.format(cmd=joined, trigger="/dev/fs0")
        if c == "dd" and not raw:
            return R_HALT.format(cmd=joined, trigger="dd ")
    elif c == "dd":
        return R_HALT.format(cmd=joined, trigger="dd ")

    # R3/R4/R5/R10 -- classify by resolved destination.
    dests = []
    for d in raw:
        dn = _resolve(d, cwd)
        if dn is None:
            return R_RELATIVE.format(cmd=joined, dest=d)
        low = dn.lower()
        if FLASH_DEV.match(dn):
            return R_FLASH_DEST.format(cmd=joined, dest=d)
        if dn in ("/", "/mnt") or re.match(r"^/(bin|sbin|usr|etc|lib|proc|dev)$", dn) or low.startswith("/proc/"):
            return R_PROTECTED.format(cmd=joined, dest=d)
        if RAW_DEV.match(dn):
            return R_RAW_DEV.format(cmd=joined, dest=d)
        if any(low == p or low.startswith(p + "/") for p in PROTECTED):
            return R_PROTECTED.format(cmd=joined, dest=d)
        dests.append(dn)

    # R8 -- anything else that writes, in default read-only mode. The one
    # exemption is the documented dump direction: a copy whose SOURCE is flash
    # and whose destination is already known-good (R3/R4/R5 all passed above).
    if dests and not allow_write:
        if c in ("cp", "cat", "dd") and FLASH_RX.search(joined):
            print("[*] note: documented dump (flash -> /mnt/hbuser). Read-only on the "
                  "source; verify free space first.", file=sys.stderr)
            return None
        return R_READONLY.format(cmd=joined, dest=raw[0])
    return None


def _guard(cmd, allow_write, gate, depth):
    cmd = cmd.strip()
    if not cmd:
        return False, "REFUSED  [R0 empty] nothing to send."
    cmds, err = _split(cmd)
    if cmds is None:
        return False, redact(R_PARSE.format(cmd=cmd, err=err))
    cwd, cd_to = None, None
    for argv, red, sep in cmds:
        why = _check(argv, red, allow_write, gate, cwd, depth)
        if why:
            return False, redact(why)
        # The working directory is known only after `cd /abs && ...`, for the commands
        # that run only if that cd succeeded (until the next ; & or ||).
        if os.path.basename(argv[0]) == "cd":
            tgt = argv[1] if len(argv) == 2 else None
            cd_to = _resolve(tgt, cwd) if tgt and tgt.startswith("/") else None
            cwd = cd_to if sep == "&&" else None
        elif sep in (";", "&", "||"):
            cwd = None
    return True, ""


def guard(cmd, allow_write=False, gate=None):
    """(allowed, refusal_text). The single choke point every command goes through."""
    return _guard(cmd, allow_write, gate, 0)


# =============================================================================
# Transport: SSH. Primary since 2026-12-16 -- publickey only, no password.
# =============================================================================
class SessionError(Exception):
    pass


def ssh_argv(user, host, port, key, line):
    """The exact argv every SSH invocation uses (probe and commands alike)."""
    return [SSH, "-i", key, *SSH_OPTS, "-p", str(port), f"{user}@{host}", line]


def ssh_key_ready(key):
    """(ok, why) -- exists, and not group/world-readable (ssh refuses those)."""
    if not key:
        return False, "no key path configured"
    if not os.path.isfile(key):
        return False, f"no key at {key}"
    try:
        mode = os.stat(key).st_mode & 0o777
    except OSError as e:
        return False, f"key unreadable ({e})"
    if mode & 0o077:
        return False, ("key is mode %03o; OpenSSH refuses anything but 0600 "
                       "(chmod 600 %s)" % (mode, key))
    return True, ""


def ssh_probe(host, port, user, key, timeout=8.0):
    """One cheap round trip: sshd answers AND accepts the key.

    `echo` is a ksh builtin, so the probe needs no PATH and no binary on the unit
    -- this image has no uname/id/pidof and nothing here may start depending on
    them.
    """
    argv = ssh_argv(user, host, port, key, "echo cic-probe")
    try:
        p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=timeout)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return p.returncode == 0 and b"cic-probe" in (p.stdout or b"")


def select_transport(pref, key, probe=None):
    """-> (name, reason). Fails *soft* to telnet unless --transport ssh is forced.

    probe is a zero-argument callable returning bool; injectable so the decision
    can be tested without a live unit (see car/tools/test_connect_ssh.py).
    """
    if pref == "telnet":
        return "telnet", "forced by --transport telnet"
    ok, why = ssh_key_ready(key)
    if not ok:
        if pref == "ssh":
            raise SystemExit(f"[!] --transport ssh, but {why}\n"
                             f"    set CIC_SSH_KEY in car/tools/cic.env, or drop the flag "
                             f"to use the telnet fallback")
        return "telnet", f"ssh not usable: {why}"
    if probe is None:
        raise ValueError("select_transport() needs a probe callable")
    try:
        ok = bool(probe())
    except Exception as e:                  # a broken probe is a failed probe
        ok, why = False, f"{type(e).__name__}: {e}"
        if pref == "ssh":
            raise SystemExit(f"[!] --transport ssh, but the probe failed ({why})")
        return "telnet", f"ssh probe failed ({why})"
    if ok:
        return "ssh", f"key {key} accepted"
    if pref == "ssh":
        raise SystemExit(f"[!] --transport ssh, but the probe failed ({key}):\n"
                         f"    sshd not running, key not authorised, or port 22 blocked")
    return "telnet", "ssh probe failed (sshd not running, or key not authorised)"


def _plain(text):
    """SSH output (bytes or str) -> clean lines (no echo, no prompt, nothing to strip)."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    t = (text or "").replace("\r", "")
    t = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", t)              # ANSI, if any
    out = [ln.rstrip() for ln in t.split("\n")]
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


class Ssh:
    """One ssh(1) process per command: `ssh ... host '<command line>'`.

    No state to keep, so nothing to wedge: if the unit stops answering, the
    command times out and the next one starts a fresh connection.
    """

    def __init__(self, host, port, user, key):
        self.host, self.port, self.user, self.key = host, port, user, key
        self.dead = False

    def cmd(self, line, timeout=20.0, max_lines=40):
        """Run one guarded command -> (capped output lines, warning string)."""
        try:
            p = subprocess.run(self.argv(line), stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            lines = cap(_plain(getattr(e, "output", b"")), max_lines)
            return lines, (f"ssh did not return within {timeout:g}s -- the command may "
                           f"still be running on the unit (no way to reap it remotely)")
        except OSError as e:
            self.dead = True
            return [], f"could not run {SSH}: {e}"

        lines = cap(_plain(p.stdout.decode("utf-8", "replace")), max_lines)
        warn = ""
        if p.returncode == 255:
            self.dead = True                    # ssh itself failed: not the command
            warn = ("ssh exited 255 (connection or key/auth failure) -- sshd not "
                    "running, key not authorised, or the link dropped")
        elif p.returncode:
            warn = f"remote command exited {p.returncode}"
        miss = re.findall(r"(?:ksh|sh):\s*([^:\s]+):\s*not found", "\n".join(lines))
        if miss:
            hint = "; ".join(f"{m} -> {SUBS.get(m, 'absent from this image')}"
                             for m in dict.fromkeys(miss))
            warn = (warn + " " if warn else "") + hint
        return lines, warn

    def cmd_stream(self, line, timeout=20.0):
        """Same, printed as it arrives. SSH gives us the output in one block."""
        lines, warn = self.cmd(line, timeout, max_lines=1_000_000)
        for ln in lines:
            emit(ln + "\n")
        if warn:
            emit(f"[!] {warn}\n")
        return not self.dead

    def argv(self, line):
        return ssh_argv(self.user, self.host, self.port, self.key, line)

    def alive(self):
        return not self.dead

    def close(self):
        """Nothing to close: each command exits its own ssh process."""


# =============================================================================
# Transport: nc over a pipe (FALLBACK). Manual IAC. (No Python sockets -- see module doc.)
# =============================================================================


def nc_argv(host, port, secs, *flags):
    """nc with a connect timeout.  -G is macOS's; elsewhere -w would also end an idle session, so only a port check (-z) gets it."""
    wait = ["-G", f"{secs:g}"] if MACOS else ["-w", f"{max(1, round(secs))}"] if "-z" in flags else []
    return [NC, *wait, *flags, host, str(port)]


class Telnet:
    def __init__(self, host, port, connect_timeout=6.0):
        self.proc = subprocess.Popen(
            nc_argv(host, port, connect_timeout),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, bufsize=0)
        self.buf = ""
        self._st, self._verb = 0, 0

    # -- raw I/O ------------------------------------------------------------
    def _write(self, b):
        try:
            self.proc.stdin.write(b)
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def send(self, s):
        self._write(s.encode("ascii", "ignore"))

    def _pump(self, timeout):
        """Read one chunk, answer IAC negotiation, append the plain text to buf."""
        r, _, _ = select.select([self.proc.stdout], [], [], timeout)
        if not r:
            return False
        data = os.read(self.proc.stdout.fileno(), 8192)
        if not data:
            raise SessionError("nc closed the connection (unit dropped it or connection "
                               "never came up)")
        out = bytearray()
        for byte in data:
            st = self._st
            if st == 0:
                if byte == IAC:
                    self._st = 1
                else:
                    out.append(byte)
            elif st == 1:                                  # after IAC
                if byte in (DO, DONT, WILL, WONT):
                    self._verb, self._st = byte, 2
                elif byte == SB:
                    self._st = 3
                elif byte == IAC:
                    self._st = 0
                    out.append(IAC)
                else:
                    self._st = 0
            elif st == 2:                                  # option byte
                self._st = 0
                if self._verb == DO:                       # server wants us to:
                    self._write(bytes([IAC, WONT, byte]))  # ...we decline everything
                elif self._verb == WILL:
                    self._write(bytes([IAC, DONT, byte]))
            elif st == 3:                                  # inside SB: skip to IAC SE
                if byte == IAC:
                    self._st = 4
            elif st == 4:
                self._st = 0 if byte == SE else 3
        if out:
            self.buf += out.decode("utf-8", "replace")
        return True

    def expect(self, pattern, timeout=10.0):
        """Wait for regex; -> (text up to and including match, match) or (text, None)."""
        rx = re.compile(pattern)
        end = time.time() + timeout
        while True:
            m = rx.search(self.buf)
            if m:
                text = self.buf[:m.end()]
                self.buf = self.buf[m.end():]
                return text, m
            if time.time() >= end:
                text, self.buf = self.buf, ""
                return text, None
            try:
                self._pump(min(0.5, max(0.05, end - time.time())))
            except SessionError:
                text, self.buf = self.buf, ""
                return text, None

    def drain(self, idle=0.7, hard=4.0):
        end, last = time.time() + hard, time.time()
        while time.time() < end:
            try:
                got = self._pump(0.2)
            except SessionError:
                break
            if got:
                last = time.time()
            elif time.time() - last >= idle:
                break
        text, self.buf = self.buf, ""
        return text

    def alive(self):
        return self.proc.poll() is None

    def close(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    # -- login --------------------------------------------------------------
    def login(self, user, password, timeout=12.0):
        text, m = self.expect(r"login:\s*", timeout)
        if not m:
            if not text:
                raise SessionError(f"no response within {timeout:g}s -- nc could not "
                                   f"connect, or the unit is not answering (ignition off?)")
            raise SessionError("no `login:` prompt (got %r). Wrong port, or the "
                               "service is not a telnetd." % text[-160:])
        self.send(user + "\r")
        _, m = self.expect(r"(?i)password:\s*", timeout)
        if not m:
            raise SessionError("no password prompt (login name rejected?)")
        self.send(password + "\r")
        _, m = self.expect(PROMPT, timeout)
        if not m:
            raise SessionError("no `target:...>` prompt after login -- login failed "
                               "or the unit is wedged")
        self.send(PATH_EXPORT + "\r")        # bare PATH: make the tools reachable
        self.expect(PROMPT, 8.0)

    # -- command execution --------------------------------------------------
    def cmd(self, line, timeout=20.0, max_lines=40):
        """Send one command, return (capped output lines, warning string)."""
        self.send(line + "\r")
        text, m = self.expect(PROMPT, timeout)
        warn = ""
        if not m:
            text += self.drain(idle=0.7, hard=2.0)
            self.send("\r")                            # resync: bare CR
            self.expect(PROMPT, 4.0)
            warn = f"no prompt within {timeout:g}s -- output may be incomplete"
        lines = cap(tidy(text, line), max_lines)
        miss = re.findall(r"(?:ksh|sh):\s*([^:\s]+):\s*not found", "\n".join(lines))
        if miss:
            hint = "; ".join(f"{m} -> {SUBS.get(m, 'absent from this image')}"
                             for m in dict.fromkeys(miss))
            warn = (warn + " " if warn else "") + hint
        return lines, warn

    def cmd_stream(self, line, timeout=20.0):
        """Same, but print chunks as they arrive (interactive shell)."""
        self.send(line + "\r")
        end = time.time() + timeout
        while time.time() < end:
            try:
                self._pump(0.25)
            except SessionError:
                emit("\n[session closed]\n")
                return False
            if self.buf:
                chunk, self.buf = self.buf, ""
                emit(chunk)
                if re.search(PROMPT, chunk):
                    return True
        emit(f"\n[no prompt within {timeout:g}s]\n")
        self.send("\r")
        self.expect(PROMPT, 3.0)
        return False


# ------------------------------------------------------------------- info mode
def nc_probe(host, port, t=2.0):
    """Port check through `nc -z`, not Python sockets (sockets lie on this link)."""
    try:
        p = subprocess.run(nc_argv(host, port, t, "-z"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=t + 3)
        return p.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def do_info(a):
    name = IFACE or link_local_iface()
    print(f"[*] link: interface {name or '(none with a 169.254 address)'}")
    iface = iface_text(name) if name else ""
    for ln in iface.splitlines():
        s = ln.strip()
        if s.startswith(("inet ", "ether ", "status:", "media:", "link/ether")):
            print("    " + s)
    ip = re.search(r"inet (169\.254\.\d+\.\d+)", iface)
    if not iface:
        print(f"[!] no {name or 'link-local interface'} -- ENET cable seated? Set CIC_IFACE to the adapter's name.")
        return 1
    if ("status: active" if MACOS else "LOWER_UP") not in iface:
        print("[!] link is NOT active -- the car's Ethernet comes up only with "
              "ignition/accessories ON.")
    if not ip:
        print(f"[!] no 169.254/16 address on {name}" + ("; the Mac self-assigns one on link up." if MACOS else
              f": sudo ip addr add 169.254.199.2/16 dev {name}"))
    else:
        print(f"[*] our side: {ip.group(1)}")

    print(f"\n[*] ports on {a.host} (nc -z, no payload sent)")
    open_ports = []
    for port, label in PORTS:
        ok = nc_probe(a.host, port)
        open_ports.append(port) if ok else None
        print(f"    {port:5d}  {label:12s} {'OPEN' if ok else '-'}")
    if PORT_TELNET not in open_ports and PORT_SSH not in open_ports:
        print("[!] neither telnet (23) nor ssh (22) is answering -- nothing left to do here.")
    elif PORT_TELNET not in open_ports:
        print("[*] telnet (23) is down; that is fine now -- SSH is the primary transport.")

    key = ssh_key_path(a)
    ok, why = ssh_key_ready(key)
    print("\n[*] transport for `run`/`shell` (--transport auto)")
    if ok and PORT_SSH in open_ports:
        print(f"    auto -> ssh   (key ready: {key}; port 22 open)   "
              f"[the probe still runs at connect time]")
    elif ok:
        print(f"    auto -> telnet (key ready, but port 22 is NOT open -- sshd not running)")
    else:
        print(f"    auto -> telnet ({why})")
    print("    forced: --transport ssh | --transport telnet")

    print("\n[*] ARP table (link-local neighbours)")
    arp = local_output(["arp", "-an"] if MACOS else ["ip", "neigh"])
    rows = [ln for ln in arp.splitlines() if "169.254." in ln or a.host in ln]
    for ln in (rows or ["(none)"]):
        print("    " + ln.strip())

    print("\n[*] next: `run \"/usr/bin/pidin syspage\"` for board/CPU identity;")
    print("    this image has no uname/date/id/find/sed/awk -- filtering runs on the Mac.")
    return 0


# --------------------------------------------------------------- shell / run
def ssh_key_path(a):
    """--ssh-key wins, then car/tools/cic.env, then the repo default."""
    return (getattr(a, "ssh_key", None) or config().get("CIC_SSH_KEY")
            or DEFAULT_SSH_KEY)


def ssh_user():
    """SSH logs in by key; no password is needed, so none is looked up."""
    return config().get("CIC_SSH_USER") or config().get("CIC_USER") or "root"


def transport_preview(a):
    """Offline verdict for --dry-run: what auto would pick, minus the live probe."""
    key = ssh_key_path(a)
    if a.transport == "telnet":
        return "telnet", "forced by --transport telnet"
    ok, why = ssh_key_ready(key)
    if a.transport == "ssh" and not ok:
        raise SystemExit(f"[!] --transport ssh, but {why}")
    if ok:
        return "ssh", f"key {key} is ready; probe not run in --dry-run"
    return "telnet", f"ssh not usable: {why}"


def open_session(a):
    """Choose a transport, log in, return it. Prints which one and why.

    SSH is tried first only when the key is usable and a probe passes; anything
    else falls back to telnet rather than failing the run.
    """
    key = ssh_key_path(a)
    if a.transport == "telnet":
        choice, why = "telnet", "forced by --transport telnet"
    elif a.dry_run:
        # No network on a dry run: report what a real run would do.
        choice, why = transport_preview(a)
    else:
        choice, why = select_transport(
            a.transport, key,
            lambda: ssh_probe(a.host, a.ssh_port, ssh_user(), key))

    if choice == "ssh":
        print(f"[*] transport: ssh  ({why})", file=sys.stderr)
        return Ssh(a.host, a.ssh_port, ssh_user(), key)

    print(f"[*] transport: telnet fallback  ({why})", file=sys.stderr)
    user, pw = credentials()             # telnet only: the password never leaves here
    s = Telnet(a.host, a.port, connect_timeout=6.0)
    try:
        s.login(user, pw)
    except SessionError as e:
        s.close()
        sys.exit(f"[!] login failed over telnet: {e}\n"
                 f"    sshd down? start it, or check the link: `connect.py info`")
    return s


def report(cmd, lines, warn):
    print(f"\n$ {cmd}")
    for ln in lines:
        print("  " + ln)
    if warn:
        print(f"  [!] {warn}")


def dispatch(a, s, cmds, stream=False):
    """THE only path from a command string to a transport.

    Both transports arrive here, so guard() is applied identically: a refused
    command is never handed to a session object, SSH or telnet. Nothing else in
    this module calls .cmd()/.cmd_stream().
    """
    rc = 0
    for c in cmds:
        ok, why = guard(c, a.allow_write, getattr(a, "gate", None))
        if not ok:
            print(f"\n$ {c}", file=sys.stderr)
            print(why, file=sys.stderr)
            rc = 2
            continue
        send, stages, notes = local_stages(c)
        for note in notes:
            print(f"  [*] {note}", file=sys.stderr)
        try:
            if stream:
                if not s.cmd_stream(send, timeout=a.timeout) and not s.alive():
                    rc = rc or 1
                    break
            else:
                # uncapped while filtering, so a count/slice sees every line
                lines, warn = s.cmd(send, timeout=a.timeout,
                                    max_lines=1_000_000 if stages else a.lines)
                for fn in stages:
                    lines = fn(lines)
                if stages:
                    lines = cap(lines, a.lines)
                report(c, lines, warn)
        except KeyboardInterrupt:
            print("\n[interrupted]")
            if hasattr(s, "send"):            # telnet can signal the unit; ssh cannot
                try:
                    s.send("\x03")
                    s.drain(idle=0.4, hard=1.5)
                except Exception:
                    pass
            rc = rc or 130
        if not s.alive():
            print("[!] transport failed -- stopping here", file=sys.stderr)
            rc = rc or 1
            break
    return rc


def run_list(a, cmds):
    """Guard + run each command. Refusals are not sent and set exit code 2."""
    if a.dry_run:
        rc = 0
        try:
            choice, why = transport_preview(a)
            print(f"[dry-run] transport: {choice}  ({why})")
        except SystemExit as e:
            print(e.code, file=sys.stderr)
            rc = 2
        for c in cmds:
            ok, why = guard(c, a.allow_write, getattr(a, "gate", None))
            if ok:
                kind = "write" if a.allow_write else "read-only"
                print(f"[dry-run] ALLOW  ({kind})  {c}")
            else:
                print(f"[dry-run] NEVER SENT -- {c}\n")
                print(why)
                rc = 2
        print(f"\n[dry-run] {'all commands allowed' if rc == 0 else 'refused above; nothing was sent'}")
        return rc
    s = open_session(a)
    try:
        return dispatch(a, s, cmds)
    finally:
        s.close()


def do_shell(a):
    if a.cmds:
        return run_list(a, a.cmds)
    if a.dry_run:
        print("[dry-run] nothing to preview: no commands given")
        return 0
    s = open_session(a)
    ssh = isinstance(s, Ssh)
    print(f"[*] connected over {'ssh' if ssh else 'telnet'} -- QNX ksh on the unit."
          + ("" if ssh else " PATH exported.")
          + " Type `exit` or Ctrl-D to quit.")
    print("    " + TOOLS_HINT)
    print("    every line passes guard(); refusals are never transmitted.\n")
    if ssh:
        print("    note: one ssh process per command -- no shell state carries between\n"
              "          lines (cd/export/vars are lost); use absolute paths.")
    tty = sys.stdin.isatty()
    rc = 0
    try:
        while True:
            try:
                line = input("cic> " if tty else "")
            except EOFError:
                break
            except KeyboardInterrupt:
                print()
                continue
            if not line.strip():
                continue
            if line.strip() in ("exit", "quit", "logout"):
                break
            rc = dispatch(a, s, [line], stream=tty) or rc
            if not s.alive():
                print("[transport failed]")
                break
    finally:
        s.close()
    return rc


# ---------------------------------------------------------------------- ftp
def local_output(argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True).stdout
    except FileNotFoundError:
        return ""


def iface_text(iface):
    return local_output(["ifconfig", iface] if MACOS else ["ip", "addr", "show", "dev", iface])


def link_local_iface():
    """Linux: the interface that has a 169.254 address, or None"""
    m = re.search(r"^\d+:\s+(\S+)\s+inet 169\.254\.", local_output(["ip", "-o", "-4", "addr", "show"]), re.M)
    return m.group(1) if m else None


def iface_ipv4(iface):
    iface = iface or link_local_iface()
    out = iface_text(iface) if iface else ""
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def python_can_reach(host, port, t=3.0):
    """Probe what Python itself can do. On this Mac the interpreter is denied
    local-network access: every LAN connect returns EHOSTUNREACH while
    /usr/bin/nc and /usr/bin/curl reach the unit in the same second."""
    s = socket.socket()
    s.settimeout(t)
    try:
        s.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def curlrc(user, password):
    """0600 config so the login is never on argv (ps) and never in output."""
    d = tempfile.mkdtemp(prefix="cicftp-")
    path = os.path.join(d, "curlrc")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        esc = password.replace("\\", "\\\\").replace('"', '\\"')
        fh.write('user = "%s:%s"\n' % (user, esc))
    return path, d


CURL_RC = {0: "ok", 9: "access denied / CWD failed", 18: "partial transfer",
           28: "timeout", 67: "login denied", 78: "remote file not found"}


def ftp_curl(a, user, password):
    """Same job as ftplib, through a process macOS *does* permit.

    Still ACTIVE mode: --ftp-port forces PORT/EPRT to our address on the cable, which is
    what the unit's ftpd needs (its PASV reply advertises 160.48.x)."""
    src = FTP_ADVERTISE or iface_ipv4(IFACE)
    if not src:
        sys.exit(f"[!] no IPv4 on {IFACE or 'a link-local interface'} -- active-mode FTP needs our address.")
    cfg, tmp = curlrc(user, password)
    try:
        base = [CURL, "-sS", "--max-time", "45", "-K", cfg, "--ftp-port", src]
        if a.action == "ls":
            path = a.args[0] if a.args else "/mnt/hbuser"
            url = f"ftp://{a.host}:{PORT_FTP}/{path}" + ("" if path.endswith("/") else "/")
            r = subprocess.run(base + [url], capture_output=True, text=True)
            names = sorted(n for n in r.stdout.split("\n") if n.strip())
            print(f"$ ftp ls {path}   [{len(names)} entries, active mode]")
            for ln in cap(names, a.lines):
                print("  " + ln)
            if not names:
                print("  (empty)")
            if r.returncode:
                print(f"  [!] curl rc={r.returncode} {CURL_RC.get(r.returncode,'')}: "
                      f"{redact(r.stderr.strip())[:300]}")
                return 1
            return 0
        remote, local = a.args
        url = f"ftp://{a.host}:{PORT_FTP}/{remote}"
        r = subprocess.run(base + ["-o", local, url], capture_output=True, text=True)
        if r.returncode:
            # rc 18 = ftpd announced a SIZE it never sends: the RAM-IFS quirk.
            if r.returncode == 18 or "not a plain file" in r.stderr:
                print(f"[!] FTP GET rc={r.returncode}: the unit claims a size but sends "
                      f"nothing (or refuses the object).\n    That is the known quirk for "
                      f"the read-only RAM IFS (/etc, /bin, /usr) and for block devices.\n"
                      f"    Fix on the telnet side, then FTP the plain copy:\n"
                      f"        cp {remote} /mnt/hbuser/x    then    ftp get /mnt/hbuser/x {local}")
                if not os.path.exists(local) or os.path.getsize(local) == 0:
                    if os.path.exists(local):
                        os.unlink(local)
                    print("    (no file written)")
                return 1
            print(f"[!] FTP GET failed: rc={r.returncode} "
                  f"{CURL_RC.get(r.returncode,'')}\n    {redact(r.stderr.strip())[:300]}")
            return 1
        n = os.path.getsize(local) if os.path.exists(local) else 0
        print(f"$ ftp get {remote} -> {local}: {n} bytes   [active mode]")
        if n == 0:
            print("  [!] 0 bytes. FTP cannot serve the read-only RAM IFS (/etc, /bin, /usr)\n"
                  "      -- known quirk, not an error. On the telnet session do:\n"
                  f"        cp {remote} /mnt/hbuser/x    then    ftp get /mnt/hbuser/x {local}")
        return 0
    finally:
        try:
            os.unlink(cfg)
            os.rmdir(tmp)
        except OSError:
            pass


def _adv_port(f):
    sock = socket.create_server(("", 0), family=f.af, backlog=1)
    f.sendport(FTP_ADVERTISE, sock.getsockname()[1])
    if f.timeout is not None:
        sock.settimeout(f.timeout)
    return sock


def do_ftp(a):
    args = a.args
    if a.action == "ls" and len(args) > 1:
        sys.exit("[!] usage: connect.py ftp ls [path]")
    if a.action == "get" and len(args) != 2:
        sys.exit("[!] usage: connect.py ftp get <remote> <local>")

    if a.dry_run:
        print(f"[dry-run] FTP {a.action} {args} (active mode; read direction only)")
        return 0

    user, pw = credentials()

    # ftplib + set_pasv(False) + TYPE I is the documented recipe; it needs
    # Python to be allowed on the local network, which this interpreter is not.
    if python_can_reach(a.host, PORT_FTP):
        f = ftplib.FTP()
        if FTP_ADVERTISE:       # emulated unit: PORT must name the QEMU host alias, not 127.0.0.1
            f.makeport = lambda: _adv_port(f)
        try:
            f.connect(a.host, PORT_FTP, timeout=15)
            f.login(user, pw)
            f.set_pasv(False)   # ACTIVE: PASV advertises 160.48.x, unroutable from here
            f.voidcmd("TYPE I")
        except (OSError, ftplib.Error) as e:
            print(f"[*] ftplib unavailable ({type(e).__name__}: {e}); "
                  f"using curl (same active mode)", file=sys.stderr)
            return ftp_curl(a, user, pw)
        try:
            if a.action == "ls":
                path = args[0] if args else "/mnt/hbuser"
                lines = []
                try:
                    f.retrlines("LIST " + path, lines.append)
                except ftplib.error_perm as e:
                    sys.exit(f"[!] LIST {path}: {e}")
                print(f"$ ftp ls {path}")
                for ln in cap(lines, a.lines):
                    print("  " + ln)
                if not lines:
                    print("  (empty)")
                return 0
            remote, local = args
            n = [0]
            with open(local, "wb") as fh:
                def sink(b):
                    n[0] += len(b)
                    fh.write(b)
                f.retrbinary("RETR " + remote, sink)
            print(f"$ ftp get {remote} -> {local}: {n[0]} bytes")
            if n[0] == 0:
                print("  [!] 0 bytes. FTP cannot serve the read-only RAM IFS (/etc, /bin,\n"
                      "      /usr) -- known quirk. Telnet `cp` it to /mnt/hbuser first.")
            return 0
        except ftplib.error_perm as e:
            print(f"[!] FTP error: {e}")
            if "not a plain file" in str(e):
                print("    Block devices cannot be RETR'd. `cp /dev/fs0pX /mnt/hbuser/x`\n"
                      "    first, then FTP the plain file (reading flash is allowed).")
            return 1
        finally:
            try:
                f.quit()
            except Exception:
                f.close()

    print("[*] Python has no local-network access here (EHOSTUNREACH on every LAN\n"
          "    host, while nc/curl work) -- using curl for FTP. Still ACTIVE mode.",
          file=sys.stderr)
    return ftp_curl(a, user, pw)


# --------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(
        description="Client + safety guard for the CIC head unit (read-only by default).",
        epilog="Every command passes guard() before it is sent; refusals exit 2.")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--port", type=int, default=PORT_TELNET, help="telnet port (23)")
    ap.add_argument("--ssh-port", type=int, default=PORT_SSH, help="SSH port (22)")
    ap.add_argument("--ssh-key", default=None,
                    help="client key (default: CIC_SSH_KEY from car/tools/cic.env, then "
                         "car/tools/cic_client_ed25519)")
    ap.add_argument("--transport", choices=["auto", "ssh", "telnet"], default="auto",
                    help="auto (default): SSH when the key is usable and the probe "
                         "passes, else telnet")
    ap.add_argument("--dry-run", action="store_true", help="print the guard verdict, send nothing")
    ap.add_argument("--allow-write", action="store_true",
                    help="permit ordinary writes; hard blocks R1-R7 still apply")
    ap.add_argument("--gate", choices=["G1"], default=None,
                    help="G1: also allow exactly `slay -h HmiMain` / `slay -u HmiMain` "
                         "(CLAUDE.md §1a; user present, explicit go-ahead). "
                         "Nothing else is lifted.")
    ap.add_argument("--lines", type=int, default=40, help="output cap per command (40)")
    ap.add_argument("--timeout", type=float, default=20.0, help="per-command timeout (20s)")
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("info", help="link state, port check, ARP -- then exit")
    sh = sub.add_parser("shell", help="interactive/pipe shell (or a `-- cmd...` list)")
    sh.add_argument("cmds", nargs="*")
    rn = sub.add_parser("run", help="run each command, bounded output, exit")
    rn.add_argument("cmds", nargs="+")
    ft = sub.add_parser("ftp", help="active-mode FTP: ls / get")
    ft.add_argument("action", choices=["ls", "get"])
    ft.add_argument("args", nargs="*")
    a = ap.parse_args()
    print(cictarget.describe(), file=sys.stderr)
    if a.gate:
        print(f"[!] gate {a.gate} is ON for this run: `slay -h HmiMain` and "
              "`slay -u HmiMain` will be sent. All other refusals still apply.",
              file=sys.stderr)

    if a.mode == "info":
        return do_info(a)
    if a.mode == "run":
        return run_list(a, a.cmds)
    if a.mode == "shell":
        return do_shell(a)
    if a.mode == "ftp":
        return do_ftp(a)
    ap.error("unknown mode")


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except KeyboardInterrupt:
        sys.exit(130)
