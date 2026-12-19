# FINDINGS-LMGR — lmgrLockDisplay / Unlock, viewports, Resize, GetDimension

Date 2026-12-17. Static analysis plus an offline build. Nothing ran on the car.
Labels: **PROVEN** = read from instructions or strings quoted here. **INFERRED** = follows from that evidence but was not observed. **UNTESTED** = predicted car behaviour.

## Sources
| what | where |
|---|---|
| client lib (unit copy) | `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/libproject_qnxapp_collect_srvlayermanager_client.so` → disassembly in `/private/tmp/claude-501/s/130954876499/scratchpad/lm/dis.txt` |
| client PLT/GOT map | `rel.txt` (`rel.py`). GOT=0x525c. The per-thread key is at GOT+0xc4 |
| annotator | `ann.py rel.txt <lo> <hi>`: resolves bsrf targets and r12-relative strings |
| **layermanager SERVER** | **`layermanager.elf`** (237,568 B). Pulled out of the compressed boot IFS at the start of `private/dumps/flash-20261215/fs0p2.img` (LZO, the same method as `$TMPDIR/opencode/ifs_list.py`; IFS entry `usr/bin/layermanager` off 4501240). Script: `extract_lm.py` (reads dumps only). Annotated disassembly: `srv.ann` (`srvann.py`, `srvplt.json`) |
| Carmine driver | `private/dumps/lib-20261215/lib/dll/devg-carmine.so` → `carm/carm.dis`, `carm/prog.txt` (carmine_layer_program) |
| HmiMain callers | `$TMPDIR/opencode/hmivideo/` (dis.py, pltmap.txt). Base 0x08040000 |
| Nav/map caller | `$TMPDIR/opencode/hmivideo/CicHighEceUsaSecond.elf` (copied into the sh4qnx container as /tmp/Second.elf). `dis2.sh` disassembles it. The client is statically linked into it |

**Correction for the record (§8).** `docs/SCREENSHOT-FEASIBILITY.md` §6 and LEDGER F5 say "the server binary is not in the dump". That is wrong. The server is in the compressed IFS in `fs0p2.img`. Earlier byte searches missed it because that region is compressed. The parent should append a correction entry rather than rewrite those documents.

## 1. Prototypes
The client wrappers all share the same rc convention. **PROVEN**: 0 = ok, 3 = sendReceiveCtrl failed or timed out, 4 = no connection on this thread, 5 = "cid is special, ignored", 6 = NULL out-pointer.
`sendReceiveCtrl` sets a **300 s** reply timeout. It uses TimerTimeout with CLOCK_MONOTONIC and flags 0x50 (SEND|REPLY) at 0x2b2c; the constant at 0x4118 is 300000000000 ns. It retries on EINTR and logs "devctl took longer than usual timeout of 3s" when a call is slow. **PROVEN**.

"Special cid" check (helper 0x157c). This refusal happens only when the environment variable `LMGR_ASN` starts with '1' (0x13ac → getenv("LMGR_ASN"), compared with '1'), and only for cids 0x200/0x210/0x201/0x211. **PROVEN**. Without LMGR_ASN=1, no cid is special. This adds a condition the earlier SetOpacity write-up did not state.

| function | args | prototype | devctl | payload | evidence |
|---|---|---|---|---|---|
| lmgrLockDisplay 0x20d4 | 1 | `int lmgrLockDisplay(int display)` | 0x80040507 | {display} 4 B | Only r4 is read (stored @r14). No special check. Strings "locking display %d". **PROVEN** |
| lmgrUnlockDisplay 0x2174 | 1 | `int lmgrUnlockDisplay(int display)` | 0x80040508 | {display} 4 B | Same shape as Lock. **PROVEN** |
| lmgrSetSourceViewport 0x24e0 | 5 | `int lmgrSetSourceViewport(int cid,int x,int y,int w,int h)` | 0x8014050b | {cid,x,y,w,h} 20 B | r4-r7 plus one stack arg at @(68,r14) (8 pushes + 36 B frame). The payload is built at r14+0..16. Server log "DEVCTL_SET_SOURCE_VIEWPORT(cid,x,y,w,h)". HmiMain 0x8aed37e passes 4 + 1 stack. The Nav source string is `lmgrSetSourceViewport(window->cid(), 0, 0, w, h)`. **PROVEN** |
| lmgrSetDestinationViewport 0x22bc | 6 | `int lmgrSetDestinationViewport(int cid,int x,int y,int w,int h,int display)` | 0x8018050a | {cid,x,y,w,h,display} 24 B | Stack @(68)=h, @(72)=display. Log "cid=%d, display=%d, set dest viewport(x,y,w,h)". Server log "(cid,x,y,w,h,display)". HmiMain 0x8aed448 passes 8 B of stack. The Nav string ends with `...getHeight(),0)`. **PROVEN** |
| lmgrResizeDisplayable 0x1e8c | 3 | `int lmgrResizeDisplayable(int cid,int w,int h)` | 0x800c0502 | {cid,w,h} 12 B | Special-cid refusal applies. Server "DEVCTL_RESIZE_DISPLAYABLE(cid,w,h)". **PROVEN** |
| lmgrGetDimension 0x26e8 | 2 | `int lmgrGetDimension(int cid,int *wh)` | 0xc00c050c | {cid,-1,-1} in/out | Writes wh[0], wh[1] only on success. A NULL wh returns rc 6. **PROVEN** |

