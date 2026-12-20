# SCREENSHOT-FEASIBILITY — does `lmgrScreenshot` capture the composited screen, or only the graphics plane?

**Date:** 2026-12-16   **Status:** reference
**Scope:** static analysis of `lmgrScreenshot` in `libproject_qnxapp_collect_srvlayermanager_client.so`
(what it sends, to which device, where the image goes, what it can and cannot see) — *out of scope*:
the layermanager server, the Carmine driver internals, and anything run on the car.
Closes the question behind `LEDGER.md` **B19**.

**TL;DR**
- `lmgrScreenshot(int id, const char *path)` does **not** bring back pixels. It sends
  `devctl(fd, 0x8008050d, msg, strlen(path)+8, NULL)` to **`/dev/layermanager`**, with
  `msg = {u32 id; char path[]}`. The function has **no stack buffer** and its only allocation is
  `strlen(path)+8` bytes — a 1280×480×4 frame could not fit, by construction.
- It is a **layermanager command (class 5, code 0x0d)**, exactly the family that owns the
  displayables, the layer/viewport setters and the VFB: the artefact is produced **server-side**, for
  the object named by `id`. **Verdict: graphics plane only** — it is not evidence about the
  Carmine video (VCAP) plane, which is a different driver path (`gf_vcap_*` → `iod_msg`).
- Same fd, same per-thread control block, same `sendReceiveCtrl` as `lmgrGetVfb` / `lmgrUpdateVfb`
  / `lmgrSetOpacity` ⇒ same device, same protocol ⇒ not "something else, likely a composite".
- It needs a **prior `lmgrComponentConnect` (or `lmgrHMIConnect`)** — the only code that opens
  `/dev/layermanager` is their shared init — and `/etc/layermanager.cfg` on this unit sets
  **`disableSnapshots=1`**, so the server may refuse outright (rc 3).
- Cost is one cheap call returning one file, but the file is the server's idea of the layer, whose
  format we cannot read (the server binary is **not** in the dump). For "is the video plane showing
  X", this is not the tool.

**Read this if** you are about to use `lmgrScreenshot` (or `gf_display_snapshot`) as objective proof
of what the display is showing.  **Skip it if** you only need the graphics-layer API surface — that
lives in `GF-API-PROTOTYPES.md`.

---

## 1. Verdict

**Graphics only. Do not use it as the record of the video plane.**

Three independent reasons, strongest first:

1. **No raster can come back to the caller (PROVEN-STATIC).** The stack frame contains only the
   register saves; there is no scratch buffer, and the sole `malloc` in the function is
   `strlen(path)+8` bytes for a request message. A 1280×480×4 = 2,457,600-byte capture cannot be
   returned through a block that small, and the library imports **no `read`, no `write`, no `mmap`**.
   So the image, if any, is written by the *server* to `path`.
2. **The server that receives it is the layer manager (PROVEN-STATIC).** The fd is the one
   `openCtrl("/dev/layermanager", 0x2002)` returned; the command is class 5 code `0x0d`, in-sequence
   with `0x0c` get-dimension and `0x0e` update-vfb-rect. This is the component that owns
   *displayables* — the graphics layers — not the display controller's video overlay.
3. **The video plane is not one of its objects (INFERRED, ~90%).** Video arrives through
   VCAP → `iod_msg`, addressed by libgf (`gf_vcap_*`), and is composited by the Carmine at scanout
   (`HMIMAIN-VIDEO-PATH.md` §Q3; `GF-API-PROTOTYPES.md` §vcap). Nothing in that path creates a
   layermanager displayable, so a per-`id` layermanager snapshot has no access to those pixels.

The one honest gap: we cannot read the server, so "the server's snapshot excludes hardware overlay"
stays INFERRED. §11 gives the single-call test that would settle it, but it does not make the API
*suitable* — see §9.

---

## 2. Method — every call resolved, not guessed

The library has **no section headers**, so `readelf -s`/`nm -D` see nothing. Two independent
constructions were used, and they agree on every call:

