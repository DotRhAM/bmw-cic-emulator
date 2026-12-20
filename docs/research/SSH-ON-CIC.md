# SSH on the CIC — can we run `sshd` from the AA port instead of telnet?

**Date:** 2026-12-16   **Status:** reference (assessment; no build run, no unit contact)
**Scope:** in — whether `third_party/qnx632-openssh` builds against `third_party/downloads/qnx632-sdk`, what ships, how entropy and config work on our unit, the risk list and rollback. Out — actually building or installing anything, boot persistence (forbidden), and the Wi-Fi/`en5` path the port's author used.

**TL;DR**
- **Yes, and the SDK is sufficient** — but not on this Mac: the SDK's compilers are 32-bit **Linux** ELF, so the build must run in the existing `bmw-cic-sh4-sdk:qnx632` i386 container. Our SDK tree is the output of the same `extract_qnx632.py` on the same verified JAR, so the build should reproduce their binaries bit-for-bit; that is checkable before upload (`cksum`).
- **Minimum payload ≈ 3.06 MiB, 4 files**: `sshd`, `libexec/sshd-session`, `libexec/sshd-auth`, `bin/entropy-pool`. `ssh-keygen` and `sftp-server` are **not** needed (`internal-sftp`; keys generated on the Mac).
- **Entropy is solvable without `/dev/random`**: `entropy-pool <file> [port]` serves EGD command 2 on `127.0.0.1:708` from a finite Linux-generated pool that it **deletes on start**. It must be running *before* `sshd`. The jitterentropy build is optional for a first session.
- **One real config trap:** this build is `--without-pam`, so `UsePAM no` is an **unknown keyword** and makes `sshd -t` fail. Omit it. (Their shipped example already omits it — the AA `sshd_config` is not the PAM one.)
- Everything is RAM or `hbuser`-only and clearable by one `kill` + reboot; **no failure mode here requires a reflash.**

**Read this if** you are about to run SSH on the unit, or you are deciding between telnet and SSH for the next car session.  **Skip it if** you only need the existing telnet/FTP recipe — that is `CIC-CONNECT-RUNBOOK.md`.

---

## 1. Verdict

Worth doing. The payload is hardware-proven on an *identical* OS/CPU (`HN+R_US_AU_K0942_3`, QNX 6.3.2, HB_SH7785/SHLE, `libc.so.2` not `.so.3`) and is under 3.1 MiB. The build is expected to be deterministic against the same SDK, so we can refuse to deploy anything whose `cksum` differs from their proven table (§3.3). The installation we can do under the binding rules — **manual, per session, no boot hook** — is exactly the "temporary RAM session" their `docs/build.md` §"Repeat the temporary RAM session" describes, with one substitution: our writable storage is `/mnt/hbuser`, not their `/fs/tmpfs` + `/mnt/persistence`.

The cost is real but bounded: one build (~5–10 min in the container), one 3 MiB FTP upload, one `sshd -t`, one listener. If it fails, telnet still works and a reboot clears everything.

## 2. What we actually hold

| Fact | Label | Source |
|---|---|---|
| `third_party/qnx632-openssh` is a QNX 6.3.2/SHLE port of OpenSSH 10.6p1, built and run on one MMI unit since 2026-10-18 | PROVEN-STATIC | `third_party/qnx632-openssh/README.md` §Status |
| Its `work/dist/openssh-10.6p1-qnx632-shle.tar.gz` is **absent** — it must be built | PROVEN-STATIC | `ls third_party/qnx632-openssh/work` → no such directory |
| Their source media is `6.3.2-linux-200709062316.iso`, JAR SHA-256 `9b0de184…45c3efa0` | PROVEN-STATIC | `docs/build.md` §Reproduce the build |
| Our `third_party/downloads/6.3.2-linux-200709062316.iso` is that same 554,074,112 B image and our `third_party/downloads/qnx632-sdk` was produced from it **with this same script** | PROVEN-STATIC | `FINDINGS.md` line 38–39; `ls -la third_party/downloads/` |
| The JAR itself is **not** on disk — only the ISO. Re-extraction would need the JAR pulled out of the ISO first | PROVEN-STATIC | `ls third_party/downloads/` → `.iso`, `qnx632-sdk` |
| Binaries link only `libc.so.2` / `libsocket.so.2`; `--without-openssl`, Ed25519/Curve25519/ChaCha20 only — **no RSA/ECDSA/AES** | PROVEN-STATIC | `docs/build.md` §Package |
| A working cross-build harness for our SDK already exists and has run on this Mac | PROVEN-HW (local) | `out/build.sh`, `out/Dockerfile`, `out/elfcheck.txt` (2026-12-15); image `bmw-cic-sh4-sdk:qnx632` is present, Docker 29.5.3 up |

## 3. Can it build against our SDK?

### 3.1 What `build.sh` expects

