# analysis/boot/ — boot chain carves (`fs0p2` IFS + root ImageFS)

Material **derived from the unit's firmware**. Do not commit (same class as `private/dumps/`, `CLAUDE.md` §7).
No VIN, no credentials, no key material. Basis of `docs/BOOT-CHAIN.md`, campaign target **T14**.

Everything here comes from `private/dumps/flash-20261215/fs0p2.img` (78,643,200 B, read-only) except
`opt-bin-config.sh`, which is `/mnt/EFS_RO/opt/bin/config` (= flash `fs0p3`, also present in
`private/dumps/hdd-20261217/EFS_RO/opt/bin/config`).

Labels: **PROVEN** = the byte was read. Scratch used: `$TMPDIR/opencode/boot/`.

## Correction this directory establishes

`docs/CIC-DUMP-FORENSIC-REVIEW.md` §5 and `private/FINDINGS.md` ("Three executables are not obtainable
live") state that `usr/bin/srv-starter-QNX` is **absent from `fs0p2`** (0 hits) and cannot be
recovered. **That is wrong, and the cause was the search method:** `fs0p2` is a **compressed**
(LZO) IFS + `ImageFS`, so `grep -a` over the raw image cannot see either the directory names or the
file bodies. Decompressed, the IFS directory lists `/usr/bin/srv-starter-QNX` at offset `0x4ac000`,
size `0x2c000` = **180,224 B**. It is carved here. `usr/HBproject/CicHighEceUsaRoot` and
`usr/Hmi/bin/HmiMain` are in the same image (the T1/T2 carves were correct; only the *starter* was
ever missing). **PROVEN**

## Files

| file | what it is | source offset / size | sha256 |
|---|---|---|---|
| `srv-starter-QNX.elf` | the process launch manager, statically linked, `e_shnum=0`, entry `0x080400e0`, 2×`PT_LOAD` (`0x08040000+0x291f0` R+X, `0x0806a1f0+0x1460` R+W) | `0x4ac000` / `0x2c000` (180,224 B) | `f4dab3fecd206a2b70d318dc8a280f468a55c96b5cb8ccdeb9c25cea0c4ddb7d` |
| `proc-boot-.script` | `/proc/boot/.script` — the boot script the kernel runs | `0x822cc` / `0xb64` (2,916 B) | `2ef8dd155f6b0d9426a339e2c33ce70ac5feb40241300ba12668cdc70bc5c854` |
| `starter.cfg` | `/etc/starter.cfg` — 69 processes, 64 interfaces, 50 packages (the whole boot table) | `0xa5f5f9` / `0x151b8` (86,456 B) | `ffd0be92fc49db5634dc4a8f5236d90cc22eb356fe318fc600a437929b8e945d` |
| `inetd.conf` | `/etc/inetd.conf` — ftp, telnet, discard enabled | `0xfc41c` / `0xaa6` (2,726 B) | `9b9186d3d9635245256c86fffa81d4729bfb99c15378961a5da65b589f951497` |
| `inetd.elf` | `/usr/bin/inetd` | `0x4c6000` / `0xb000` (45,056 B) | `c86fd19cba9f01f8022ad4f44f1dff054cd0ccf4acc688a119c31e7a0a5c98d5` |
| `if-test.elf` | `/bin/if-test` — the only `starter.cfg` conditional launcher | `0x356000` / `0x48e6` (18,662 B) | `a15ed43f02a1c042662b253bff7b08d17a113f129e69c74351c234d200828250` |
| `opt-bin-config.sh` | `/opt/bin/config` (ksh) — writes the `/mnt/HBpersistence` flag files | `fs0p3`, 2,078 B | `f9af2cb4057a6441fde35265712fa546ba3079aa61f302673da16d01e276678f` |
| `ifs-directory-listing.txt` | full decompressed IFS + ImageFS directory (the index every offset above is quoted from) | `fs0p2` | `cb67891ef5da95e795e1e1e3bcecbb5126df5080894aa6ab212af5701140407e` |
| `mtp-watchdog-flag-check.dis` | disassembly of the **only** code in `CicHighEceUsaRoot` that tests `NO_HMI_WATCHDOG` (`0x82f06f0`–`0x82f0870`) | `analysis/cicroot/CicHighEceUsaRoot.elf` | — |
| `dev-videowatchdog.elf` | `/usr/bin/dev-videowatchdog` — the **Carmine video watchdog** driver (PCI device, 4-bit counter ladder, pulse notification) | `0x3f5000` / `0xa000` (40,960 B) | `b3f19cd20b630a657ccbc126316ba3262884731813fb22b45528c950c4a60f20` |
| `videowatchdog-L6.cfg` | `/etc/videowatchdog-L6.cfg` — `gpu=carmine`, `delayStart=2000`, `timeoutWT=100` | `0x20df12` / `0xb4` (180 B) | `dd5dd675bedbc714c5d9383026e363eb503d4655082cde8a12739e07dd6496c4` |
| `onoff-plan-order.md` | is telnet reachable on a no-HMI boot? Action table `0x8453198`, emission order, `triggerHmiReady` is non-blocking, plan detaches failed branches, DEBUG bound to package 44 | derived from `analysis/cicroot/CicHighEceUsaRoot.elf` + `starter.cfg` | — |
| `watchdog-timing.md` | HMI/MTP watchdog: trigger is a device counter event, `0xea60`=60 000 in `CMtpStateFSM`, HmiMain probe `0x2af8`=11 000, absent≡hung, no reset if the HMI never connects | derived from both carves | — |

Not copied (already carved elsewhere, referenced not duplicated):
`analysis/hmimain/HmiMain.elf` (T2), `analysis/cicroot/CicHighEceUsaRoot.elf` (T1).

**Evidence outside this directory** (read-only, not duplicated): the two live boot records
`private/dumps/runtime-20261217/sloginfo.txt` and `private/dumps/runtime-20261217/post-reboot/sloginfo.txt` — full
`sloginfo` captures that give the *observed* package order and the executor's `t:<ms>: STRT_MP:` markers;
`private/dumps/runtime-20261217/pids.txt` / `pidin-arg.txt` (live `dev-videowatchdog` pid 21);
`private/dumps/CICDUMP-20261215-1321/files/HBpersistence/HBpersistence/` (live flag files — `START_L6ROOT`
**present**, `NO_HMI_WATCHDOG` absent, plus the two `config_start_*.sh`); and
`private/dumps/hdd-20261217/hbdata/hmi/res` (the only thing under `DEVHMI`'s stated target).

## How to regenerate

### 0. Tool

`third_party/dump_hbcifs` (HBCIFS/IFS/ImageFS dumper). It needs LZO, zlib, OpenSSL and UCL. UCL is only
used for the `hbcifs` compression variant `0x03`, which this image does not use, so a stub is
enough — that is the only reason a build works without the UCL library:

```sh
mkdir -p $TMPDIR/opencode/boot/hbcifs && cd $TMPDIR/opencode/boot/hbcifs
cp /Users/isaacrivas10/Personal/bmw/third_party/dump_hbcifs/*.cpp /Users/isaacrivas10/Personal/bmw/third_party/dump_hbcifs/*.h .
mkdir -p ucl && cat > ucl/ucl.h <<'EOF'
#ifndef UCL_STUB_H
#define UCL_STUB_H
typedef unsigned int ucl_uint;
typedef unsigned char ucl_byte;
static inline int ucl_nrv2b_decompress_8(const void *s, ucl_uint sl, void *d, ucl_uint *dl, void *w)
{ (void)s;(void)sl;(void)d;(void)dl;(void)w; return -999; }
#endif
EOF
g++ -O2 -I. -I/opt/homebrew/include -o dump_hbcifs main.cpp dump_hbcifs.cpp -llzo2 -lz -lcrypto
```

**BSD/macOS `getopt` stops at the first non-option argument.** Options must come *before* the image
or `-d`/`-x` are silently ignored and nothing is extracted:

```sh
IMG=/Users/isaacrivas10/Personal/bmw/private/dumps/flash-20261215/fs0p2.img
./dump_hbcifs $IMG > ifs-directory-listing.txt                       # list only (also: offsets)
mkdir -p p2 && ./dump_hbcifs -d $PWD/p2 -x $IMG                      # extract the whole tree
```

Extraction writes each file under its IFS path relative to `-d`, then this directory's files are
copied out. 79 MB, ~6 s.

### 1. Prove the extraction is the running image

```sh
shasum -a 256 p2/usr/Hmi/bin/HmiMain        # 1fcecdc9c62cfaff…b9a976 — identical to the T2 carve
shasum -a 256 p2/usr/HBproject/CicHighEceUsaRoot
# 4,952,064 B = the T1 carve (4,946,792 B, a3eb30d3…c7d4a) + 5,272 zero bytes of 16 KiB block
# rounding; the first 4,946,792 B match byte-for-byte.
```

### 2. Regenerate the flag-check disassembly

```sh
docker start sh4qnx
cd /Users/isaacrivas10/Personal/bmw
python3 analysis/cicroot/d.py 0x82f06f0 0x180 > analysis/boot/mtp-watchdog-flag-check.dis
```

### 3. The video watchdog pair

Both come out of the §0 extraction (`p2/`), nothing else is needed:

```sh
B=$TMPDIR/opencode/boot/p2
cp "$B/etc/videowatchdog-L6.cfg" analysis/boot/videowatchdog-L6.cfg   # 180 B
cp "$B/usr/bin/dev-videowatchdog"  analysis/boot/dev-videowatchdog.elf # 40,960 B
grep -nE 'dev-videowatchdog|videowatchdog-L6.cfg' analysis/boot/ifs-directory-listing.txt
# 258:    20df12   b4  etc/videowatchdog-L6.cfg
# 304:    3f5000  a000  usr/bin/dev-videowatchdog
shasum -a 256 analysis/boot/videowatchdog-L6.cfg analysis/boot/dev-videowatchdog.elf
```

### 4. The two live boot records (evidence, not carved)

```sh
grep -E "Package \[[0-9]+\]: 'RUN'" private/dumps/runtime-20261217/sloginfo.txt   # runtime package order
grep -oE 't:[0-9]+ms: STRT_MP: [A-Za-z0-9_:]+' private/dumps/runtime-20261217/sloginfo.txt  # plan order
grep -oE 'STRT_MP: [A-Za-z0-9_:]+' private/dumps/runtime-20261217/post-reboot/sloginfo.txt | uniq
```

## Flag state on the unit as captured (corrects an earlier assumption)

`private/dumps/CICDUMP-20261215-1321/files/HBpersistence/HBpersistence/` lists **`START_L6ROOT` present** (0 B)
and no `NO_HMI_WATCHDOG`, no `DEVHMI`. That matters: the scripts' text calls the present state *"start
the main application from the original files built into the read-only IFS"*, i.e. the ordinary boot, so
**removing** `START_L6ROOT` — not setting it — is the direction that BMW's own text describes as *"will
not start the main application"*. See `docs/BOOT-CHAIN.md` §3/§8.

## Offset convention (read before quoting an offset)

`dump_hbcifs` reports offsets in the **logical image**, i.e. the coordinate the IFS itself uses.
For an entry stored uncompressed the logical offset equals the raw `fs0p2` offset — verified for
`usr/Hmi/bin/HmiMain` (`0x2989000`, `7f 45 4c 46` at that offset in the raw image). For an entry
inside an LZO run (e.g. `srv-starter-QNX` at `0x4ac000`) the raw bytes at that offset are *not* the
file. **Therefore carve through the tool, never with `dd` on the raw image.** The T1 `carve.py`
decompresses first and reports `0x4caef8` for `CicHighEceUsaRoot` — a different coordinate system
for the same file; both carves are byte-identical (checked).