| Step | What | Result |
|---|---|---|
| 1 | `PT_DYNAMIC` → `DT_PLTGOT` = **0x525c**, `DT_JMPREL` = 0xc60 (40 slots, `RELA`, 12-byte entries), `DT_RELA` = 0xbf4 (9 slots), `DT_SYMTAB` = 0x2d8, `DT_STRTAB` = 0x798 | GOT slot → symbol map |
| 2 | PLT stubs live in `.text` at **0x0ec4**, stride **0x1c**; each stub is `mov.l @(d,pc),r0 ; mov.l @(r0,r12),r0 ; jmp @r0 ; nop` and its literal holds the offset from `DT_PLTGOT` | stub address → symbol, decoded from the stub's *own* literal |
| 3 | every `bsrf rN` call site: target = `(addr+4) + literal`, cross-checked against the raw literal in the file | 0x2790's five calls all land on verified stubs |
| 4 | `openCtrl`'s path argument read out of `.rodata` at **0x3310** | `"/dev/layermanager"` (PROVEN) |

Both directions of the map were checked: the stub at 0xf18 must be `pthread_getspecific`, and the
GOT+0xc4 word it reads is a `pthread_key_t` at 0x5320, created at 0x167a
(`pthread_key_create(0x5320, destructor 0x15d8)`) — consistent with the value being used as a key,
not as a pointer.

Reproduce §13. The map is also needed for any future claim about this library; it is the same
technique documented in `VCAP-STRUCT-VALIDATION.md` §6.1.

---

## 3. `lmgrScreenshot` @ 0x2790 — annotated, 188 bytes (PROVEN-STATIC)

Next symbol is `lmgrUpdateVfbRect` @ 0x284c, so the extent is 0x2790–0x284b.

```
; args in: r4 -> r13 (id),  r5 -> r11 (path).  r6/r7 never read: 2-argument function.
2790: mov.l r8,@-r15          ; save r8..r14,pr — THIS IS THE WHOLE FRAME (no locals)
2792: mova 0x2824,r0
279a: mov   r5,r11            ; r11 = arg2 = path
27a0: mov   r4,r13            ; r13 = arg1 = id
27a2: mov.l 0x2824,r12 ! 0x2a38
27a8: add   r0,r12            ; r12 = 0x2824 + 0x2a38 = 0x525c = DT_PLTGOT   (PIC base)
27ac: mov.l 0x282c,r0 ! 0xc4
27b0: bsrf  r1                ; -> 0x0f18  pthread_getspecific
27b2: mov.l @(r0,r12),r4      ;     arg = *(0x525c+0xc4) = pthread_key_t at 0x5320
27b4: tst   r11,r11
27b6: mov   r0,r10            ; r10 = per-thread ctrl block (or NULL)
27b8: bt.s  0x2810            ; path == NULL  -> return 6
27ba: mov   #6,r0
27bc: tst   r10,r10
27be: bt    0x27c6            ; no ctrl block  -> return 4
27c0: mov.l @r10,r0
27c2: cmp/eq #-1,r0           ; *ctrl (the fd)
27c4: bf    0x27ca           ; fd != -1 -> continue
27c6: bra   0x2810            ; not connected -> return 4
27c8: mov   #4,r0
27ca: mov.l 0x2830,r1 ! 0xffffea90
27cc: bsrf  r1                ; -> 0x1260  strlen
27ce: mov   r11,r4            ;     strlen(path)
27d0: mov.l 0x2834,r1 ! 0xffffe802
27d2: mov   r0,r9
27d4: add   #8,r9             ; r9 = len = strlen(path) + 8
27d6: bsrf  r1                ; -> 0x0fdc  malloc
27d8: mov   r9,r4             ;     malloc(len)
27da: tst   r0,r0
27dc: mov   r0,r8             ; r8 = request buffer
27de: bt.s  0x2810            ; malloc failed -> return 6
27e0: mov   #6,r0
27e2: mov.l 0x2838,r1 ! 0xffffe6f2
27e4: mov   r11,r5            ; src = path
27e6: mov.l r13,@r8           ; msg[0] = id
27e8: mov   r8,r4
27ea: bsrf  r1                ; -> 0x0ee0  strcpy
27ec: add   #4,r4             ;     strcpy(msg+4, path)
27ee: mov.l 0x283c,r1 ! 0xffffe986
27f0: mov   r8,r6            ; arg3 = msg
27f2: mov.l @r10,r4          ; arg1 = fd
27f4: mov.l 0x2840,r5 ! 0x8008050d   ; arg2 = devctl command
27f6: bsrf  r1               ; -> 0x1180  sendReceiveCtrl
27f8: mov   r9,r7            ; arg4 = len
27fa: tst   r0,r0
27fc: bf    0x2808           ; sendReceiveCtrl != 0 (reply) -> success
27fe: mov.l 0x2844,r1 ! 0xffffeae8
2800: bsrf  r1               ; -> 0x12ec  free(msg)
2802: mov   r8,r4
2804: bra   0x2810
2806: mov   #3,r0            ; send/receive failed -> return 3
2808: mov.l 0x2848,r1 ! 0xffffeade
280a: bsrf  r1               ; -> 0x12ec  free(msg)
280c: mov   r8,r4
280e: mov   #0,r0            ; success -> return 0
2810: epilogue (restore r8..r14,pr; rts)
```

