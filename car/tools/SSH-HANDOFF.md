# SSH on the CIC — verified install runbook

`cic car ssh` does sections 2 to 5 (2026-12-22; untested on a car). It leaves out `sshd -t`, which the guard does not send: sshd checks its configuration
itself when it starts.

**Status: VERIFIED end-to-end on the car on 2026-12-16** — sshd deployed, started, and
logged in from the Mac over publickey. This supersedes the earlier draft; several of
its steps were wrong (see the corrections box). **For:** an assistant on the Mac with
working link-local access to the unit (active-mode FTP + telnet both reachable).

---

## Corrections from the earlier draft (read first)

| earlier draft said | reality on this unit |
|---|---|
| "ftpd **cannot** create directories; upload flat only" | **FTP `MKD` works.** Build the whole dir tree over FTP, and `STOR` files straight into their final paths. No flat-staging needed. |
| `mkdir -p $DST/sbin …` (on the unit) | **`mkdir -p` fails** — it walks up to `/mnt` and returns `Function not implemented`. Use plain `mkdir` of one level at a time (parent must already exist), or just use FTP `MKD`. |
| chmod via telnet `/mnt/EFS_RO/opt/bin/chmod …` | Telnet is laggy/unreliable for this; **FTP `SITE CHMOD <mode> <path>` works cleanly** and is the preferred way to set every mode. |
| (no privsep dir step) | **A privsep chroot dir `…/openssh/empty` is REQUIRED** (sshd checks it at startup: must exist, root-owned, mode 755, not group/world-writable). The MANIFEST documents it; the draft omitted it. |
| `entropy-pool-once.bin` left at upload mode | MANIFEST wants it **600**; set it. |
| `cd /mnt/hbuser/openssh` then relative `./sbin/sshd` | Works only if `cd` is its own statement. **Never `cd X && cmd &`** — the `&` backgrounds the whole thing so the `cd` happens in a subshell and the interactive cwd never moves → `./sbin/sshd: not found`. **Use absolute paths for the start.** |
| `pidof sshd` to confirm | **`pidof` is not on this unit.** Confirm with `netstat -an \| grep '\.22 '` (expect a `LISTEN` on `169.254.199.99.22`), and ultimately by logging in from the Mac. |
| predicted failure: `/etc/group` missing → privsep group-99 drop fails | **Did NOT occur on this unit** — sshd started and authed fine with no rebuild. Keep it as a contingency (§6), not an expected step. |
| "telnet path wedged during this session" | Real: telnet wedges under **heavy/repeated** use (unclean disconnects leak login slots). **Minimize telnet** — do all file work over FTP, use telnet only to start sshd. A reboot clears a wedged telnet; the deploy survives it. |

---

## 0. Facts you need