| Expectation | `build.sh` line | Ours | Verdict |
|---|---|---|---|
| `QNX_SDK_ROOT/host/linux/x86` + `/target/qnx6` | 8–9 | present | ✅ |
| `$QNX_HOST/usr/bin/sh-unknown-nto-qnx6.3.0-{gcc,ar,ranlib,strip}` | 12–15 | present (symlinks → `ntomulti-*`) | ✅ **iff `setup-sdk.sh` ran** (it rewrites 11 absolute symlinks that point back at the Mac, and bridges `$QNX_HOST/{bin,lib/gcc-lib}` for the driver's `-B` probes) |
| `COMPILER_PATH=$QNX_HOST/usr/$TARGET/bin` | 16 | present (`ar as ld nm …`) | ✅ |
| `-ml -m4` (little-endian SH4) | 12 | `target/qnx6/shle/lib` is the shle sysroot | ✅ |
| `sysroot libc.so.2`, `libsocket.so.2`, `crt1.o`, `libgcc.a` | implicit | all present | ✅ |
| Headers `shadow.h`, `unix.h` (patches 2 and 3) | `patches/qnx632.patch` | present in `target/qnx6/usr/include` | ✅ |
| `pty.h` / `poll.h` | – | **absent** | not needed: `openpty` comes from `unix.h` (that is what patch 3 is for); OpenSSH provides its own `poll.h` fallback |
| Host tools `make`, `patch`, `python3`, `tar`, `sha256sum`, `install` | 38–90 | the container has `file` only | ⚠️ **trivial**: `apt-get install make patch python3` |
| `python3 tarfile.extractall(filter="data")` | 25–35 | Debian bullseye ships Python 3.9; `filter=` needs ≥3.11 | ⚠️ **trivial**: extract the tarball on the Mac instead — `build.sh` skips extraction when `work/work/openssh-10.6p1` already exists |
| `--build=x86_64-pc-linux-gnu` inside an i386 container | 45 | cosmetic only (cross mode is decided by `--host`) | ⚠️ cosmetic; `i686-pc-linux-gnu` is the truthful value |
| `configure` runs a host C compiler for its own tests? | – | cross-compiling is detected from `--host` ≠ `--build`; no host compiler needed | ✅ |
| `sha256sum` (GNU coreutils) | 90 | present in the base image | ✅ |

**Net: no missing header, library or ABI.** Every mismatch is a path or a missing host package. `docs/build.md` records that the QNX 6.5 toolchain is *not* a substitute (`libc.so.3`); we do not have that problem — our SDK is 6.3.2 from the same media.

### 3.2 Where the build must run

PROVEN-HW (local): the SDK's `sh-unknown-nto-qnx6.3.0-gcc` is a 32-bit Linux ELF and this Mac returns `exec format error` for it (`host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-gcc -v`). So on this machine:

- the **only** supported host is the existing i386 container (`out/Dockerfile`, image `bmw-cic-sh4-sdk:qnx632`, `--platform linux/386`), plus `make patch python3`;
- `third_party/downloads/qnx632-sdk` stays mounted **read-only at `/sdk`**; `setup-sdk.sh` stages it to `/opt/QNXsdk` inside the throwaway container (that is the `--prefix` the gcc driver was built with);
- we do **not** need `third_party/downloads/…iso` or a re-extraction.

### 3.3 The gate that makes this low-risk

Their seven binaries have recorded POSIX `cksum` **and byte counts** (`README.md`). If our build prints the same pairs for the four we ship, our binaries are byte-identical to the ones already proven on hardware:

```sh
cd third_party/qnx632-openssh/work/package/ssh
cksum sbin/sshd libexec/sshd-session libexec/sshd-auth bin/entropy-pool
# expect 3110266375 853096 / 4088295058 1188932 / 883102595 1160500 / 206563639 7632
```

Then, still offline, check every dynamic import resolves against **the unit's own** libraries (we hold them):

```sh
python3 third_party/qnx632-openssh/verify_elf.py \
  --library private/dumps/live-ftp-20261215/proc/boot/libc.so.2 \
  --library private/dumps/lib-20261215/lib/libsocket.so.2 \
  --output /tmp/elf-ssh.json \
  work/package/ssh/sbin/sshd work/package/ssh/libexec/sshd-session \
  work/package/ssh/libexec/sshd-auth work/package/ssh/bin/entropy-pool
```

`private/dumps/lib-20261215/lib_listing.txt` shows `lib/libc.so.2` is a symlink to `/proc/boot/libc.so.2`; the file we hold is the real one. (`docs/build.md` §Reproduce note the captured IFS libc has no section headers — `verify_elf.py` reads dynamic tables and handles that.) **No unit contact is needed to reach "safe to upload".**

## 4. What ships

Sizes are from `README.md`'s table (POSIX `cksum` prints the byte count as its second field — PROVEN-STATIC).

| Path in package | Bytes | Ships? | Why |
|---|---:|---|---|
| `sbin/sshd` | 853,096 | **yes** | the listener/monitor |
| `libexec/sshd-session` | 1,188,932 | **yes** | OpenSSH 10.x splits the session binary; `sshd` re-execs it |
| `libexec/sshd-auth` | 1,160,500 | **yes** | ditto, authentication phase |
| `bin/entropy-pool` | 7,632 | **yes** | EGD on 127.0.0.1:708 |
| `libexec/sftp-server` | 136,132 | no | `Subsystem sftp internal-sftp` — the session binary is the SFTP server |
| `bin/ssh-keygen` | 786,072 | no | generate both keys on the Mac; avoids a second entropy consumer |
| `bin/hello-shle` | ~16 KiB | optional | first-exec smoke test of the toolchain, run it before `sshd` |
| `entropy-pool-once.bin` | 1,048,576 | **yes** | the pool; deleted by the helper at startup |
| `etc/sshd_config`, host key, `authorized_keys`, `empty/` | < 3 KiB | **yes** | §6 |

**Minimum set: 3,210,160 B = 3.06 MiB** of binaries — the same "four required binaries" total that `docs/build.md` §Permanent-install assessment computes (3,210,160 checks out exactly).

- **No binary is setuid.** All run as root because we start them as root: `sshd` must authenticate and `setuid()` to the session user (port 2222 itself is unprivileged), and `entropy-pool` binds 708, which is privileged.
- **No specific user is required *for the files*.** `sshd` does require an unprivileged account for privilege separation — that is the one open design decision, §7.
- Load-time: `libc.so.2`/`libsocket.so.2` come from the boot `LD_LIBRARY_PATH` (`/proc/boot:/lib:/lib/dll:/usr/lib:…`, `FINDINGS.md` line 224). We will export it explicitly anyway (§8).

## 5. Entropy

**PROVEN-STATIC** (`docs/build.md` §Entropy, `docs/randomness.md`): the unit has no `/dev/random` and no `/dev/urandom`; the build is configured `--with-prngd-port=708`, so `sshd` and `ssh-keygen` request EGD **command 2** on `127.0.0.1:708`, and a failed request falls back to `/dev/urandom`, which does not exist here. Their cold-boot log shows both failures in the same breath — `Couldn't connect to PRNGD port 708: Connection refused` and `Couldn't open /dev/urandom` — after which `sshd` did not serve.

Two suppliers exist. For a manual first session, take the simple one:

| | `bin/entropy-pool <file> [port]` | `jitter-egd [port]` |
|---|---|---|
| Size | 7,632 B, built by `build.sh` | 35,856 B, needs `build-jitter.sh` + a pinned jitterentropy clone |
| Runtime need | one 1 MiB pool file, root, port 708 | root, `mlockall()` success, one CPU, ~12–25 s init, priority 1 |
| State | finite, **never repeats**, wipes consumed bytes, `unlink()`s the input at start (`src/entropy-pool.c` line 122), erases the rest on exit | fresh output per request, no seed |
| Use it when | a single attended session (us) | unattended/repeated starts (them) |

- **Yes, it must run before `sshd`** — and before `ssh-keygen`, which is one reason to skip on-unit keygen.
- The pool **must never be reused** across helper instances (`docs/build.md`: "No pool may be reused after a prior service instance has started"). Regenerate on the Mac per session; delete the local copy after a verified transfer, as they did.
- Our unit satisfies everything the helper needs: root shell, `127.0.0.1` (netstat shows `lo0` up, `127.0.0.1:4004` listening), privileged ports usable because we are root, `/dev/shmem` for the pid file (`docs/persistent.md` §Installed layout — QNX `/dev/shmem` takes files, not directories).
- **UNKNOWN**: whether `sshd` connects to 708 lazily per request (fine) or once at startup (must be up first). Their boot order — entropy first, then a readiness wait — is the safe assumption.

## 6. Config and keys — no writes to the read-only IFS

### 6.1 Root cause of "you must give `sshd` a home", and why we skip it

`AuthorizedKeysFile` is checked by `StrictModes`' `safe_path()`, which walks **every** ancestor directory and rejects any that is group/other-writable. On our unit:

- `/mnt` is `drwxrwxr-x` (0775) and `/mnt/hbuser` is likewise 0775 (PROVEN-STATIC: `private/dumps/CICDUMP-20261215-1321/info/mnt.txt`), so **an absolute key path fails StrictModes**;
- their `session-setup.sh` fixed that by also rewriting **root's home** to the payload directory in the passwd overlay (line 52), because the walk stops at the user's home.

Rewriting root's home is a global change that also moves the FTP landing directory — our fallback transport. So we set `StrictModes no` instead. The residual risk is "a local non-root user appends a key to root's file"; this unit has no such user (passwd: `root, bin, daemon, mail, news, uucp, nobody, files`). **INFERRED, untested on our unit**; flipping back to their home-rewrite is one line if we ever want StrictModes.

### 6.2 Minimal working `sshd_config`

```sshconfig
Port 2222
AddressFamily inet
ListenAddress 169.254.199.99
HostKey /mnt/hbuser/openssh/etc/ssh_host_ed25519_key
PidFile /dev/shmem/mmi-sshd.pid
AuthorizedKeysFile /mnt/hbuser/openssh/etc/authorized_keys
AllowUsers root
PermitRootLogin prohibit-password
PubkeyAuthentication yes
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
StrictModes no
UseDNS no
DisableForwarding yes
X11Forwarding no
PermitTunnel no
LoginGraceTime 30
Subsystem sftp internal-sftp
LogLevel VERBOSE
```

Deliberate choices, each checkable:

| Setting | Why | Label |
|---|---|---|
| `UsePAM no` **omitted** | `build.sh` runs `--without-pam`; OpenSSH only compiles the `usepam` keyword when `USE_PAM` is defined, so including it turns `sshd -t` into "Bad configuration option" | PROVEN-STATIC (build flags) |
| `ListenAddress 169.254.199.99` | `en0`'s zeroconf alias, the only address the OBD→ENET cable reaches. Binds nothing on `en1` (160.48.x) or `en6` (MOST pseudo-NIC) | PROVEN-HW (`FINDINGS.md` line 154, `info/ifconfig.txt`) |
| `Port 2222` | 22 is unused on the unit (`info/netstat.txt`: 21, 23, 851, 1000, 2011, 4004, 5001, 6801, 7331, 9402, 10200) — 2222 is also the port their example uses, so the same client idiom works | PROVEN-STATIC |
| `PermitRootLogin prohibit-password` | root session is what we want; password auth stays off | PROVEN-STATIC (their example) |
| `PidFile /dev/shmem/…` | RAM, writable, and the only handle rollback needs | PROVEN-STATIC (`--with-pid-dir=/dev/shmem`) |
| `DisableForwarding yes`, `no X11`, `no tunnel` | no forwarding surface on a diagnostic link; they also disable it | PROVEN-STATIC |
| `Subsystem sftp internal-sftp` | removes `sftp-server` from the payload | PROVEN-STATIC |
| `AddressFamily inet` | the unit has no IPv6 stack configured | INFERRED |

Do **not** add `UsePrivilegeSeparation` — removed in OpenSSH 7.5+.

### 6.3 Keys: generate on the Mac, not on the unit

```sh
ssh-keygen -t ed25519 -N '' -C cic-host-2026-12-16 -f /tmp/cic_host_ed25519
ssh-keygen -t ed25519 -N '' -C cic-client-2026-12-16 -f /tmp/cic_client_ed25519
```

Upload `/tmp/cic_host_ed25519` → `etc/ssh_host_ed25519_key` (mode 600), `/tmp/cic_client_ed25519.pub` → `etc/authorized_keys` (600). Pin the host key on the Mac with the generated `.pub`; connect with `-i /tmp/cic_client_ed25519`.

- Key format is `openssh-key-v1`, read by any OpenSSH ≥ 6.5 — **PROVEN-STATIC** for the format, **INFERRED** for 10.6p1 specifically (it is their own supported format).
- `ssh-keygen` is not needed on the unit at all. If we ever do want on-unit generation, `entropy-pool` must be up first (§5), or it fails on `/dev/urandom`.

## 7. The privilege-separation account — the one real design decision

`sshd` needs an unprivileged account for its children. Our `/etc/passwd` (PROVEN-STATIC, `info/passwd.txt`) has **no `sshd` user**, and we do **not** hold `/etc/group` at all (`info/group.txt` does not exist — a gap to note for any overlay plan).

| | **A — reproduce their overlay** | **B — rebuild with an existing account** |
|---|---|---|
| Mechanism | RAM copy of `/etc/passwd` (+`/etc/group`) with `sshd:*:15:15:…` appended; globally remapped with `/mnt/EFS_RO/bin/ln -sfP … /etc/passwd` | `--with-privsep-user=nobody --with-privsep-path=…` ; `nobody:x:99:99` already exists |
| Global changes | **`/etc/passwd` and `/etc/group` are remapped for every process on the unit** | none — no overlay, no `/mnt/ssh` link |
| Needs `/etc/group` read live | yes (we do not hold it) | no — `sshd` calls `setgroups(1,&gid)` |
| Proven | PROVEN-HW on their unit, same OS | **UNTESTED** anywhere |
| Extra build | none | one reconfigure (`build.sh` flags + the 3 changes below) |

`ln -sP` process-manager links are the right tool, and the idiom is **PROVEN-HW on their unit** for links created *inside* the read-only IFS (`/mnt/ssh`, `/etc/passwd`) — a `-P` link is namespace, not a filesystem object. On our unit we can only show it **PROVEN-STATIC**: the factory boot itself runs `/mnt/EFS_RO/bin/ln -sP /mnt/IBASWE1 /mnt/hbdata/IBA/swe1` (`info/starter.cfg` process 62, and `/mnt/IBASWE1` resolves in `info/mount.txt`) — same binary, same flag, but into a writable directory. Whether *our* `/mnt` and `/etc` accept a `-P` link is **UNTESTED** (one `ln -sP` + `ls` settles it). They do not survive a reboot.

**Recommendation: B primary, A fallback.** B removes the three global hazards (passwd overlay, group overlay, `/mnt/ssh` alias) from a live car session at the price of one extra `configure` run and one unproven-but-should-be-identical variable (uid 99 vs 15). Build both; ship B; keep A's tarball on the Mac. For B the only flag changes are:

```sh
--prefix=/mnt/hbuser/openssh --sysconfdir=/mnt/hbuser/openssh/etc \
--with-privsep-path=/mnt/hbuser/openssh/empty --with-privsep-user=nobody
```

(plus a second `OPENSSH_WORK` directory so A's dist survives). If A is used instead, their `unit/session-setup.sh` is the reference but must be adapted: `passwd_source=/mnt/efs-system/etc/passwd` **does not exist on our unit** (we mount `/mnt/EFS_RO`, `/mnt/HBpersistence` — `info/mount.txt`), so the source is `/etc/passwd` itself, guarded by its own `cksum`.

## 8. Shortest path: build → upload → run

### 8.1 Build (host, no unit contact)

```sh
# 1. source (build.sh checks this hash and refuses otherwise)
curl -fsSLo third_party/qnx632-openssh/work/downloads/openssh-10.6p1.tar.gz \
  https://cdn.openbsd.org/pub/OpenBSD/OpenSSH/portable/openssh-10.6p1.tar.gz
shasum -a 256 third_party/qnx632-openssh/work/downloads/openssh-10.6p1.tar.gz
#   must be a9dc9565dffe8640f64d863cd29a32bc4a3dbdec0566a7fc44c5d6ee767d5f39

# 2. extract on the Mac (container python3 is 3.9 and lacks tarfile filter="data")
python3 -c "import tarfile;tarfile.open('third_party/qnx632-openssh/work/downloads/openssh-10.6p1.tar.gz').extractall('third_party/qnx632-openssh/work/work', filter='data')"

# 3. derived image with the host tools the base image lacks
printf 'FROM bmw-cic-sh4-sdk:qnx632\nRUN apt-get update && apt-get install -y --no-install-recommends make patch python3 && rm -rf /var/lib/apt/lists/*\n' > /tmp/Dockerfile.ssh
docker build --platform linux/386 -t bmw-cic-sh4-sdk:ssh -f /tmp/Dockerfile.ssh /tmp

# 4. build OpenSSH (SDK read-only, work/ rw)
docker run --rm --platform linux/386 \
  -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$PWD/third_party/qnx632-openssh:/p" \
  --entrypoint /bin/sh bmw-cic-sh4-sdk:ssh \
  -c 'setup-sdk.sh && sh /p/build.sh'

# 5. THE GATE: sizes/cksums must match their hardware-proven table (§3.3)
#    then verify_elf.py against the unit's own libc.so.2 / libsocket.so.2 (§3.3)
```

If step 5 matches, nothing about the binaries is a guess any more.

### 8.2 Upload (telnet/FTP, write mode)

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "mkdir /mnt/hbuser/openssh" "mkdir /mnt/hbuser/openssh/sbin" "mkdir /mnt/hbuser/openssh/etc" \
  "mkdir /mnt/hbuser/openssh/libexec" "mkdir /mnt/hbuser/openssh/bin" \
  "mkdir /mnt/hbuser/openssh/empty"
```

FTP STOR and MKD are **PROVEN-HW** on this unit (`FINDINGS.md` line 243), but FTP sets no mode bits, so the `chmod` below is mandatory (see §11 R6).

Upload is `curl -T` in **active** mode — `probes/connect.py ftp` is read-direction only (`ls`/`get`), so there is no `put` verb to use. Keep the login in a 0600 curlrc exactly as `connect.py` does, never on argv:

```sh
printf 'user = "%s:%s"\n' "$CIC_USER" "$CIC_PASS" > /tmp/ftp.rc && chmod 600 /tmp/ftp.rc
SRC=third_party/qnx632-openssh/work/package/ssh
for f in sbin/sshd libexec/sshd-session libexec/sshd-auth bin/entropy-pool \
         etc/sshd_config etc/ssh_host_ed25519_key etc/authorized_keys; do
  curl -sS -K /tmp/ftp.rc --ftp-port "$(ipconfig getifaddr en8)" -T "$SRC/$f" \
    "ftp://169.254.199.99/mnt/hbuser/openssh/$f"
done
curl -sS -K /tmp/ftp.rc --ftp-port "$(ipconfig getifaddr en8)" \
  -T /tmp/entropy-pool-once.bin "ftp://169.254.199.99/mnt/hbuser/openssh/entropy-pool-once.bin"
```

Uploads: the four binaries, `etc/sshd_config`, `etc/ssh_host_ed25519_key`, `etc/authorized_keys`, and the pool (copy the host key and `.pub` into `$SRC/etc/` first, or substitute their paths).

Generate the pool immediately before upload, and delete the local copy once the upload reads back byte-identical (their hygiene, `docs/build.md` §Entropy):

```sh
python3 -c "import os;open('/tmp/entropy-pool-once.bin','wb').write(os.urandom(1048576))"
```

Then set modes and test, still without starting anything:

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "chmod 700 /mnt/hbuser/openssh /mnt/hbuser/openssh/etc" \
  "chmod 755 /mnt/hbuser/openssh/empty /mnt/hbuser/openssh/sbin /mnt/hbuser/openssh/libexec /mnt/hbuser/openssh/bin" \
  "chmod 755 /mnt/hbuser/openssh/sbin/sshd /mnt/hbuser/openssh/libexec/sshd-session /mnt/hbuser/openssh/libexec/sshd-auth /mnt/hbuser/openssh/bin/entropy-pool" \
  "chmod 600 /mnt/hbuser/openssh/etc/ssh_host_ed25519_key /mnt/hbuser/openssh/etc/authorized_keys /mnt/hbuser/openssh/etc/sshd_config /mnt/hbuser/openssh/entropy-pool-once.bin" \
  "/mnt/hbuser/openssh/sbin/sshd -t -f /mnt/hbuser/openssh/etc/sshd_config"
```

`sshd -t` must print nothing and exit 0. **If it errors, stop here** — nothing is running, nothing global changed.

### 8.3 Run (foreground of a backgrounded subshell)

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib" \
  "( unset LD_PRELOAD; /mnt/hbuser/openssh/bin/entropy-pool /mnt/hbuser/openssh/entropy-pool-once.bin > /dev/shmem/egd.log 2>&1 & )" \
  "sleep 2" \
  "( unset LD_PRELOAD; /mnt/hbuser/openssh/sbin/sshd -D -e -f /mnt/hbuser/openssh/etc/sshd_config > /dev/shmem/sshd.log 2>&1 & )"
```

Then from the Mac: `ssh -p 2222 -i /tmp/cic_client_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@169.254.199.99 true`, and `sftp -P 2222 …` for a 4 KiB round trip.

- `unset LD_PRELOAD` is not superstition: on their unit an inherited `/usr/lib/libmc.so` produced `fork: Function not implemented` and SSH could not fork (`docs/persistent.md` §Startup behavior). Our `starter.cfg` sets no `LD_PRELOAD` (**PROVEN-STATIC**: grep returns nothing), but the HMI's environment can differ from inetd's.
- `-D -e` keeps `sshd` in the foreground and logging to stderr → our log file; no syslog dependency.
- Entropy readiness is *the absence of an error*: `entropy-pool` prints only on failure (usage, "Pool must be a private, single-link regular file", "Pool changed while opening", "Unable to consume RAM pool file") and `EGD stopped;` on exit (`src/entropy-pool.c`). After the `sleep`: `pidin -p entropy-pool` alive, `/dev/shmem/egd.log` empty, and `entropy-pool-once.bin` gone from the payload directory. 2 s is a guess; raise it if the log says otherwise.
- For routine use, pin the host key (`-o StrictHostKeyChecking=yes -o UserKnownHostsFile=~/.ssh/cic_known_hosts`, seeded from the host key's `.pub`); the throwaway flags above are for the first handshake only.
- The telnet shell runs at priority 10 (inetd is `10r`, `info/pidin.txt`), so `sshd` inherits 10 — the same priority their 2026-11-07 fix engineered with `nice`. No `nice` call needed **INFERRED**; if `pidin -p sshd` shows lower, use their `nice -n STEP` idiom.

### 8.4 What is most likely to fail first

In order: **the container build environment** (missing `make`/`patch`, or the Python `filter=` keyword if the tarball was not pre-extracted) — seconds to see, trivial to fix; then **`sshd -t`** (a stray `UsePAM`, or `nobody` rejected if variant B's privsep assumption is wrong); then **the first `ssh` handshake** (EGD not yet listening, or priority 10 not enough while the engine runs). All three fail *closed*: telnet keeps working, because nothing we do touches telnetd, inetd, the IFS, or flash.

## 9. Risks and mitigations

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | **An open root listener on the OBD link-local segment at a car show / workshop** | full root over a cable someone else can plug in | `ListenAddress 169.254.199.99`; key-only; **no boot persistence**; `kill` at session end (§10). Do **not** add an `ipf` rule: unlike their `pf.conf`, ours is `/etc/ipf.conf` on the read-only IFS, and `ipf -f` semantics when re-loading an existing rule set are **UNKNOWN** — a wrong flags argument could drop the rule set the unit booted with |
| R2 | Host key lives on the HDD and is reused across sessions | if it leaks, a MITM can impersonate the unit (to us) | it grants nothing *on* the unit; it is the client keys that matter. Keep it mode 600, and delete it with the payload at rollback. Do not move it to `/mnt/HBpersistence` — that is a persistence artifact |
| R3 | `sshd` starts, binds, then fails to `fork` on connect (their documented QNX failure) | silent non-working state | start with `-D -e` and read `/dev/shmem/sshd.log`; `unset LD_PRELOAD`; verify with `fork`-real workload (`ssh -tt`, sftp), not just a banner |
| R4 | `sshd`/sessions consume RAM on an embedded unit; the HMI is on the same box | sluggish or stalled HMI; `CicHighEceUsaRoot` dying triggers `SHUTDOWN_SYSTEM` | their measured cost: `jitter-egd` ~36 KiB code/376 KiB data; `sshd`+2 children unmeasured on ours (**UNKNOWN**). Run at priority 10 (at or below the app), one session at a time, `pidin memory` before/after, kill between tests. Never `kill` an integer you did not just read from `pidin` — `CicHighEceUsaRoot` owns `SHUTDOWN_SYSTEM`, and the guard refuses its name but cannot resolve a bare pid |
| R5 | `LD_LIBRARY_PATH`/`LD_PRELOAD` surprises | wrong libc, or fork failure | export the boot path explicitly, `unset LD_PRELOAD`, and check `pidin -p sshd -F '%N'` plus the log's first lines. Our binaries are proven to need only `libc.so.2`/`libsocket.so.2`, both in `/lib` |
| R6 | FTP uploads arrive without the exec bit or the right owner | `sh: Permission denied`, or `sshd` refuses a 0666 host key | explicit `chmod` list (§8.2) and `sshd -t` before starting. **UNKNOWN** whether `chmod`, `rm`, `cksum`, `ls -l` exist in this IFS — the image famously lacks `grep/head/tail/uname/date/id/find/sed/awk/netstat` (`probes/README-connect.md`). Check with `ls /bin` first; `/mnt/EFS_RO/bin` holds the factory `ln` |
| R7 | Variant A's global `/etc/passwd` overlay misbehaves for a running service | account lookups wrong process-wide until reboot | that is why B is primary. If A: copy the original verbatim, append one line, `cksum` the source before and after, re-point the links to the originals on any error (their `trap` pattern) |
| R8 | No `/dev/random` and a cold, low-priority start | entropy helper exits, `sshd` refuses | finite pool generated on the Mac, helper started first, log checked for readiness; a helper failure is visible and harmless |
| R9 | Someone turns this into boot persistence "because it works" | violates `CLAUDE.md` H6 | nothing in this plan writes flash, `starter.cfg`, `START_*`, or `/mnt/HBpersistence`. `docs/persistent.md`'s hook (`/mnt/efs-system/lsd/lsd.sh`) does not exist here — their recipe does not transfer, which is convenient |
| R10 | Telnet session dies mid-setup (the reason we want SSH) | half-uploaded payload, no listener | upload is idempotent and additive; `sshd -t` is the checkpoint; a failed session leaves only files under `/mnt/hbuser/openssh` |

## 10. Rollback — commands, and what "telnet only" looks like

```sh
# 1. read the pids, then stop the listener and the entropy helper
./.venv/bin/python probes/connect.py --allow-write run \
  "pidin -p sshd" "pidin -p entropy-pool"
#    then, with the pids you just read (numeric kill only after pidin):
./.venv/bin/python probes/connect.py --allow-write run \
  "kill <sshd pid>" "kill <sshd-session pid, if a session is still open>" \
  "kill <entropy-pool pid>"
```

`kill` on a numeric pid is allowed by the guard with a warning; **`pidin` first** (a wrong integer can be another process). A live session survives the listener's death until it exits. `/dev/shmem/mmi-sshd.pid` holds the listener pid, but reading it needs `cat` — **UNKNOWN** in this IFS, so the `pidin` route is the primary one.

```sh
# 2. remove the payload (explicit path, no rm -rf on /mnt)
./.venv/bin/python probes/connect.py --allow-write run "rm -r /mnt/hbuser/openssh"

# 3. variant A only: put the account files back where they pointed
./.venv/bin/python probes/connect.py --allow-write run \
  "ln -sfP /etc/passwd.orig /etc/passwd"   # only if the overlay re-pointed them
```

Notes:
- `/mnt/ssh` (variant A) is a process-manager link; **UNKNOWN** whether `rm` unlinks it — they never removed it, they rebooted. Leaving a dangling link is harmless.
- Verification that we are back to telnet-only, in this order: `pidin -p sshd` lists nothing, `pidin -p entropy-pool` lists nothing, `/dev/shmem/sshd.log` was not reopened (the process is gone), a TCP connect to 2222 from the Mac fails (`nc -z 169.254.199.99 2222` non-zero), `ls /mnt/hbuser` shows no `openssh`, and telnet still answers.
- **A reboot is the complete reset** — the IFS is RAM, the links are RAM, `/dev/shmem` is RAM. Only the files under `/mnt/hbuser` survive, and step 2 removes them.

## 11. What only the unit can settle

Every one of these is a run-and-see, and none of them can be inferred from the port's docs:

1. Whether the `fork` failure class recurs on **our** build (`-D -e` + a real `ssh -tt`).
2. Whether variant B's `nobody` privsep works on this QNX (`sshd -t` proves the config, not the drop).
3. Whether `chmod`/`rm`/`cksum` exist in this IFS (§9 R6) — a `ls /bin` answers it in one command.
4. Free space on `/mnt/hbuser` (3.1 MiB needed). `df` exists but rejects `-h`; plain `df` works.
5. Real memory cost of `sshd` + two children (`pidin memory`, before/after).
6. Whether the FTP-uploaded binaries keep their exec bit, i.e. whether R6's `chmod` is even needed.
7. Whether priority 10 suffices for a usable banner with the engine running (their banner once exceeded 15 s at priority 9).

## 12. Tracking

This document creates a new domain, so it is a new document under `INDEX.md` (the parent adds the row). Work items it opens, proposed for `LEDGER.md` (not yet added — the parent owns the ledger):

| proposed ID | item | type | status |
|---|---|---|---|
| `A19` | Build the QNX OpenSSH dist against `third_party/downloads/qnx632-sdk` in the i386 container and confirm the four `cksum`/size pairs (§3.3) | code | OPEN — no unit contact |
| `A20` | Run `sshd` + `entropy-pool` manually on the unit, key-only, for one session (§8.3), then roll back (§10) | probe | CAR |
| `B20` | Decide variant A (passwd overlay) vs B (`--with-privsep-user=nobody`) after A20 | design | OPEN — B recommended |
| `F6` | `/mnt` and `/mnt/hbuser` are 0775, so absolute `AuthorizedKeysFile` paths fail `StrictModes`; we use `StrictModes no`. Correct the record if the home-rewrite is adopted instead | static | OPEN |

*Claim correction log:* none yet — no claim in this document has been tested on our unit.

## Build result (2026-12-16)

**Status:** built and verified **host-side only**. No upload, no unit contact, nothing started. Every
`shle` claim below is about the files on disk in the build scratch directory; nothing is proven until
it runs on the car (§11 stands unchanged).

**Scratch (`OPENSSH_WORK`):** `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work`
(logs in `logs/`, package in `package/ssh`, tarball in `dist/`). `private/dumps/` and `tools/` were read-only
throughout; the only write into the repo is this section and `out/Dockerfile.ssh`.

### What actually ran

| Step | Detail | Label |
|---|---|---|
| Source archive | `downloads/openssh-10.6p1.tar.gz`, 2,355,244 B, sha256 `a9dc9565…767d5f39` — re-checked with `shasum -a 256` and again by `build.sh`'s own Python check | PROVEN-HW (local) |
| Extraction | on the Mac, `.venv` Python **3.14.5** (`tarfile … filter="data"`), into `work/openssh-10.6p1` — so `build.sh`'s Python 3.9 branch is never taken | PROVEN-HW (local) |
| Image | `bmw-cic-sh4-sdk:ssh` = `bmw-cic-sh4-sdk:qnx632` (i386 Debian bullseye) + `make patch python3`; image id `sha256:0b0eb298…032739` | PROVEN-HW (local) |
| In-container tools | Python 3.9.2, GNU Make 4.3, GNU patch 2.7.6, tar/gzip/sha256sum/install/file; `sh-unknown-nto-qnx6.3.0-gcc (GCC) 3.3.5 (qnx-nto)` after `setup-sdk.sh` | PROVEN-HW (local) |
| SDK | `third_party/downloads/qnx632-sdk` bind-mounted `/sdk:ro`, staged by `setup-sdk.sh` to `/opt/QNXsdk` (11 symlinks rewritten, `-B` bridges created) | PROVEN-HW (local) |
| Build script | `$OPENSSH_WORK/build-nobody.sh` — a **copy** of `third_party/qnx632-openssh/build.sh`; the file in `tools/` is untouched | PROVEN-HW (local) |
| Result | `sh /w/build-nobody.sh` exited 0; 11-line `logs/build.log`, no `error`/`fail` match; `logs/make.log` has 23 compiler warnings, none fatal | PROVEN-HW (local) |
| Dist | `dist/openssh-10.6p1-qnx632-shle.tar.gz`, 2,100,245 B, sha256 `a2ba0b4e8c530b72af0c724345a79a22123ec346285447f34058bacde9cf04f4` | PROVEN-HW (local) |

Commands (paths shortened):

```sh
docker build --platform linux/386 -t bmw-cic-sh4-sdk:ssh -f out/Dockerfile.ssh .
docker run --rm --platform linux/386 -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$WORK:/w" \
  -v "$PWD/third_party/qnx632-openssh:/p:ro" -e OPENSSH_WORK=/w -e QNX_SDK_ROOT=/opt/QNXsdk -e JOBS=4 \
  --entrypoint /bin/sh bmw-cic-sh4-sdk:ssh -c 'setup-sdk.sh && sh /w/build-nobody.sh'
```

One network user: the image's `apt-get` layer. The OpenSSH source was the cached archive; the build
itself is offline. `out/Dockerfile.ssh` now deletes the `debian-security` lines
(`find /etc/apt -name 'sources.list*' -exec sed -i '/debian-security/d'`) before `apt-get update`,
which is what makes the `python3` install succeed (§3.1 row "trivial").

### The configure line — variant B, exactly as run

Two deltas from `build.sh`, both in the copy, nothing else changed:

1. `REPO=$(dirname "$0")` → `REPO=${REPO:-/p}`, because the copy lives in `$OPENSSH_WORK` while
   `patches/`, `src/`, `unit/` stay in the read-only `/p` mount.
2. The configure line: `/mnt/ssh` → `/mnt/hbuser/openssh`, and `--with-privsep-user=nobody` added
   (their variant A relies on the `/etc/passwd` overlay instead).

```sh
./configure --host=sh-unknown-nto-qnx6.3.0 --build=x86_64-pc-linux-gnu \
    --prefix=/mnt/hbuser/openssh --sysconfdir=/mnt/hbuser/openssh/etc \
    --with-privsep-path=/mnt/hbuser/openssh/empty --with-pid-dir=/dev/shmem \
    --with-privsep-user=nobody \
    --with-prngd-port=708 \
    --with-default-path=/proc/boot:/bin:/usr/bin:/sbin:/usr/sbin \
    --without-openssl --without-zlib --without-pam --without-selinux \
    --without-kerberos5 --without-libedit --disable-pkcs11 \
    --disable-security-key --without-security-key-builtin \
    --without-hardening --without-stackprotect --without-retpoline \
    --without-pie --with-sandbox=no
```

`configure.log` confirms the intent (PROVEN-STATIC): `User binaries: /mnt/hbuser/openssh/bin`,
`Configuration files: /mnt/hbuser/openssh/etc`, `Privilege separation chroot path:
/mnt/hbuser/openssh/empty`, `PID file: /dev/shmem`, `Random number source: PRNGd port 708`, `PAM
support: no`, `Privsep sandbox style: none`. `config.h` holds `#define SSH_PRIVSEP_USER "nobody"`, and
the string `nobody` appears exactly once in each of `sshd`, `sshd-session`, `sshd-auth` — the overlay
`sshd:15:15` account is gone from the code path. `sshd -t` still cannot be run here (SH4 ELF cannot
execute on the Mac), so **UNTESTED** whether OpenSSH accepts it at runtime.

### The four artifacts

All four are `ELF 32-bit LSB executable, Renesas SH, version 1 (SYSV), dynamically linked,
interpreter /usr/lib/ldqnx.so.2, stripped` (`file`, inside the i386 container), `e_machine 0x002a`,
`PT_LOAD` flags `R+X`, no `.interp` surprises (PT_INTERP read directly from the program headers).
`DT_NEEDED` via `./probes/elf_exports.py <file> --needed`:

| Path in `package/ssh` | Bytes | POSIX `cksum` | sha256 | `DT_NEEDED` |
|---|---:|---|---|---|
| `sbin/sshd` | 853,248 | `2706760014 853248` | `81b4d31bac5d4f63…` | `libsocket.so.2`, `libc.so.2` |
| `libexec/sshd-session` | 1,189,124 | `1761403254 1189124` | `e67304ac65c58138…` | `libsocket.so.2`, `libc.so.2` |
| `libexec/sshd-auth` | 1,160,700 | `448434795 1160700` | `aa20ec4b2ff8af45…` | `libsocket.so.2`, `libc.so.2` |
| `bin/entropy-pool` | 7,632 | `206563639 7632` | `ff39fa8b8f1f228b…` | `libsocket.so.2`, `libc.so.2` |

**No library outside `libc.so.2` / `libsocket.so.2`** — both live in `/lib` (PROVEN-STATIC,
`private/dumps/lib-20261215/lib_listing.txt`). Nothing new has to exist on the unit.

**Total: 3,210,704 B = 3.0616 MiB** vs the assessment's 3,210,160 B: **+544 B (+0.017 %)**, entirely
explained by the 11-byte-longer prefix (and the longer privsep user name) embedded as string
constants. Per file: `sshd` +152, `sshd-session` +192, `sshd-auth` +200, `entropy-pool` ±0.

### The gate against their hardware-proven table (§3.3)

| Binary | Their `cksum` | Ours | Verdict |
|---|---|---|---|
| `bin/entropy-pool` | `206563639 7632` | `206563639 7632` | **byte-identical** |
| `libexec/sftp-server` (not shipped) | `1241218377 136132` | `1241218377 136132` | **byte-identical** |
| `sbin/sshd` | `3110266375 853096` | `2706760014 853248` | differs, +152 — expected |
| `libexec/sshd-session` | `4088295058 1188932` | `1761403254 1189124` | differs, +192 — expected |
| `libexec/sshd-auth` | `883102595 1160500` | `448434795 1160700` | differs, +200 — expected |
| `bin/ssh-keygen` (not shipped) | `934342447 786072` | `2099015065 786144` | differs, +72 — expected |

This is a **better** result than a blanket "matches" would be: the two binaries that carry **no**
`--prefix`/`--sysconfdir`/privsep strings (`entropy-pool`, `sftp-server`) reproduce their proven
`cksum` **exactly**, so the source, the `qnx632.patch`, the flags and the SDK are theirs; only the
three binaries that embed the new paths differ, and they differ by the length of the new strings.
Their byte-identical table cannot be reused as a deploy gate for variant B — it only certifies the
toolchain. **PROVEN-HW (local); INFERRED** that a variant-A rebuild would reproduce their table.

### Link check against the unit's own libraries

`third_party/qnx632-openssh/verify_elf.py` (their checker, section-header tolerant) run against the four
artifacts and the library files we hold:

```sh
./.venv/bin/python third_party/qnx632-openssh/verify_elf.py \
  --library private/dumps/CICDUMP-20261215-1321/files/proc_boot/boot/libc.so.2 \
  --library private/dumps/lib-20261215/lib/libsocket.so.2 \
  --output /tmp/elf-ssh-nobody.json sbin/sshd libexec/sshd-session libexec/sshd-auth bin/entropy-pool
```

`passed: true` for all four, `missing_symbols: []`, `missing_libraries: []` — every dynamic import is
exported by **the unit's** `libc.so.2` (421,888 B) and `libsocket.so.2` (139,264 B). **PROVEN-HW
(local, static).**

**Correction to §3.3:** the library path printed there, `private/dumps/live-ftp-20261215/proc/boot/libc.so.2`,
is a **0-byte file** — that FTP capture failed for `proc/boot` (the whole directory is 0 B entries).
The usable copy is `private/dumps/CICDUMP-20261215-1321/files/proc_boot/boot/libc.so.2`; use it.

### What deviates from this document's earlier assumptions

| # | Deviation | Consequence |
|---|---|---|
| D1 | The package's own `etc/sshd_config.example` still says `/mnt/ssh/...` and `ListenAddress 192.168.1.1` (their Wi-Fi unit) | do **not** install it; §6.2's config is the one for us. The binaries' compiled default is `--sysconfdir=/mnt/hbuser/openssh/etc`, so always pass `-f` explicitly anyway |
| D2 | The package includes `session-setup.sh` — variant A: rewrites `/etc/passwd` + `/etc/group` and links `/mnt/ssh` | **must not be run** on our unit; it also references `/mnt/efs-system/etc/passwd`, which we mount as `/mnt/EFS_RO`. It ships but is inert unless invoked |
| D3 | `configure` prints `** no /dev/shmem directory on this system **` | cosmetic host check for the pid dir; the target has `/dev/shmem` (PROVEN-STATIC, `docs/persistent.md`) |
| D4 | `--with-privsep-user=nobody` means the `nobody:x:99:99:Nobody:/:` line in `info/passwd.txt` is now load-bearing | first variant-B dependency; the account exists (PROVEN-STATIC) |
| D5 | The build used `python3` from **main**, with the `debian-security` repo removed in the image | if the base image is ever rebuilt, keep that sed; without it apt 404s on pinned versions |
| D6 | `--build=x86_64-pc-linux-gnu` kept as-is even though the container is i686 | cosmetic, as §3.1 said; left alone to keep the delta to one configure line |

### What is still only the unit's to settle

Unchanged from §11, plus two that are now specific to this artifact:

1. **The `nobody` privilege-separation drop** (variant B) — `sshd -t` only parses the config, it never
   performs `chroot`/`setuid`. **UNTESTED**, and it is the single largest unproven variable in the
   payload.
2. Whether `sshd` needs `/mnt/hbuser/openssh/empty` owned by `nobody` (it tries to `chown` it as root;
   on QNX the `empty/` directory we ship is mode 755, uid 0).
3. Entropy ordering (EGD before `sshd`), the `fork` class, priority 10, and the FTP mode bits — §11
   items 1 and 3–7.

Everything above fails closed: telnet is untouched, no IFS/flash write is involved, and a reboot
clears it. **Nothing here is proven on hardware.**

---

## Deployment runbook (2026-12-16)

**Status: UNTESTED.** Nothing in this section has run on the car. Every command here came out of the
static evidence below plus source-level reading of the build tree; the first execution is the test.
**Stage labels:** PROVEN-STATIC (from `private/dumps/`, the build tree, or the port's source) · INFERRED ·
UNTESTED (needs the car).

**Gate:** do not run any display probe, `pidin memory` budget check or payload experiment until
**Phase 3 passes**. If Phase 3 fails, go to Phase 4 — the unit is back to telnet-only in one command.

### R0.1 The bundle

Every path below is absolute; `$WORK` is the build scratch directory:

```sh
WORK=/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work
```

| | Path | Bytes | Label |
|---|---|---:|---|
| bundle dir | `$WORK/bundle` | 4,260,664 in 9 files | PROVEN-HW (local) |
| tarball | `$WORK/dist/cic-openssh-deploy-20261216.tar.gz` | 2,668,377 | PROVEN-HW (local) |
| manifest | `$WORK/bundle/MANIFEST.txt` | 1,804; size + sha256 per file | PROVEN-HW (local) |
| client key | `$WORK/client/cic_client_ed25519` (mode 600) | 411 | PROVEN-HW (local) |

Self-check on the Mac before uploading (must print nine `OK`s):

```sh
cd "$WORK/bundle" && shasum -a 256 -c \
  <(awk 'NF==4 && $2 ~ /^[0-9]+$/ && length($4)==64 {print $4"  "$1}' MANIFEST.txt)
```

Bundle root **is** `/mnt/hbuser/openssh`: `sbin/sshd`, `libexec/sshd-session`, `libexec/sshd-auth`,
`bin/entropy-pool`, `etc/sshd_config`, `etc/ssh_host_ed25519_key(+.pub)`, `etc/authorized_keys`,
`entropy-pool-once.bin`, `empty/` (directory). The tarball holds the same tree as `./…`, so
`cd /mnt/hbuser/openssh && tar xzf <tarball>` restores it (`/mnt/EFS_RO/opt/bin/tar` + `/bin/gzip` exist
— PROVEN-STATIC); per-file FTP STOR is still the primary path because only that gives a per-file size check.

Both keys are `-----BEGIN OPENSSH PRIVATE KEY-----` (`openssh-key-v1`), **no passphrase**, 411 B,
fingerprints `SHA256:SZ2rmc4b…GT4` (client) and `SHA256:ya5Yvy…Ma4` (host). `ssh-keygen -y -f` returned
the matching public key without prompting — i.e. the empty passphrase took. Nothing unusual in the
`ssh-keygen` output.

### R0.2 Corrections to the sections above — read before typing

| # | Correction | Evidence | Label |
|---|---|---|---|
| C1 | **`Port 22`, not 2222.** This runbook supersedes §6.2/§8.3. 22 is not in the unit's listener set (21, 23, 851, 1000, 2011, 4004, 5001, 6801, 7331, 9402, 10200) | `info/netstat.txt` | PROVEN-STATIC |
| C2 | **`PidFile` is on the HDD** (`/mnt/hbuser/openssh/sshd.pid`), not `/dev/shmem`, so a rollback needs no `cat` of RAM and no `/dev/shmem` assumption | compiled `--with-pid-dir` is `/dev/shmem`, but the config key overrides it | PROVEN-STATIC |
| C3 | **`entropy-pool` takes exactly ONE argument in this build.** §5's `<file> [port]` form is the `-DENTROPY_POOL_TESTING` variant; ours is compiled without it, so a second argument prints `Usage: entropy-pool PRIVATE_RAM_POOL_FILE (run as root)` and exits 1. The port is a compile-time 708 | `src/entropy-pool.c:77-80`, `build.sh:69` | PROVEN-STATIC |
| C4 | **`entropy-pool` prints a positive readiness line**: `EGD ready at 127.0.0.1:708; 1048576 one-use bytes`. §8.3's "readiness is the absence of an error" is wrong and slower to check | `src/entropy-pool.c:138` | PROVEN-STATIC |
| C5 | **The pool must be mode `& 077 == 0` (i.e. 0600) and `st_nlink == 1`**, owned by root, 256 B – 16 MiB, or the helper refuses it. FTP STOR creates it 0666 → **`chmod 600` is mandatory before the helper runs** | `src/entropy-pool.c:88-91` | PROVEN-STATIC |
| C6 | **`chmod`/`df`/`netstat`/`cmp`/`tar`/`grep` are not in `/bin` or `/usr/bin`** — they live in `/mnt/EFS_RO/opt/bin`; `ls`/`ln`/`sleep` are in `/mnt/EFS_RO/bin`. Use absolute paths | `private/dumps/live-ftp-20261215/mnt/EFS_RO/{bin,opt/bin}` | PROVEN-STATIC |
| C7 | **There is no hash tool on the unit at all** — no `cksum`, `sha256sum`, `md5sum` in `/bin`, `/usr/bin`, `/sbin`, `/mnt/EFS_RO/bin`, `/mnt/EFS_RO/usr/bin` or `/mnt/EFS_RO/opt/bin` (only data files end in `.md5`). sha256 is therefore computed **on the Mac after a read-back**, not on the unit | same tree listing; `md5` absent everywhere | PROVEN-STATIC |
| C8 | **`sshd -t` does cover more than §11 claims**: config parse **and** host-key load **and** the privsep-directory existence/ownership/mode check (`sshd.c:1762-1777`) all run *before* `if (test_flag) exit(0)`. It does **not** exec `sshd-session` (that check is after the test exit, `sshd.c:1811-1814`) and never drops privileges | build tree `sshd.c` | PROVEN-STATIC |

### Phase 0 — pre-flight (read-only, ~2 min)

**0.1 Link and telnet** — from the repo root:

```sh
./.venv/bin/python probes/connect.py info
```

Pass: `en8` has a `169.254.x.y`, live `status: active`, `23 telnet OPEN`. If `en8` has no address the
car's ignition/accessories are off — stop.

**0.2 Our tool assumptions** (the whole runbook rests on these four paths existing and being executable):

```sh
./.venv/bin/python probes/connect.py run \
  "/mnt/EFS_RO/bin/ls -l /mnt/EFS_RO/bin/ls /mnt/EFS_RO/bin/sleep /mnt/EFS_RO/opt/bin/chmod /mnt/EFS_RO/opt/bin/df"
```

Pass: four `-rwxr-xr-x` lines, uid 0.

**0.3 `/etc/group` — the one file we never captured.** Read it; do not write it (R5 forbids it anyway):

```sh
./.venv/bin/python probes/connect.py run "/bin/cat /etc/group"
```

Record the output in the session log. What to look for: whether gid **99** has a name (`nobody`), and
whether gid **0** lists `root`. The file existing at all is what `initgroups("root", 0)` in the session
child needs (F8 below). **If this command returns "Can't open", every login will die after
authentication** — note it and stop before Phase 2.

**0.4 Writable HDD and free space.** `df` ignores `-h` on this image (it prints `illegal option -- h`):

```sh
./.venv/bin/python probes/connect.py run "/mnt/EFS_RO/opt/bin/df /mnt/hbuser"
```

Pass: a free block count comfortably above **4,260,664 B ≈ 1,040 blocks of 4 KiB** (bundle) plus the
1 MiB pool's temporary copy. `/mnt/hbuser` is `hd0t77.3` qnx6, PROVEN writable (FTP STOR verified).

**0.5 Confirm nothing is already listening on 22 or 708** — the two ports we are about to claim:

```sh
./.venv/bin/python probes/connect.py run "/mnt/EFS_RO/opt/bin/netstat -an | grep 22"
```

(`grep` is emulated locally by `connect.py`.) Pass: no `LISTEN` on `.22` or `.708`. `22` is free per
`info/netstat.txt` already; re-checking costs one command and catches a stale process from an earlier try.

### Phase 1 — upload and verify

**1.1 Create the tree and set directory modes.** `mkdir` is `/bin/mkdir`; separate commands, not `-p`:

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "/bin/mkdir /mnt/hbuser/openssh" \
  "/bin/mkdir /mnt/hbuser/openssh/sbin" \
  "/bin/mkdir /mnt/hbuser/openssh/libexec" \
  "/bin/mkdir /mnt/hbuser/openssh/bin" \
  "/bin/mkdir /mnt/hbuser/openssh/etc" \
  "/bin/mkdir /mnt/hbuser/openssh/empty"
```

Pass: six silent commands (a second run says `File exists`, which is harmless — the upload is additive
and idempotent).

**1.2 Transfer.** `connect.py ftp` is read-direction only (`ls`/`get`) and `curl -T` STOR is refused with
`553` on this unit (PROVEN-HW), so STOR runs through `ftplib` — the transport `FINDINGS.md` records as
working — in **active** mode (`set_pasv(False)`), `TYPE I`. Paste this whole block; it reads the login
from `config/cic.env` through `connect.py`, never puts it on argv, and never prints it:

```sh
./.venv/bin/python - <<'PY'
import os, sys, ftplib, hashlib
sys.path.insert(0, "probes")
import connect as c

WORK = "/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work"
B, DEST = os.path.join(WORK, "bundle"), "/mnt/hbuser/openssh"
creds = c.credentials()                      # exits with a clear message if cic.env is missing

rows = []
for ln in open(os.path.join(B, "MANIFEST.txt")):
    p = ln.split()
    if len(p) == 4 and p[1].isdigit() and len(p[3]) == 64:   # rel bytes mode sha256
        rows.append((p[0], int(p[1]), p[3]))
assert rows, "no rows parsed from MANIFEST.txt"

f = ftplib.FTP(); f.connect(c.HOST, 21, timeout=20); f.login(*creds)
f.set_pasv(False); f.voidcmd("TYPE I")       # ACTIVE: PASV advertises 160.48.x, unroutable
try:
    for rel, n, sha in rows:
        with open(os.path.join(B, rel), "rb") as fh:
            f.storbinary("STOR %s/%s" % (DEST, rel), fh)
        print("STOR %-30s %9d" % (rel, n))
finally:
    f.quit()
PY
```

Pass: nine `STOR` lines, no exception. A `553` here means ftpd refused the path — check 1.1 ran.
**If Python is denied local-network access** (`OSError`, `EHOSTUNREACH`), that is the known TCC
behaviour, not ftpd: fall back to the `nc` recipe in §8.2/`FINDINGS.md` (control channel over `nc`,
`PORT` to the Mac's `en8` address, `nc -l <port> < file`, then `STOR`) — **UNTESTED** in this exact form.

**1.3 Verify — the authoritative check is a read-back, because the unit has no hash tool (C7).**

```sh
./.venv/bin/python - <<'PY'
import os, sys, ftplib, hashlib, tempfile
sys.path.insert(0, "probes")
import connect as c

WORK = "/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work"
B, DEST = os.path.join(WORK, "bundle"), "/mnt/hbuser/openssh"
rows = [l.split() for l in open(os.path.join(B, "MANIFEST.txt"))
        if len(l.split()) == 4 and l.split()[1].isdigit() and len(l.split()[3]) == 64]

f = ftplib.FTP(); f.connect(c.HOST, 21, timeout=20); f.login(*c.credentials())
f.set_pasv(False); f.voidcmd("TYPE I")
bad = 0
try:
    for rel, n, mode, sha in rows:
        got = bytearray()
        f.retrbinary("RETR %s/%s" % (DEST, rel), got.extend)
        h = hashlib.sha256(got).hexdigest()
        ok = (len(got) == int(n) and h == sha)
        bad += not ok
        print("%-30s %9d %s %s" % (rel, len(got), "PASS" if ok else "FAIL",
                                   "" if ok else "want %s got %s" % (sha, h)))
finally:
    f.quit()
print("\n%s" % ("ALL FILES VERIFIED" if not bad else "%d FILE(S) MISMATCHED" % bad))
sys.exit(1 if bad else 0)
PY
```

Pass: nine `PASS` and `ALL FILES VERIFIED`. This costs one round trip of 4.26 MB over link-local and
needs nothing on the unit but ftpd, which we are already using.

The **on-unit** half of the check — catch truncation without a second transfer — is the size column:
`ls -l` byte counts must equal the `BYTES` column of `MANIFEST.txt`:

```sh
./.venv/bin/python probes/connect.py run \
  "/mnt/EFS_RO/bin/ls -l /mnt/hbuser/openssh/sbin /mnt/hbuser/openssh/libexec /mnt/hbuser/openssh/bin /mnt/hbuser/openssh/etc /mnt/hbuser/openssh/entropy-pool-once.bin"
```

**1.4 Modes — mandatory, FTP sets none (R6, now PROVEN by construction).** Note the chroot directory's
mode: `sshd` refuses it if group- or world-writable (`sshd.c:1774`):

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "/mnt/EFS_RO/opt/bin/chmod 755 /mnt/hbuser/openssh /mnt/hbuser/openssh/etc /mnt/hbuser/openssh/empty" \
  "/mnt/EFS_RO/opt/bin/chmod 755 /mnt/hbuser/openssh/sbin /mnt/hbuser/openssh/libexec /mnt/hbuser/openssh/bin" \
  "/mnt/EFS_RO/opt/bin/chmod 755 /mnt/hbuser/openssh/sbin/sshd /mnt/hbuser/openssh/libexec/sshd-session /mnt/hbuser/openssh/libexec/sshd-auth /mnt/hbuser/openssh/bin/entropy-pool" \
  "/mnt/EFS_RO/opt/bin/chmod 600 /mnt/hbuser/openssh/etc/sshd_config /mnt/hbuser/openssh/etc/ssh_host_ed25519_key /mnt/hbuser/openssh/etc/authorized_keys /mnt/hbuser/openssh/entropy-pool-once.bin"
```

Pass: four silent commands. `600` on the pool is not cosmetic — `entropy-pool` refuses anything with
`mode & 077` set (C5).

### Phase 2 — run

**2.0 After every power cycle: a fresh pool** *(corrected 2026-12-17, PROVEN-HW)*. Nothing here survives
a power-off — `sshd` and `entropy-pool` are gone, and so is the pool file, because the helper **unlinks it
on start**. Generate a **new** pool on the Mac each time; **never re-upload the bundle's
`entropy-pool-once.bin`** — it is the pool already consumed on 2026-12-16, and reusing it repeats the random
stream `sshd` draws from.

```sh
P=$(mktemp -d) && chmod 700 "$P" && head -c 1048576 /dev/urandom > "$P/entropy-pool-once.bin" && chmod 600 "$P/entropy-pool-once.bin"
# STOR it to /mnt/hbuser/openssh/entropy-pool-once.bin with the Phase 1.2 ftplib block (one file), then:
./.venv/bin/python probes/connect.py --allow-write run \
  "/mnt/EFS_RO/opt/bin/chmod 600 /mnt/hbuser/openssh/entropy-pool-once.bin" \
  "/bin/ls -l /mnt/hbuser/openssh/entropy-pool-once.bin"
```

Pass: the read-back shows `1048576` bytes and `-rw-------`. Then 2.1 → 2.2 → 2.3 → 3.1.

**2.1 Entropy first.** It binds `127.0.0.1:708` and **unlinks the pool file on start** (hence 2.0); it also
must be root (`geteuid() != 0` prints the usage line).

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "( unset LD_PRELOAD; /mnt/hbuser/openssh/bin/entropy-pool /mnt/hbuser/openssh/entropy-pool-once.bin >/mnt/hbuser/openssh/egd.log 2>&1 </dev/null & )" \
  "/mnt/EFS_RO/bin/sleep 2" \
  "/bin/cat /mnt/hbuser/openssh/egd.log"
```

Pass — all three, not one:
1. `egd.log` contains exactly `EGD ready at 127.0.0.1:708; 1048576 one-use bytes`;
2. `entropy-pool-once.bin` is gone from a re-`ls` of the payload dir (deleted = it took the pool);
3. `/usr/bin/pidin | grep entropy-pool` lists one process.

Any line starting `Pool must be a private, single-link regular file` → the mode/nlink check (C5): re-run
1.4 on the pool. `bind loopback EGD port: Address already in use` → an older helper is still alive (4.1).

**2.2 Config test — the checkpoint. Nothing is running yet; a failure here costs nothing.**

```sh
./.venv/bin/python probes/connect.py run \
  "/mnt/hbuser/openssh/sbin/sshd -t -f /mnt/hbuser/openssh/etc/sshd_config; echo RC=\$?"
```

Pass: **no output at all** and `RC=0`. (`-t` covers config parse, host-key load and the `empty/`
directory check — C8. It does not prove the privilege drop.)

**2.3 Start the listener, detached from the telnet pty.** `-D -e` keeps it in the foreground of a
background subshell so the log is a plain HDD file (no syslog needed); `trap '' HUP` is ignored-disposition
so it survives the telnet session closing, and `exec` preserves that across the image change. The config
path is omitted on purpose — it is the compiled `--sysconfdir` default, which keeps the line short.

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "( trap '' HUP; unset LD_PRELOAD; exec /mnt/hbuser/openssh/sbin/sshd -D -e >/mnt/hbuser/openssh/sshd.log 2>&1 </dev/null ) &" \
  "/mnt/EFS_RO/bin/sleep 1" \
  "/bin/cat /mnt/hbuser/openssh/sshd.log"
```

Pass: the log contains `Server listening on 169.254.199.99 port 22.` (exact `logit()` text,
`sshd.c:872`). Anything else, go to the failure table.

Then confirm it is really detached — **check it from a fresh telnet session**, after the first one closed:

```sh
./.venv/bin/python probes/connect.py run "/usr/bin/pidin | grep sshd"
```

Pass: one `sshd` process. If the process is gone and `sshd.log` has no error, that was F7 (SIGHUP).

`unset LD_PRELOAD` is not superstition: their unit had an inherited `/usr/lib/libmc.so` that produced
`fork: Function not implemented`. `starter.cfg` sets none (PROVEN-STATIC), but the HMI's environment can
differ from telnetd's.

### Phase 3 — validate (key-only, from the Mac)

Pin the host key first — this is what proves the thing on port 22 is *our* listener, not something else:

```sh
WORK=/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/ssh-work
printf '169.254.199.99 %s\n' "$(cut -d' ' -f1,2 "$WORK/bundle/etc/ssh_host_ed25519_key.pub")" > "$WORK/known_hosts.cic"
```

*(corrected 2026-12-17, PROVEN)* The pin uses the **plain host**: OpenSSH only uses the bracketed
`[host]:port` form for non-default ports, so a `[169.254.199.99]:22` entry never matches and strict checking
fails with `No ED25519 host key is known`.

**3.1 The test:**

```sh
ssh -p 22 -i "$WORK/client/cic_client_ed25519" \
    -o IdentitiesOnly=yes -o BatchMode=yes -o PasswordAuthentication=no \
    -o UserKnownHostsFile="$WORK/known_hosts.cic" -o StrictHostKeyChecking=yes \
    root@169.254.199.99 'echo SSH_OK; /usr/bin/pidin'
```

**Success looks like all of:**
- exit status 0 and `SSH_OK` on stdout (no password prompt, no `Permission denied`);
- on the unit, `sshd.log` gains `Connection from 169.254.<mac> port <n> on 169.254.199.99 port 22`,
  then `Accepted publickey for root from 169.254.<mac> port <n> ssh2: ED25519 SHA256:SZ2rmc4b…`;
- `ssh -v` says `Authenticated to 169.254.199.99 ([169.254.199.99]:22) using "publickey"` and
  `Server host key: ssh-ed25519 SHA256:ya5Yvy…`;
- `/usr/bin/pidin` inside the session prints the process table, i.e. `fork` and `exec` both work on a
  real workload (R3).

**3.2 Session workload** (the `fork`/pty class only shows up here):

```sh
ssh -p 22 -tt -i "$WORK/client/cic_client_ed25519" -o IdentitiesOnly=yes \
    -o UserKnownHostsFile="$WORK/known_hosts.cic" root@169.254.199.99 'echo PTY_OK'
```

then the SFTP subsystem (what `Subsystem sftp internal-sftp` buys):

```sh
printf 'ls /mnt/hbuser/openssh\nbye\n' | sftp -P 22 -i "$WORK/client/cic_client_ed25519" \
    -o IdentitiesOnly=yes -o UserKnownHostsFile="$WORK/known_hosts.cic" root@169.254.199.99
```

Pass: `PTY_OK` once, and the sftp listing shows `sbin libexec bin etc` — not
`subsystem request failed` (which would mean the internal SFTP server never started).

### Phase 4 — rollback

**4.1 Read the pids, then kill by number** (never a bare `kill` of something you did not just read):

```sh
./.venv/bin/python probes/connect.py run "/usr/bin/pidin | grep sshd"
./.venv/bin/python probes/connect.py run "/usr/bin/pidin | grep entropy-pool"
```

```sh
./.venv/bin/python probes/connect.py --allow-write run \
  "kill <sshd pid>" "kill <entropy-pool pid>"
```

(`kill` on a numeric pid is allowed with a warning; a live session survives the listener's death until it
exits — close your Mac session first.)

**4.2 Confirm it is down and the ports are free:**

```sh
./.venv/bin/python probes/connect.py run "/usr/bin/pidin | grep sshd" "/usr/bin/pidin | grep entropy-pool"
./.venv/bin/python probes/connect.py run "/mnt/EFS_RO/opt/bin/netstat -an | grep 708"
nc -z -G 2 169.254.199.99 22 ; echo "rc=$?"        # expect non-zero
```

Pass: no process lines, no `LISTEN` on `708` (it is loopback-only anyway, so probing it from the Mac
proves nothing — ask the unit), `rc` non-zero. `entropy-pool` also prints `EGD stopped; N unused bytes
discarded` to `egd.log` on SIGTERM — a second confirmation.

**4.3 Remove the payload and the stale pid file** (explicit path; never `rm -rf` on `/mnt`):

```sh
./.venv/bin/python probes/connect.py --allow-write run "/usr/bin/rm /mnt/hbuser/openssh/sshd.pid"
./.venv/bin/python probes/connect.py --allow-write run "/usr/bin/rm -r /mnt/hbuser/openssh"
./.venv/bin/python probes/connect.py run "/mnt/EFS_RO/bin/ls /mnt/hbuser"
```

**4.4 "Back to telnet-only" is exactly this list:** no `openssh` in `/mnt/hbuser`; `pidin` shows no
`sshd`/`sshd-session`/`sshd-auth`/`entropy-pool`; TCP 22 refuses from the Mac; **telnet still answers**
(`connect.py info`). Nothing persists through a reboot: we wrote only under `/mnt/hbuser` (the HDD), the
`PidFile` was on the HDD and is deleted, and nothing touched `/mnt/HBpersistence`, `starter.cfg`, `START_*`,
the read-only IFS or flash. **No boot persistence exists to undo** — that is by design (`CLAUDE.md` H6).

### R0.3 Failure modes, most likely first

`sshd -t` proves the config, the host key and `empty/`; it never performs `chroot`/`setgid`/`setuid`
(C8). So the ranked list starts where `-t` stops.

| # | Failure | Where | Exact line / errno to look for | Smallest fix |
|---|---|---|---|---|
| **F1** | **The `nobody` privilege drop** in the auth child, on the first connection only. `sshd` keeps listening; the client sees `Connection closed by 169.254.199.99 port 22` or `Permission denied (publickey)` | `sshd.log`, immediately after `Connection from …` | sub-cases, all `fatal:`, all in the child: `chroot("/mnt/hbuser/openssh/empty"): <errno>` (EPERM/ENOSYS) · `setgroups: <errno>` (EPERM/EINVAL) · `setregid 99: …` then `setresgid 99: …` · `setreuid 99: …` then `setresuid 99: …` · `permanently_set_uid: egid incorrect gid:0 egid:0 (should be 99)` · `permanently_set_uid: was able to restore old [e]gid` / `[e]uid` | **Rebuild with `--with-privsep-user=root`** — one flag, same container, ~2 min (`build-nobody.sh` line only). Then `setgroups(1,{0})`, `setresgid(0)`, `setresuid(0)` are no-ops and the "restore old uid" self-test is skipped by design (`uidswap.c:213,227`, skipped when `pw_uid == 0`). Cost: the pre-auth child runs as root — acceptable for a cabled diagnostic session, **INFERRED**, not tried. Do **not** fix this by editing `/etc/passwd`/`/etc/group`: that is the variant-A overlay and is banned (R7). If only `chroot` fails, do not rebuild — check `empty/` is 755 root (`sshd.c:1774` would have caught a mode problem, so a failure here is a real QNX `chroot` limitation) |
| **F2** | **Exec bit lost in transit** — `sshd` starts, then aborts before binding | startup, not `-t` | `fatal: /mnt/hbuser/openssh/libexec/sshd-session does not exist or is not executable` (check is `sshd.c:1811-1814`, *after* the test-mode exit, so `-t` is silent about it) | re-run 1.4's binary `chmod` line — the check wants an owner-or-other execute bit |
| **F3** | **`empty/` mode or ownership** | startup **and** `sshd -t` | `fatal: Missing privilege separation directory: /mnt/hbuser/openssh/empty` or `fatal: /mnt/hbuser/openssh/empty must be owned by root and not group or world-writable.` | `/mnt/EFS_RO/opt/bin/chmod 755 /mnt/hbuser/openssh/empty` (FTP's default 0777 is world-writable; `sshd.c:1773-1774` requires uid 0 and no group/other write bit) |
| **F4** | **Port 22 or the address is not available** | startup | `error: Bind to port 22 on 169.254.199.99 failed: Address already in use.` (or `Can't assign requested address` if `en0`'s alias is not up) then `fatal: Cannot bind any address.` | `netstat -an` (filtered locally), or `pidin`; if something holds 22, change `Port` in `etc/sshd_config` to `2222` and re-run 2.2/2.3 (then `ssh -p 2222`). If the error is `Can't assign requested address`, `ifconfig en0` on the unit must still show the `169.254.199.99` alias |
| **F5** | **EGD not listening at the first handshake.** Listener starts fine — entropy is only requested during KEX, so this looks like "SSH is up but every connection dies" | `sshd.log`, per connection | `error: Couldn't connect to PRNGD port 708: Connection refused` then `fatal: Couldn't open /dev/urandom: No such file or directory` (`port-prngd.c:104`, `bsd-getentropy.c:71`) | `pidin` (filtered locally); if `entropy-pool` is absent, the pool file was already consumed (it is unlinked at start) → re-upload `entropy-pool-once.bin` (1.2/1.4) and re-run 2.1. No restart of `sshd` is needed: the next handshake retries EGD |
| **F6** | **`entropy-pool` refuses its own pool** | `egd.log` | `Pool must be a private, single-link regular file, 256 bytes to 16 MiB` (mode `& 077`, `st_nlink != 1`, not root-owned) · `Pool changed while opening` · `Unable to consume RAM pool file` · `Usage: entropy-pool PRIVATE_RAM_POOL_FILE (run as root)` (two arguments — see C3) · `bind loopback EGD port: Address already in use` | `chmod 600` on the pool + make sure FTP created a fresh file (nlink 1); drop any second argument; kill the old helper first (4.1) |
| **F7** | **The listener dies when the telnet session closes** (SIGHUP), silently | no log line at all, process simply absent | — (it died of a signal, not an `error()`) | the `trap '' HUP` in 2.3 is the fix; if it still dies, relaunch without `-D -e` (`sshd` daemonises and `setsid()`s, losing the log) and read `sloginfo` instead |
| **F8** | **`initgroups` at session start** — key auth succeeds, then the session closes at once. Needs `/etc/group`, which we have never seen | `sshd.log`, after `Accepted publickey` | `initgroups: …` then the child exits 1 (`session.c:1341-1344`) | Phase 0.3 tells you whether `/etc/group` exists. If it does not, no session can start and the only safe fix is out of scope (a RAM overlay of `/etc/group` is a global change — escalate, do not improvise) |
| **F9** | **`fork`/pty class** (their documented QNX failure) | first `-tt` or sftp | `fatal: fork: Function not implemented`, or `pty` allocation errors right after `Accepted publickey` | `unset LD_PRELOAD` is already in 2.3; retry at priority 10 (`nice` is `/usr/bin/nice`); if it persists, this is the port's known limitation and Phase 3 fails — roll back |
| **F10** | **Host key unusable** — the least likely, because `-t` covers it | `sshd -t` | `Unable to load host key: /mnt/hbuser/openssh/etc/ssh_host_ed25519_key` · `sshd: no hostkeys available -- exiting` · `error: error in libcrypto` (an RSA/ECDSA key — impossible here: the build is `--without-openssl`, Ed25519 only) | re-upload the key and `chmod 600`; never generate a key on the unit (no entropy for `ssh-keygen`, C5/§5) |

Ranking rationale (INFERRED): F1 is first because it is the only path that no check we can run offline
touches — but note it is *not* exotic: their unit ran this same code path with uid 15 and it worked
(PROVEN-HW on an identical OS/CPU). F2–F4 are mechanical, appear at startup with a fatal one-liner, and
are fixed by one `chmod`/config edit; they are ranked below F1 only because they announce themselves
loudly rather than looking like a dead handshake.

### R0.4 What this runbook still does not know

1. Whether `setresgid`/`setresuid` (the compat shim, since `config.h` has no `HAVE_SETRESGID`/`HAVE_SETRESUID`) drop cleanly through QNX's `setregid`/`setreuid` — F1, **UNTESTED**.
2. `/etc/group`'s content — F8, **UNTESTED** until Phase 0.3 runs.
3. Whether `ftplib` STOR survives a session where macOS denies Python the local network (the known TCC quirk) — Phase 1.2 has the `nc` fallback. *(2026-12-17: STOR from `.venv/bin/python` worked; no TCC block seen in that session — PROVEN-HW for that session only.)*
4. Whether `chmod` in `/mnt/EFS_RO/opt/bin` accepts a directory argument as expected on this image — **UNTESTED** for directories; `chmod 600` on a **file** works (PROVEN-HW 2026-12-17).
5. Real memory cost of `sshd` + children (`pidin memory` before/after) — unchanged from §11.6.
6. `trap '' HUP` **is** honoured by this `ksh` through `exec` (F7 ruled out, corrected 2026-12-17): The listener outlived the telnet session that started it and served later SSH logins (PROVEN-HW 2026-12-17).

*Claim correction log:* C1–C8 above supersede §5, §6.2, §8.3 and §11.2 of this document.
*Tested on our unit (2026-12-17, PROVEN-HW):* 2.0 → 2.1 (`EGD ready at 127.0.0.1:708; 1048576 one-use bytes`),
2.2 (`sshd -t` silent, `RC=0`), 2.3 (`Server listening on 169.254.199.99 port 22.`), 3.1 (publickey login with
the pinned host key under `StrictHostKeyChecking=yes`; `pidin` runs, so fork/exec work).