**What the frame proves.** No `add #-N,r15` anywhere: the stack holds saved registers only. The
single heap block is `len = strlen(path)+8`. There is no path in this function by which a raster —
of any size, let alone 2.4 MB — reaches the caller.

**Return codes** (all PROVEN by the branches above):

| rc | meaning |
|---|---|
| 0 | request accepted by the server (`sendReceiveCtrl` returned non-zero) |
| 3 | `sendReceiveCtrl` returned 0 — devctl failed, timed out, or the server refused |
| 4 | no per-thread control block, or its fd is `-1` (never connected) |
| 6 | `path == NULL`, or `malloc` failed |

Note what is *not* checked: `id` is used unvalidated. The sibling functions guard against "special
cids" (`cid %d is special, ignored`, strings in `CicHighEceUsaSecond`), `lmgrScreenshot` does not —
a special/bogus id is passed straight through.

---

## 4. The request on the wire

`sendReceiveCtrl(fd, cmd, buf, len)` @ 0x2ab4 is a thin wrapper: it computes a deadline from a
global timeout, arms `TimerTimeout`, then calls **`devctl(fd, cmd, buf, len, NULL)`**

```
2b36: mov.l 0x2be8,r1 ! 0xffffe5e6
2b38: add   #-4,r15
2b3a: mov.l r8,@r15            ; push NULL as the 5th devctl argument (dinfo)
2b3c: mov   r13,r5             ; cmd
2b3e: mov.l @(24,r14),r4       ; fd
2b40: mov   r11,r6             ; buf
2b42: bsrf  r1                ; -> 0x112c  devctl    (target verified against the literal)
2b44: mov   r10,r7             ; len
```
`r0` (= devctl's return) becomes the wrapper's result; `4` (EINTR) is retried, a past-deadline path
returns `0x104` (ETIMEDOUT). Callers test the result as a boolean — `0` means "no reply".

So for `lmgrScreenshot`:

```
devctl(/dev/layermanager, 0x8008050d, buf, strlen(path)+8, NULL)
buf = { u32 id;  char path[]; }        /* path NUL-terminated at buf+4 */
```

**Command encoding** (`0x8008050d`): high byte flags `0x80`, payload-size byte **0x08**, subsystem
**5**, code **0x0d**. Consistent with every other command this library sends (size byte equals the
declared request size, e.g. `0x8014050e` ↔ 20 bytes).

**Anomaly, deliberately recorded (UNKNOWN):** the declared size is 8 but `nbytes` is
`strlen(path)+8`. Either code 0x0d is a variable-length command whose size byte is a minimum/header
size, or BMW has a mismatch the server tolerates. QNX passes `nbytes` as in/out and the reply is
written into the *same* buffer (INFERRED from `devctl(3)`), so 8 also has to cover the reply — the
reply content is **UNKNOWN**.
---

## 5. Same device, same family — the layermanager command map (PROVEN-STATIC)

Every command this library sends is subsystem 5. This is one protocol, one fd, one server:

| code | command | sent by | declared req | reply |
|---|---|---|---|---|
| 0x00 | `0xc0140500` | `lmgrRegisterDisplayable` 0x1a54 | 20 | 20 (cid at +16) |
| 0x03 | `0xc0100503` | `lmgrGetVfb` 0x1f2c | 16 | 16 (surface id + dims) |
| 0x04 | `0x80040504` | `lmgrUpdateVfb` 0x2024 | 4 | — |
| 0x06 | `0xc00c0506` | internal connect 0x160c | 12 | 12 |
| 0x07 | `0x80040507` | `lmgrLockDisplay` 0x20d4 | 4 | — |
| 0x08 | `0x80040508` | `lmgrUnlockDisplay` 0x2174 | 4 | — |
| 0x09 | `0x800c0509` | `lmgrSetOpacity` 0x2214 | 12 | — |
| 0x0c | `0xc00c050c` | `lmgrGetDimension` 0x26e8 | 12 | 12 |
| **0x0d** | **`0x8008050d`** | **`lmgrScreenshot` 0x2790** | 8 + string | ≤ len |
| 0x0e | `0x8014050e` | `lmgrUpdateVfbRect` 0x284c | 20 | — |
| 0x0f | `0x8004050f` | `lmgrDebugUpdateVFB` 0x28f0 | 4 | — |
| 0x10 | `0x80100510` | `lmgrSetChroma` 0x2970 | 16 | — |

**The largest reply any command in this library can receive is 20 bytes.** There is no
"give me the frame" command in the layermanager protocol at all: the whole API reads and writes
*descriptors* (cids, ids, sizes, viewports, opacities), never rasters.

Therefore the brief's step-3 test resolves the unhelpful way: `lmgrScreenshot` is **in the same
command family as the known graphics path**, so it addresses the same object set. It is not a
distinct "ask the server for a composite" call.

---

## 6. Where the output goes

- **Destination:** a path handed to the server, `{u32 id; char path[]}`. Format (PNM/PPM/raw/…),
  size, and whether the file appears at all are decided **inside the layermanager server**.
- **The server binary is not in the dump.** `layermanager.cfg` is, but nothing that parses code
  `0x0d`: a byte search for the little-endian constant `0d 05 08 80` over all 18 MB of
  `private/dumps/CICDUMP-20261215-1321/files` returns **one hit — this client library**. No format strings
  (`.ppm`, `.bmp`, `%s`, `/mnt/`) exist in the client either.
- Consequence: **UNKNOWN** whether the file is an image at all; the client cannot tell us.

---

## 7. Why this cannot be the video plane

1. **Object identity (INFERRED ~90%).** `id` is a *displayable* id — the same cid space as
   `lmgrGetVfb(cid, out[3])`, which BMW's own wrapper logs as
   `lmgrGetVfb(wnd->cid(),&surfaceData)` and `"lmgrGetVfb OK but Surface-ID invalid"`
   (`CicHighEceUsaSecond` strings). A displayable is a graphics layer + its surface. Snapshots of a
   displayable are snapshots of layer content.
2. **The video path is separate (PROVEN elsewhere, cited).** Source selection and vcap composition
   are `gf_vcap_*` → `iod_vcap_update`/`iod_msg` on the driver handle (`VCAP-STRUCT-VALIDATION.md`
   §5, `HMIMAIN-VIDEO-PATH.md` §Q3). The layermanager never sees a VCAP frame; nothing in this
   library imports a vcap entry point (imports are `gf_layer_*`, `gf_dev_*`, `gf_display_*` only).
3. **Occupational evidence (INFERRED).** `/etc/layermanager.cfg` on this unit:
   ```
   graphicChip=CARMINE
   disableSnapshots=1
   ```
   The key is named for this feature family and is **set to 1**. If the server honours it, code
   0x0d is a debug facility that has been switched off in production (see §9 risk).

**Bottom line:** the only thing `lmgrScreenshot` could ever attest is "the graphics layer with this
cid contained these pixels". A capture source that reached the *video* plane would be invisible to
it. A negative result is not evidence either, because the snapshot is switched off.

---

## 8. The sibling that *might* have been the answer — `gf_display_snapshot` (libgf 0x8580)

Found while checking that no better candidate exists (PROVEN-STATIC, extent 0x8580–0x8620):

```
8580: 4 incoming args (r4..r7): disp, arg2, arg3, arg4
85a4: msg[8]  = *(disp+48)          ; display handle
85a6: msg[12] = arg2
85ac: msg[16] = *(*(disp+44)+64+44)
85ae: msg[20] = arg3
85b0: msg[24] = arg4
85b2: msg[28] = *(locals+36)
85b4: msg[32] = *(locals+40)
85b8: r4 = *(dev+0x32c)             ; driver io handle — same one gf_vcap_update uses
85c8: iod_msg(drvio, msg, 36, 0, 0, 26)
```
i.e. a **36-byte message to the same io-graphics handle as the vcap path, with a 26-byte reply.**
Same fissure as `gf_vcap_update` (104/24): the reply is a descriptor, not a raster, so any pixel
data would have to arrive through one of the caller-supplied arguments (arg2..arg4). The message
layout is PROVEN; **the meaning of those three arguments is UNKNOWN**, and no shipped binary on this
unit calls `gf_display_snapshot` (no hit in `symbol-usage.json`).

Recorded because it is the *only* API on the box whose name suggests a driver-side capture of a
display, and it is the one place where an argument-addressed readback could be hiding. Do not
declare it; it is unexercised.

---

## 9. Reachability, risk, cost

| Question | Answer |
|---|---|
| Needs `lmgrComponentConnect` first? | **Yes — PROVEN.** One `openCtrl` call site only (0x16d4), inside the shared init at 0x160c, which is what `lmgrComponentConnect` (0x1a04 → `braf` 0x160c) and `lmgrHMIConnect` (0x1a2c → 0x160c) jump to. It does `openCtrl("/dev/layermanager", 0x2002)`, `malloc(4)`, `*ctrl = fd`, `pthread_setspecific`. Without it, `lmgrScreenshot` returns **4** before any devctl. |
| Needs a displayable cid? | **INFERRED.** `id` is not validated by the client; a bogus/special id is sent. Whether the server snapshots an unknown id or refuses is the server's business (**rc 3** would tell). |
| Needs `lmgrLockDisplay`? | **No.** No lock is taken anywhere in the path; unlike `lmgrUpdateVfbRect` there is no locking helper call. |
| Per-thread? | **Yes (PROVEN).** The fd lives in a 4-byte per-thread block keyed at 0x5320. Calling from a different thread than the one that connected ⇒ rc 4. |
| Allocates? | One `malloc(strlen(path)+8)` + `free`, both in the tested paths. No leak on any branch. |
| Blocks? | `sendReceiveCtrl` is a synchronous `devctl` with a `TimerTimeout` deadline (global `TIMEOUT`); it retries EINTR and returns `0x104` on expiry. Bounded, same machinery every other `lmgr*` call already uses on our probes. |
| Main risk | The call is **silent**: no log line on any failure, only rc 3/4/6. With `disableSnapshots=1` (§7) a "no file appeared" result says nothing about the display. Treat the absence of output as **inconclusive**, never as a negative finding. |
| Side effects | Allocation and a devctl on a world-writable node that the HMI is actively using. Read the halt-trigger rules before calling anything on the car; this one is a request to a live compositor, so it stays in the same class as `lmgrSetOpacity`. |

**Cost of being wrong here is asymmetric:** if a future probe used a screenshot as *proof* that the
video plane was working, and the file merely showed the graphics layer (or never appeared), we would
have logged a confident false negative about the video path.

---

## 10. Prototype

```c
/* libproject_qnxapp_collect_srvlayermanager_client.so
 * 2 args (PROVEN: r4->r13, r5->r11; r6/r7 unread), returns int.
 * Requires a prior lmgrComponentConnect() on the same thread.
 * Output is produced by the layermanager server at `path`; nothing is returned to the caller.
 * rc: 0 ok | 3 devctl/server failure | 4 not connected | 6 NULL path or malloc failure */
int lmgrScreenshot(int id, const char *path);
```
**Confidence: HIGH** on the arity, types, return codes and the devctl wire form; **HIGH** that it is
a layermanager class-5 command; **MEDIUM** on the semantic name of `id` beyond "displayable cid";
**LOW/UNKNOWN** on the file format, and on whether the server honours `disableSnapshots`.

Added to `prototypes-recovered.json` as `lmgrScreenshot` (one entry only).

---

## 11. The one cheap test that would settle the INFERRED half

Not recommended as the record — only as falsification of §1 point 3, and it needs the car:

1. `lmgrComponentConnect()`, then `lmgrGetVfb(cid, out)` to confirm the cid is live.
2. `lmgrScreenshot(cid, "/mnt/hbuser/tmp/shot.dat")` — note the rc (`0` accepted, `3` refused).
3. Inspect the file: `ls -l`, `head -c 16 | xxd`, and if it looks like a raw raster, compare
   dimensions against the `1280×480` panel and the expected plane geometry.

If a file of plausible raster size appears **while the video plane is known to be showing a
distinct, identifiable image**, the file's contents answer the question; if no file appears, the
feature is off and the question is still open. Either way this does not promote the API into a
verification tool — at best it demotes or confirms the INFERRED line.

---

## 12. Confidence

| Claim | Status |
|---|---|
| `lmgrScreenshot` = 2 args, extent 0x2790–0x284b | **PROVEN-STATIC** (§3) |
| it sends `devctl(fd, 0x8008050d, {u32 id; char path[]}, strlen+8, NULL)` | **PROVEN-STATIC** (§3–§4, every call resolved through `DT_JMPREL`/`DT_RELA`) |
| the fd is `/dev/layermanager`, created only by the connect init | **PROVEN-STATIC** (0x3310 string; single `openCtrl` site 0x16d4) |
| no raster can return to the caller (no stack buffer, 8+strlen alloc, no read/write/mmap imports) | **PROVEN-STATIC** (§3) |
| same command family / device as `lmgrGetVfb`, `lmgrUpdateVfb`, `lmgrSetOpacity` | **PROVEN-STATIC** (§5) |
| all lmgr replies ≤ 20 bytes ⇒ the protocol has no framebuffer readback | **PROVEN-STATIC** (§5) |
| `id` is a displayable cid | **INFERRED** ~90% (same cid space as `lmgrGetVfb`; BMW's wrapper names it `wnd->cid()`) |
| the snapshot excludes the Carmine video overlay ⇒ *graphics only* | **INFERRED** ~90% (§7) |
| the output is a file the server writes; format unknown | **INFERRED** on "file", **UNKNOWN** on format (§6) |
| `disableSnapshots=1` disables this very command | **INFERRED** ~70% (key name + this feature family; server not inspectable) |
| runtime behaviour of any of this on the car | **UNTESTED** |

---

## 13. Reproduce

```sh
cd /Users/isaacrivas10/Personal/bmw
P=$TMPDIR/opencode/probe                      # scratch only
LIB=private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libproject_qnxapp_collect_srvlayermanager_client.so

# 1) program headers + dynamic table (works without section headers)
docker run --rm --platform linux/386 --entrypoint /bin/sh \
  -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$PWD/private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib:/libs:ro" bmw-cic-sh4-sdk:qnx632 -c \
  'sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; B=/opt/QNXsdk/host/linux/x86/usr/bin; \
   cp /libs/libproject_qnxapp_collect_srvlayermanager_client.so /tmp/lm.so; $B/sh-unknown-nto-qnx6.3.0-readelf -l -d /tmp/lm.so'

# 2) full disassembly (no symtab -> raw slice)
docker run --rm --platform linux/386 --entrypoint /bin/sh \
  -v "$PWD/third_party/downloads/qnx632-sdk:/sdk:ro" -v "$PWD/private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib:/libs:ro" -v "$P:$P" bmw-cic-sh4-sdk:qnx632 -c \
  'sh /usr/local/bin/setup-sdk.sh >/dev/null 2>&1; cp /libs/libproject_qnxapp_collect_srvlayermanager_client.so /tmp/lm.so; \
   dd if=/tmp/lm.so of=/tmp/all.bin bs=1 skip=0 count=12640 2>/dev/null; \
   /opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=0 /tmp/all.bin > '"$P"'/lmgr_full.dis'

python3 $P/gotmap.py  "$LIB"     # DT_PLTGOT/JMPREL/RELA -> slot -> symbol, plus raw GOT dump
python3 $P/callgraph.py "$LIB" "$P/lmgr_full.dis"   # stub table + every bsrf target

# 3) the device path literal
python3 -c "d=open('$LIB','rb').read(); print(d[0x3310:0x3320])"      # b'/dev/layermanager'

# 4) no server-side handler in the dump
LC_ALL=C grep -rlaP '\x0d\x05\x08\x80' private/dumps/CICDUMP-20261215-1321/files   # -> only the client lib
```

Key addresses: `lmgrScreenshot 0x2790`, `lmgrUpdateVfbRect 0x284c`, `lmgrGetVfb 0x1f2c`,
`lmgrUpdateVfb 0x2024`, `lmgrSetOpacity 0x2214`, `lmgrComponentConnect 0x1a04` → init `0x160c`,
`lmgrComponentDisconnect 0x1a18` → teardown `0x18bc`, `sendReceiveCtrl 0x2ab4`, `openCtrl 0x2a10`,
`closeCtrl 0x2a64`, PLT stubs `pthread_getspecific 0x0f18`, `strlen 0x1260`, `malloc 0x0fdc`,
`strcpy 0x0ee0`, `sendReceiveCtrl 0x1180`, `free 0x12ec`, `devctl 0x112c`; `gf_display_snapshot`
`libgf.so.1 0x8580`.

---
**Correction 2026-12-17:** §6's premise that the layermanager server is absent from our dumps is wrong — it is in the compressed boot image at the start of `fs0p2.img` (PROVEN). See `docs/LMGR-SERVER-FINDINGS.md` and the LEDGER correction of the same date.