Bonus results, **PROVEN** from server log strings:
- `lmgrShowDisplayables`' third argument is the **display** ("DEVCTL_SHOW_DISPLAYABLES(%s,num cids=%d,display=%d)").
- **`lmgrSetOpacity`'s third argument is also the display** ("DEVCTL_SET_OPACITY(cid=%d,opacity=%d,display=%d)"). This closes LEDGER F5. Passing 0 is correct for display 0.

Client-side ASN path. With LMGR_ASN=1 and an HMI cid, the viewport calls skip the devctl. They call gf_layer_set_src/dst_viewport(layer, x, y, x+w, y+h) on the client's own gf layers and then gf_layer_update_multi(...,2,0). They return 0 without sending anything. **PROVEN**. Not relevant to cid 301.

## 2. Semantics

### Lock / Unlock — answer to (a): **it cannot keep the HMI off the screen**
Server code, **PROVEN** from the disassembly in srv.ann:
- `CMsgHandler::lockDisplays` (0x8044e24) never reads the payload. It calls `CGraphicsManager::lockDisplays(GM)` (0x8047304), which sets **one global flag** GM+88 = 1 and logs "already locked" if it was set. The display number is ignored.
- While the flag is set, `CMsgHandler::updateQueue` pushes DEVCTL_UPDATE_VFB / UPDATE_VFB_RECT into a CCmdQueue and **does not reply**. `unlockDisplays` (0x8044e80) pops each queued command, executes it, then "replying to all waiting clients", then clears the flag.
- `CGraphicsManager::showDisplayables` (0x80471xx) **always** re-attaches the requested displayables to layers. Only the final hardware update (0x804e458) and splash removal are skipped when GM+88 != 0 (0x804725c test). A show issued during a lock takes effect at unlock.
- No owner check was found. Any client's Unlock clears the flag. **INFERRED**: no reference to the locking client exists in either path.

Who calls it, **PROVEN**:
- HmiMain `COSQNXGFDraw::setLocked` (vtable slot 17, 0x8aece60) calls lmgrLockDisplay/Unlock(this[8]). The method has deferral logic tied to its update method (0x8aecb84, which calls lmgrUpdateVfb and then re-applies the pending lock state).
- The navigation process (`CPMapLayerManagerImpl::requestComitUpdate`, CicHighEceUsaSecond 0x84ee130) logs "call lmgrUnlockDisplay" and calls the static `lmgrUnlockDisplay(0)` (0x8777e4c) on its commit path. lmgrLockDisplay is not even linked into that binary.

Conclusion: Lock is a global **commit/batch** lock: freeze presentation, let clients prepare, release everything at once. It is not an ownership pin.
- If we hold it, the HMI's NAV show is recorded and appears at the next unlock. **INFERRED**
- The nav process unlocks on every map commit, so the map would arrive anyway. **INFERRED**
- While we hold it, **our own** lmgrUpdateVfb blocks until someone unlocks (up to 300 s), and so does the HMI's own update thread. **INFERRED**
- Verdict: **useless for (a), and dangerous if held**. This is "INFERRED, high confidence". The real on-car behaviour is UNTESTED; `p_lock --lock` checks it.

### Viewports — answer to (b): **no hardware scaling expected**
- **PROVEN**: the server maps each shown displayable onto a hardware layer (`gf_layer_set_surfaces` + `gf_layer_enable`).
- **PROVEN**: `CLayer::setSourceViewport` (0x8052254) and `CLayer::setDestinationViewport` (0x805236c) take {x,y,w,h}, clamp x,y≥0 and w,h≥1, and call gf_layer_set_src/dst_viewport(layer, x, y, x+w-1, y+h-1). So viewports operate per cid and per layer.
- **PROVEN**: there is a "Hardware limitation -> The source viewport of layer(gf index=%d) cannot be adjusted" path for some layers.
- **PROVEN** that the server imports no gf_draw_blitscaled (only gf_draw_blit2). It has no software scaling.
- **PROVEN** for the Carmine driver: carmine_layer_set_dest_viewport (0x13100) stores the corners plus a 12-bit window w/h. carmine_layer_set_source_viewport (0x130a0) stores four values. carmine_layer_program (0x135c0, 1630 B) contains **no division or multiply on viewport sizes and no scale-register writes**. It writes the window position/size and the source origin only.
- **INFERRED**: src≠dst therefore crops or pans; it does not scale. A 320x200 surface given a 1280x480 destination will show a 1280x480 window. Pixels beyond the surface come from adjacent VRAM (visual garbage, read-only) or from the clamp. **UNTESTED**: `p_lock --viewport` shows which.
- Map usage (strings, **PROVEN**): src (0,0,w,h) is used *instead of* Resize to change the used size of a larger VFB. dst places the window. Nobody in the firmware uses src≠dst sizes.
- **What would actually cut the 44 ms (INFERRED)**: GPU scaling through `gf_draw_blitscaled` (11 args, already recovered, HIGH). The driver ships `carmine_ctx_scaled_blit`. Blit a 320x200 canvas into the 1280x480 VFB on the Carmine, which moves upscaling and most of the transfer (~256 KB instead of 2.4 MB host→VRAM) onto the GPU. Measure whether the scaled path is hardware or `ffb_ctx_scaled_blit` (software).

