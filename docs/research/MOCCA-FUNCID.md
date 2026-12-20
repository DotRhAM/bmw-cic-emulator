# MOCCA-FUNCID — how `buildVideoConnection` / `startVideoGrabbing` / `requestStartVideoSource`
# are numbered, and why the numbers cannot be fixed offline

Date 2026-12-17. Campaign target **T9**. Offline static analysis of the `CicHighEceUsaRoot` carve;
nothing ran on the unit. Uses (does not re-derive) `CICROOT-MOCCA.md` §3.3 and
`MOCCA-CLIENT-PROTOCOL.md` §5.2. Labels: **PROVEN** = instruction quoted with its address;
**INFERRED** = reasoning on quoted bytes; **UNKNOWN** = not in the artefact.
Artifacts: `analysis/mocca-funcid/` (`gen.sh` regenerates every file); scratch `$TMPDIR/opencode/mocca-funcid/`.

## 0. Bottom line

| question | answer | label |
|---|---|---|
| carve reproduces the campaign hash? | **yes**, 4,946,792 B, sha256 `a3eb30d3…c7d4a` | **PROVEN** |
| where are the two "taste tables"? | sink collect fn **`0x81b7b18`**, master collect fn **`0x81bfa80`**; the campaign's `0x81b7b10`/`0x81bfb30` are a pool slot / a mid-block instruction | **PROVEN** |
| id formula | `id = (u16)(registry->count - 1)` `0x808c6e8`–`0x808c6ec`, stored into `node+12` `0x806ff36` | **PROVEN** |
| "the registry" | **one process-global** vector of declaration nodes (`+0 count`, `+4 capacity`, `+8 data`) | **PROVEN** |
| which nodes get ids? | **only method declarations** (`0x806fefc`/`0x806ff4c`); implementations and parameters never | **PROVEN** |
| do base methods count? | **yes** — `CONSTRUCTOR` is #7 (sink) / #1 (master) and shares the vector with every other class | **PROVEN** |
| absolute ids of the three ops | **not derivable from this dump** | **UNKNOWN** (§5) |
| relative declaration order | `startVideoGrabbing` **13**, `requestStartVideoSource` **17**, `buildVideoConnection` **16** (master) | **PROVEN** |
| literal funcId for these ops? | **none**; the only funcId-shaped literals are MOST-device request codes, a different namespace (§6) | **PROVEN** / **INFERRED** (§6) |

## 1. Carve and entry points

* Hash re-verified → `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a`, 4,946,792 B. **PROVEN**
* Sink collector entry **`0x81b7b18`** (first `jsr` at `0x81b7b48`; `0x81b7b10`–`0x81b7b16` is an
  8-byte literal pool); master collector entry **`0x81bfa80`** (`0x81bfb30` is mid-block). **PROVEN**

## 2. The registration loop that assigns the number

| step | instruction(s) | label |
|---|---|---|
| one builder per declaration | `0x806fefc(node, parent, name)`; 4-arg form `0x806ff4c`. **1,984 reference sites** in the binary | **PROVEN** |
| node fields | `node+0 = r5` (project key string) `0x806ff28`; `+4 = name` `0x806ff24`; `+8/9/10` flags; `+12 = 0` `0x806ff2c`, then the id `0x806ff36` | **PROVEN** |
| registry | `0x806ff2a jsr 0x808c66c` (load `0x806ff12`): `r9 = 0x84ab06c`, `if(!*r9) *r9 = new(20)`+ctor. **r4 (the node) is never read** → one vector for the whole process | **PROVEN** |
| insert | `0x808c6e4 jsr 0x8066fa4(registry,&node)` → `0x8066eb8`: `count=*(reg)`, `cap=*(reg+4)`, `data=*(reg+8)`, append | **PROVEN** |
| number | `0x808c6e8 mov.l @r8,r1` / `0x808c6ea add #-1,r1` / `0x808c6ec extu.w r1,r0` → returned, stored at `node+12` | **PROVEN** |
| sentinel | `node == 0x84b7c2c` returns **0 without inserting** (`0x808c6d6`/`0x808c6da`/`0x808c6dc`) | **PROVEN** (purpose **UNKNOWN**) |

**Base offset — the real answer.** There is no small fixed base. The vector is shared by every class,
so an op's id is its *insertion index*: the count of live declaration nodes when its collect ran;
each class's `CONSTRUCTOR` and event handlers are declared first and **do** consume numbers ahead of
its own methods. Not counted: **implementations** (`0x8072ac0` writes `+0 code`, `+4 name`,
`+8 description`, zeroes `+12/+16`, and inserts into a **second** singleton `0x84aaaec` via
`0x80729f8`, which has no `count-1`) and **parameters** (`0x807203c`; `0x808c6cc` has **exactly two
call sites** in the whole binary, both inside the declaration builders). **PROVEN**