| item | value |
|---|---|
| Unit address | `169.254.199.99` (link-local; the Mac's `en8` self-assigns `169.254.x` with ignition ON) |
| Access | telnet:23 + ftp:21. **FTP must be active-mode** (`set_pasv(False)`) — PASV advertises an unroutable `160.48.x`. |
| Credentials | `root` / password in **`car/tools/cic.env`** (`CIC_USER`, `CIC_PASS`). Parse the file in Python, not shell — the password contains `)` and breaks `source`. Never print it. |
| Shell | `ksh`, **PATH effectively empty** → use absolute paths on the unit (`/bin/cat`, `/usr/bin/netstat`, `/mnt/EFS_RO/opt/bin/{chmod,grep,head,id}`, `/mnt/EFS_RO/bin/sleep`). `uname`/`id`/`pidof` are not present. |
| Write areas | `/mnt/hbuser` (HDD, **PERSISTENT**, survives reboot — this is where sshd lives), `/tmp` (RAM, EPHEMERAL). Both are allowed per `CLAUDE.md`. |
| No hash tool on unit | verify uploads by **size** (FTP `LIST`) or read-back, not `md5`/`sha256`. Note: `LIST` here has **no group column**, so the size is field index **3**, not 4. |
| Binding rule | **No boot persistence.** sshd is started manually, dies on `kill`, nothing is wired into boot. (See `CLAUDE.md` H6 — boot hooks are the one irreversible-risk class.) |

Local build artifacts (from the opencode build; this is scratch — rebuild from `package/ssh` per the MANIFEST if it's gone):

```
BUNDLE = /private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work/bundle
KEY    = /private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work/client/cic_client_ed25519
```

`BUNDLE` holds 9 deploy files + MANIFEST.txt (4,262,468 B). Final on-unit layout:
`BUNDLE/<rel>` → `/mnt/hbuser/openssh/<rel>`.

---

## 1. Pre-flight — verify the binaries locally (the `t_hello` lesson)

Before uploading, confirm each executable is a real **SH-4 (EM_SH) dynamic** ELF with
**both `PT_INTERP` and `PT_DYNAMIC` program headers** and `NEEDED: libsocket.so.2,
libc.so.2` (both exist on the unit). A binary with the `.interp`/`.dynamic` *sections*
but missing those *program headers* loads as static and dies with SIGILL — that's the
bug that killed the earlier `t_hello` probe. All four here passed:

```
sbin/sshd, libexec/sshd-session, libexec/sshd-auth, bin/entropy-pool
  → EM_SH, 32-bit LE, PT_INTERP=/usr/lib/ldqnx.so.2, PT_DYNAMIC present,
    NEEDED = libsocket.so.2, libc.so.2   (openssl/zlib are statically linked)
```

---

## 2. Deploy — all over FTP (active mode, creds parsed from `car/tools/cic.env`)

One Python script does the whole file side: make the tree, `STOR` each file straight
into place, `SITE CHMOD` the modes. No telnet, no `/mnt/hbuser/tmp` staging.

```python
import ftplib, os, time
env = {}
for line in open("car/tools/cic.env"):
    line = line.strip()
    if line and not line.startswith("#") and "=" in line:
        k, v = line.split("=", 1); env[k.strip()] = v.strip().strip('"').strip("'")

HOST = "169.254.199.99"
BUNDLE = "/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work/bundle"
D = "/mnt/hbuser/openssh"

def connect(att=6):
    for _ in range(att):
        try:
            f = ftplib.FTP(); f.connect(HOST, 21, timeout=20)
            f.login(env["CIC_USER"], env["CIC_PASS"]); f.set_pasv(False)   # ACTIVE
            return f
        except Exception:
            time.sleep(4)
    raise SystemExit("no ftp")

f = connect(); f.voidcmd("TYPE I")

# 2a. directory tree (MKD works; ignore 'exists' errors)
for d in [D, D+"/sbin", D+"/libexec", D+"/bin", D+"/etc", D+"/empty"]:
    try: f.mkd(d)
    except ftplib.error_perm as e:
        if "exist" not in str(e).lower(): raise

# 2b. place every file at its final path
place = {
    "sbin/sshd": "sbin/sshd",
    "libexec/sshd-session": "libexec/sshd-session",
    "libexec/sshd-auth": "libexec/sshd-auth",
    "bin/entropy-pool": "bin/entropy-pool",
    "etc/sshd_config": "etc/sshd_config",
    "etc/authorized_keys": "etc/authorized_keys",
    "etc/ssh_host_ed25519_key": "etc/ssh_host_ed25519_key",
    "etc/ssh_host_ed25519_key.pub": "etc/ssh_host_ed25519_key.pub",
    "entropy-pool-once.bin": "entropy-pool-once.bin",
}
for src, dst in place.items():
    with open(os.path.join(BUNDLE, src), "rb") as fh:
        f.storbinary("STOR %s/%s" % (D, dst), fh)

# 2c. modes (SITE CHMOD — the reliable way; FTP STOR sets none)
def chmod(mode, path): f.sendcmd("SITE CHMOD %d %s" % (mode, path))
for p in ("sbin/sshd", "libexec/sshd-session", "libexec/sshd-auth", "bin/entropy-pool"):
    chmod(755, D+"/"+p)
chmod(755, D+"/empty")                              # privsep chroot dir
for p in ("etc/ssh_host_ed25519_key", "etc/authorized_keys", "entropy-pool-once.bin"):
    chmod(600, D+"/"+p)
f.quit()
```

---

## 3. Verify the deploy over FTP (sizes + modes)

`LIST` each dir; confirm the four binaries are `-rwxr-xr-x` at their exact sizes, the
keys + entropy file are `-rw-------`, `sshd_config` present, and `empty` is
`drwxr-xr-x` owned by `0`. Expected sizes: `sshd 853248`, `sshd-session 1189124`,
`sshd-auth 1160700`, `entropy-pool 7632`, `entropy-pool-once.bin 1048576`,
`sshd_config 769`, `authorized_keys 103`, `ssh_host_ed25519_key 411`.

Check the config too — it must have `ListenAddress 169.254.199.99`, be publickey-only,
and have **no `UsePAM`** (this build is `--without-pam`; that line fails `sshd -t`).

---

## 4. Start — telnet, absolute paths, one clean session

Telnet only here. Log in (raw socket, answer IAC `DO/WILL` with `WONT/DONT`, read to
the `target:/home/root>` prompt). Then, **using absolute paths** (never `cd && … &`):

```sh
# entropy FIRST — the unit has no /dev/random; entropy-pool serves an EGD socket.
# It must be its own backgrounded command (the cd-subshell trap bites otherwise).
/mnt/hbuser/openssh/bin/entropy-pool /mnt/hbuser/openssh/entropy-pool-once.bin > /tmp/egd.log 2>&1 &
# (wait ~2s)
/bin/cat /tmp/egd.log            # expect: EGD ready at 127.0.0.1:708; 1048576 one-use bytes

# config test GATE — must print TESTRC=0, else STOP and diagnose (do not start)
/mnt/hbuser/openssh/sbin/sshd -f /mnt/hbuser/openssh/etc/sshd_config -t 2>&1; echo TESTRC=$?

# start the listener
/mnt/hbuser/openssh/sbin/sshd -f /mnt/hbuser/openssh/etc/sshd_config 2>&1; echo STARTRC=$?
# (wait ~2s)
/usr/bin/netstat -an 2>/dev/null | /mnt/EFS_RO/opt/bin/grep '\.22 '
#   expect: tcp  0  0  169.254.199.99.22  *.*  LISTEN
```

Telnet readback lags a line behind on this unit — read until the socket is **idle for
~3 s** rather than matching the prompt (the prompt from the previous command arrives
before the current command's output). Don't frame output with a literal sentinel; it
echoes back inside your own command line.

---

## 5. Test from the Mac

```sh
key=/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work/client/cic_client_ed25519
chmod 600 "$key"
ssh -i "$key" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
    -o PreferredAuthentications=publickey -o BatchMode=yes -o ConnectTimeout=12 \
    root@169.254.199.99 '/bin/echo SSH_OK'
```

Success = `SSH_OK` and exit 0 (seen on 2026-12-16). `uname`/`id` will say "not found" —
empty PATH, not an SSH fault; use absolute paths for real commands.

---

## 6. Failure modes

| symptom | cause | fix |
|---|---|---|
| `ksh: …/sshd: not found` but file is 755 and exists | wrong **cwd** (the `cd && … &` subshell trap), or a `NEEDED` lib the loader can't find | use **absolute paths**; confirm `libsocket.so.2`/`libc.so.2` resolve (a sibling like `entropy-pool` running proves the fs + loader are fine) |
| `mkdir: /mnt: Function not implemented` | `mkdir -p` walks to `/mnt` | create one level at a time, or use FTP `MKD` |
| modes didn't stick after telnet chmod | telnet lag | use FTP `SITE CHMOD` |
| `sshd -t` prints `Bad configuration option` | a keyword this build lacks (e.g. `UsePAM`) | remove that line |
| at connect: `setgroups` / `setresgid 99` / `egid incorrect` | `/etc/group` missing → `nobody` privsep drop can't resolve group 99 (**did not happen on this unit**, keep as contingency) | rebuild `--with-privsep-user=root`, re-`STOR` `sshd` only |
| `Bind to port 22 … in use` | sshd already running | `netstat -an`; or test with `-p 2222` |
| telnet accepts TCP but no login prompt | telnetd wedged from heavy/unclean use | stop hammering it; it self-recovers, or reboot (deploy survives) |

---

## 7. Rollback

sshd has no `kill`-by-name tool on the unit, so kill by port/pid from a shell, or just
reboot — **nothing is on flash, in `/etc`, or in any boot hook, so a reboot is a full
rollback** and the deployed files under `/mnt/hbuser/openssh` remain for next time.

```sh
# from a telnet/ssh shell, if you can enumerate the pid (e.g. via /usr/bin/netstat -p or ps):
# kill <sshd pid>; kill the entropy-pool pid
# otherwise: reboot (user-initiated) clears all running state.
```

Confirm afterward that telnet:23 and ftp:21 still answer from the Mac.

---

## 8. Gate

Do not treat SSH as the working transport until §5 succeeds. Once it does, SSH replaces
telnet for all further work (telnet stays only as the fallback to restart sshd after a
reboot). **Boot-persistence is out of scope here by rule** — if it's ever wanted, it is
a separate, fail-safe design (sentinel-gated, FTP-disableable, non-blocking) decided
with the user present, per `CLAUDE.md` H6.