## 3. Probe: out/gfx/p_lock_main.c
- Build: `build_one p_lock p_lock_main.c` plus EXTRA_SYMS (lmgrGetDimension, lmgrLockDisplay, lmgrSetDestinationViewport, lmgrSetSourceViewport, lmgrUnlockDisplay) in out/build-gfx.sh. Result: **RESULT: OK**, `out/p_lock` is 39,388 B, and `-Wall -W` is clean.
- Imports (PROVEN, readelf): libc basics, gf_*, lmgr*, `kill` (from the backend restore). There is no exec, fork, system, spawn or mount.
- `python3 probes/decl-check.py` → **mismatches: 0**. The six prototypes above were added to `prototypes-recovered.json`.
- Modes: `--plan`, `--lock` (hold default 5 s, **hard max 8 s**), `--viewport` (default 320x200 → dst 0,0,1280,480; hold ≤30 s; `--vw/--vh/--src/--dst/--no-src`), `--unlock-only` (recovery).
- Safeguards: alarm(60); SIGHUP ignored; INT/TERM/ALRM stop the run; fatal signals → `_exit(70)`. The restore order is unlock → viewports back to (0,0,vw,vh) → show 256 → unregister 301 → disconnect. There is no UpdateVfb while locked. The `/tmp/p_lock.locked` marker exists for as long as we hold the lock.

## 4. Proposed car commands (parent, user present; NOT run)
Runner scripts are in this directory: `plock-lock-run.ksh` and `plock-viewport-run.ksh`. They copy the pbench-run.ksh pattern, add a `--plan` echo, and run `p_lock --unlock-only` if the marker survives. They contain no halt-trigger words.

```
bench/cic-capture.sh plock-lock --push out/p_lock --push out/p_guard --run $TMPDIR/opencode/lmlock/plock-lock-run.ksh
#   user: when "LOCKED: press NAV now" appears (~2 s in), press NAV once; note the screen during and after the 5 s hold
bench/cic-capture.sh plock-vp   --push out/p_lock --push out/p_guard --run $TMPDIR/opencode/lmlock/plock-viewport-run.ksh
#   user: note whether the 320x200 pattern is scaled (thick grid, 4x) or shown 1:1 with garbage/black around it
```
(The runner scripts may need to move under bench/ if cic-capture only accepts repo paths. This agent was not allowed to touch bench/.)

Classification: pushing the binaries to /mnt/hbuser/tmp is PERSISTENT (allowed). The run itself is EPHEMERAL (RAM state in the layermanager, /tmp marker).

## 5. Risks
- **Lock:** while held, every client's lmgrUpdateVfb blocks, including the HMI's own draw thread. The HMI liveness watchdog reboots in about 30 s if HmiMain stalls (p_guard header), hence the 8 s cap. If p_lock dies locked, the global lock persists until someone unlocks. p_guard does not unlock; the runner does it with `--unlock-only`. Fallback: any map commit from nav unlocks display 0. If the screen freezes and the runner did not recover it, run `./p_lock --unlock-only` by hand before considering anything else.
- **Viewport:** without scaling, a destination larger than the surface displays out-of-surface VRAM. That is cosmetic: the display controller only reads. Viewport state on a hardware layer might carry over to the next displayable attached to that layer; the probe resets both viewports before restore, and the HMI sets its own viewports. A safer first run is `--dst 320,40,640,400` (stays inside the panel).
- Both modes register cid 301 exactly as Doom/p_bench do. They have the same p_guard restore story.

---
**Location note 2026-12-17 (parent):** this file was copied from the subagent's scratch folder. The
artifacts it cites under `$TMPDIR/opencode/lmlock/` are preserved in **`analysis/lmgr-server/`**
(local only, never commit), and the scripts in **`probes/lmgr/`**. The extraction was
re-run from `private/dumps/flash-20261215/fs0p2.img` and reproduces `layermanager.elf` byte-exact. The
HmiMain caller analysis it cites (`$TMPDIR/opencode/hmivideo/`) was not copied; the call
sites are listed in `HMIMAIN-VIDEO-PATH.md`.