**De-registration recycles numbers.** `0x806ff9c(node)` zeroes `node+12` (`0x806ffaa`) and erases the
node from the same vector (`0x806ffa4` loads `0x808c66c` → `0x808c6ac` → `0x8072998` = find `0x8072864` +
range-erase `0x8068894`). **PROVEN**. Each collect has two modes via its wrapper (`0x81b8180` =
`collect(1,0xffff)`, `0x81b819c` = `collect(0,0xffff)`): mode 1 runs the declaration blocks
(`r8 = (arg1==1) && (arg2==0xffff)`, `0x81b7b2e`–`0x81b7b3c`); mode 0 skips them and runs the
trailing de-registration block (guard `tst r11,r11` → pops only when `arg1==0`, `0x81b7e54`). **PROVEN**

## 3. Table 1 — `CPVideoSinkDevImpl` collect, entry `0x81b7b18`

All 23 are declarations with ids (`0x806fefc`), `node+0` =
`project_mostdev_collect_videosink_CPVideoSinkDevImpl` `0x84280a8` except #21.

| # | node | `r6` name | # | node | `r6` name |
|---|---|---|---|---|---|
| 1 | `0x84bdb24` | `processEvent_MOST` | 13 | `0x84bda64` | **`startVideoGrabbing`** |
| 2 | `0x84bdb14` | `handleMostEvent_SET` | 14 | `0x84bda54` | `stopVideoGrabbing` |
| 3 | `0x84bdb04` | `handleMostEvent_GET` | 15 | `0x84bda44` | `getProperty` |
| 4 | `0x84bdaf4` | `handleMostEvent_INCDEC` | 16 | `0x84bda34` | `requestInfo` |
| 5 | `0x84bdae4` | `handleMostEvent_StartResAck` | 17 | `0x84bda24` | **`requestStartVideoSource`** |
| 6 | `0x84bdad4` | `handleMostEvent_AbortAck` | 18 | `0x84bda14` | `requestStopVideoSource` |
| 7 | `0x84bdac4` | `CONSTRUCTOR` | 19 | `0x84bda04` | `requestDelayVideoSource` |
| 8 | `0x84bdab4` | `processEventLogdev` | 20 | `0x84bd9f4` | `requestErrorVideoSource` |
| 9 | `0x84bdaa4` | `processEventCSGVideoManagementNotificationEvent` | 21 | `0x84bd9e4` | `callback` (key `…_videosink_callback`) |
| 10 | `0x84bda94` | `makeVideoDisplayable` | 22 | `0x84bd9d4` | `getFbasInput` |
| 11 | `0x84bda84` | `initMostProperties` | 23 | `0x84bd9c4` | `videoSinkTimerEvent` |
| 12 | `0x84bda74` | `setProperty` | | | |

Call sites, same order: `0x81b7b48`, `b5a`, `b6c`, `b7e`, `b90`, `ba2`, `bb4`, `bc6`, `bd8`, `bea`, `c08`, `c1a`, `c2c`, `c3e`, `c50`, `c62`, `c74`, `c86`, `c98`, `caa`, `cc8`, `cda`, `cec` (prefix `0x81b7`; full list in `tables.tsv`).
Then `0x81b7cfa` zero-inits `0x84bdc0c` (`0x81b20f0` — not a declaration, no id); five implementation
nodes (`0x8072ac0`, no ids) `0x81b7d04`–`0x81b7da0`; parameters `brightness`/`contrast`/`yoffsetoffset`
(`0x807203c`, no ids); mode-0 de-registration of #23…#18 (`0x81b7e64`–`0x81b7ea0`). **PROVEN** (`tables.tsv`).

## 4. Table 2 — `CPVideoConnectionMasterDevImpl` collect, entry `0x81bfa80`

`node+0` = `project_mostdev_collect_videoconnectionmaster_CPVideoConnectionMasterDevImpl` `0x842add4`,
except #22–#24.

| # | node | `r6` name | # | node | `r6` name |
|---|---|---|---|---|---|
| 1 | `0x84bde10` | `CONSTRUCTOR` | 13 | `0x84bdd50` | `finishRequest` |
| 2 | `0x84bde00` | `initMostProperties` | 14 | `0x84bdd40` | `abortRequest` |
| 3 | `0x84bddf0` | `processEvent_CHBLogDevInfoEvent` | 15 | `0x84bdd30` | `processSingleAck` |
| 4 | `0x84bdde0` | `processVideoSwitchVMLogDevEvent` | 16 | `0x84bdd20` | **`buildVideoConnection`** |
| 5 | `0x84bddd0` | `processEvent_MOST` | 17 | `0x84bdd10` | `removeVideoConnection` |
| 6 | `0x84bddc0` | `handleMostEvent_ABORTACK` | 18 | `0x84bdd00` | `routeVideoConnection` |
| 7 | `0x84bddb0` | `handleMostEvent_STARTRESACK` | 19 | `0x84bdcf0` | `addToConnectionTable` |
| 8 | `0x84bdda0` | `handleMostEvent_STARTRESULT` | 20 | `0x84bdce0` | `sendListVideoConnection` |
| 9 | `0x84bdd90` | `handleMostEvent_SESSION_PENDING` | 21 | `0x84bdcd0` | `setListVideoConnection` |
| 10 | `0x84bdd80` | `checkRequestQueue` | 22 | `0x84bdcc0` | `callback` (key `…_callback`) |
| 11 | `0x84bdd70` | `checkConnections` | 23 | `0x84bdcb0` | `callback` (key `…_buildVideoConnection`) |
| 12 | `0x84bdd60` | `processRequest` | 24 | `0x84bdca0` | `callback` (key `…_removeVideoConnection`) |

Call sites: `0x81bfaae`, `ac0`, `ad2`, `ae4`, `af6`, `b08`, `b1a`, `b2c`, `b3e`, `b50`, `b6e`, `b80`, `b92`, `ba4`, `bb6`, `bc8`, `bda`, `bec`, `bfe`, `c10`, `c2e`, `c40`, `c52`, `c64` (prefix `0x81bf`).
Then `0x8072ac0` implementation nodes `…_taste` `0x84bde98`, `…_buildVideoConnection` `0x84bde7c`
(code `0x81bf7f8`), `…_removeVideoConnection` `0x84bde40` (code `0x81bf674`) — **no ids**; parameters
`source`/`sink` for both (no ids); mode-0 de-registration of #24…#13 (`0x81bfd6a`–`0x81bfe0e`). **PROVEN**.

## 5. The arithmetic chain, and where it stops

```
id(method) = number of live declaration nodes inserted before it      [0x808c6e8-0x808c6ec]
           = base(class, in the process collect order) + ordinal - 1

startVideoGrabbing      = base_sink   + 12      (ordinal 13)
requestStartVideoSource = base_sink   + 16      (ordinal 17)
buildVideoConnection    = base_master + 15      (ordinal 16)
```

`base_*` is **not a constant**: it is the vector length when that class's mode-1 collect ran, and the
vector is shared by every class in the process. **PROVEN** (mechanism) / **UNKNOWN** (values):

* 1,984 builder reference sites exist across ≈1,180 collect functions, so `base_*` is plausibly in the
  hundreds — but the collectors' walk order is not referenced from the dispatch path. The only static
  ordering artefacts are the dotted-name list `0x83a82f0`–`0x83a89cc` and an address-sorted
  code-pointer array at `0x84a74e0` (a symbol/stack-trace table — it also holds event decoders, so it
  is not a call list). **PROVEN** (contents) / **UNKNOWN** (order).
* Runtime factors: whether an earlier class's mode-0 teardown ran (shrinks the vector), whether a
  class is instantiated at all, and which per-interface collector (`…Config`, `…callback`, `_taste`)
  ran first. **UNKNOWN** offline. That `node+12` is literally the doorbell word is **INFERRED**: the
  sender puts `*(classinfo+8)` in `msg[2]` (`0x806bc7a`) and the receiver indexes `fns[]` with `msg[2]`
  (`0x806c0c2`–`0x806c0ca`), but the proxy that fills `classinfo+8` is not in this binary.

So: the three **absolute ids cannot be fixed statically from this artefact** — the numbering is a
property of the process, not of the op. That is T9's answer, and it is stronger than "not found".

## 6. Literal funcIds in the binary: none usable

* The id path is arithmetic only; `0x808c6cc` has two call sites and none takes a literal. The
  formatter that would print name→id, `%s -> %s: request%s ,#%X` `0x83addf8`, has **no reference** in
  either PT_LOAD — the `--dsitrace=` path (`0x83af6a8`) is compiled out, so there is no debug print or
  default call to cross-check against. **PROVEN** (absence).
* The only funcId-shaped literals in the video area are `0x8263432 → 0x0104`, `0x8263434 → 0x0102`,
  `0x8263436 → 0x0101`, compared with `*(event+44)` in the `CHBMOSTDevice` request stub `0x82632e8`
  (`0x8263300`–`0x82633b8`). They select MOST-device request shapes (the event's own function word),
  a different namespace from the doorbell's dense index; mapping them to the three ops is **UNKNOWN**.

## 7. The one observation that settles it — and the evidence index

Sample the process's declaration vector once, on the unit:

1. vector = `*(0x84ab06c)` → `{count, cap, data}`; node *i* → `node+12` must equal *i*;
2. so `id(startVideoGrabbing)` = index of pointer `0x84bda64` in `data` (= `*(0x84bda64+12)`),
   and `id(buildVideoConnection)` = index of `0x84bdd20` (= `*(0x84bdd20+12)`), once video is up.

`--dsitrace` on one captured video start prints the same numbers as `name -> id`, one line each, and
needs no build. Everything else here is pinned by bytes. `analysis/mocca-funcid/gen.sh` regenerates
`registry.txt` (allocator, insert, erase, impl/param builders, sender id source), `taste_sink.txt`
(`0x81b7b18` +0x39a), `taste_master.txt` (`0x81bfa80` +0x3a0) and `tables.tsv` (both tables,
machine-decoded by `tables.py`); base carve and tools in `analysis/cicroot/`.
