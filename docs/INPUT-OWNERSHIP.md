# INPUT-OWNERSHIP — can a non-HMI process own or suppress HMI input?

**Date:** 2026-12-17   **Status:** live
**Scope:** the input *transport* only — `/dev/ipc/ioc/*` (`dev-ipc`), who reads it, and whether any
control in it can gate another client. UI focus, plugin pages and terminal-UI forwarding are
summarised from existing evidence, not re-derived.

**TL;DR**
- Carved and verified `usr/bin/dev-ipc` (69,632 B) and `usr/bin/dev-videoctrl` (49,152 B) from the
  boot IFS in `fs0p2.img`; sha256 recorded in `analysis/inputown/README.md`.
- `dev-ipc`'s whole control surface is **7 devctl codes**; every one is per-client (blocking mode,
  priority) or whole-driver (`/dev/ipc/onoff` start/stop). **None** can make a reader exclusive,
  gate, or mask delivery to another client.
- Each `open()` gets its own OCB with its own queue slot index, so reading is per-client by
  construction. No `ioctl`, `mmap` or `fcntl` handler exists at all — `devctl` is the only control.
- `HmiMain` does **not** open the input device: 0 `/dev/ipc` strings in 19.6 MB and no dev-ipc
  interface in `starter.cfg`. Which process/plugin consumes `ch4` is **not in the dumps**.
- **Answer: no such mechanism exists in this build** beyond plugin-page focus + `addHandlerWithMap`.
  The on-car `devctl 0x40040505` client-count read is what settles the remaining gap.

**Read this if** you are about to fight the HMI for keys (B28).  **Skip it if** you only need the
`ch4` wire format (that is `CH4-WIRE-FORMAT.md`).

---

## 1. Carve result (PROVEN)

| artifact | IFS entry | offset in decompressed IFS | size | sha256 | checks |
|---|---|---|---|---|---|
| `analysis/inputown/dev-ipc.elf` | `usr/bin/dev-ipc` | `0x3aeef8` | 69,632 | `9a56fa8d…32be7e` | ELF32 LE, SH-4, `e_type=2`, 6 phdrs, entry `0x08041860` |
| `analysis/inputown/dev-videoctrl.elf` | `usr/bin/dev-videoctrl` | `0x3bfef8` | 49,152 | `9a881b93…aed7431` | same checks, 5 phdrs, entry `0x08041720` |
| (regenerable) `dev-videowatchdog.elf` | `usr/bin/dev-videowatchdog` | `0x3e7ef8` | 40,960 | `b3f19cd2…c4a60f20` | same |
| (regenerable) `vdev-tunnelipc.elf` | `usr/bin/vdev-tunnelipc` | `0x442ef8` | 32,768 | `70a4e170…2302ab9a` | same |

Method: LZO block chain from the QNX6 startup header (the `layermanager` carve method,
`docs/HMIMAIN-VIDEO-PATH.md` §1), then the IFS directory offsets. `analysis/inputown/carve.py`
performs all four carves and the header checks (`ALL CHECKS PASSED`).

`dev-ipc` is **not** section-header-less like HmiMain: it keeps a `QNX_info` section —
`NAME=dev-ipc`, `DATE=2006/11/03`, `PLABEL=PL_qnx_dev-ipc_06445A`. Its `e_flags` (0x11) are a QNX 6.3
flavour the QNX objdump refuses, so disassembly goes through `objdump -D -b binary -m sh4` on a
slice (`analysis/inputown/dis.py`). Only imports and `main` have symbols; every else is address-only.

Runtime configuration, from `private/dumps/CICDUMP-20261215-1321/info/starter.cfg` (PROVEN):
`/usr/bin/dev-ipc -V 0x10EE -D 0x7534 -A 0xB0000 -I 0x0A -c 7 -n ipc/ioc -i 1` → **7 channels**,
device tree **`ipc/ioc`**, IRQ 0x0A. Nodes created (PROVEN, `0x804763e`/`0x8047728`/`0x804776c`):
`/dev/ipc/ioc/onoff`, `/dev/ipc/ioc/watchdog`, `/dev/ipc/ioc/ch2 … ch8`. The table index *is* the
channel number (entries 0/1 are onoff/watchdog, 2–8 are `ch%d`), so there is no `ch0`/`ch1` — which
matches the idle sweep in LEDGER A26, where `ch8` exists.

## 2. `dev-ipc` channel semantics (PROVEN unless marked)

**How a client is registered.** `open` is a one-line wrapper over `iofunc_open_default`
(`0x80490c0`; table slot at `0x804ffb8+4`). The per-open OCB is the driver's own 56-byte block
(`calloc(1,56)` at `0x8048ca0`–`0x8048ca6`): mode byte **OCB+48 = 2** by default (`0x8048cb2`–
`0x8048cb8`), pending rcvid **OCB+28 = -1** (`0x8048cc0`), it is inserted into the **per-channel
client list at `chan+0x8c`** under the channel mutex (`0x8048ce2` → `0x80441ae0`, `0x8048cec`), and
it is given its own **queue slot index at OCB+24** (`0x8048d80` calls `0x8046f80` = *reserve a free
slot*, stored at `0x8048d86`). Close (`close_dup 0x8048f80`) unlinks it from the list
(`0x8048ee0`), unblocks a pending read (`iofunc_notify_remove 0x8048f94`, `MsgReply 0x8048fa8`) and
releases the list entry with the OCB.

**Client count is per channel and observable.** `chan+0x90` holds it; `0x8047c80(chan, new)` logs
`dev-ipc: Client count changed (ch:%u, old:%u, new:%u)` (`0x8047d02`), stores it (`0x8047d1e`) and
sends an unsolicited pulse with code `*(chan+0x7c)` (`0x8047d26`). It is reset to 0 for every
channel by the shutdown path (`0x8047ea0`, loop at `0x8047ed0`), restored from a saved array when
communication restarts (`0x80420ca`), and read by the notify handler to OR a condition bit into its
flags (`0x8049626`–`0x8049630`). Nothing branches on it to **drop or admit data**.

**Delivery is per client, and the fan-out is explicit.** `read` (`0x8049100`) dispatches on the
channel index at `chan+0x74` (`0x8049146`). If the caller's own slot holds a frame it replies
immediately: `0x8047100(queue, *(ocb+24))` = *"is my slot empty?"* (`0x80491b0`/`0x80491b2`), then
`0x8048980` fetches that slot (`0x8047180`, `0x80489a4`), `MsgReply`s it (`0x80489c0`) and marks it
consumed (`0x8047220`, `0x80489ce`). If empty, it stores the pending rcvid/length at OCB+28/+32 and
returns the resmgr sentinel `0x80000000` (`0x80491bc`–`0x80491d0`) — the deferred-read "additional
read access" handshake whose failure string is at `0x804da18`. The pusher is `0x8048b80`, installed
per channel as a **pulse handler** with code 2 (`pulse_attach` stub `0x80414e8`, call at `0x8048580`):
it walks the client list and, for **every** client with a pending read, calls
`0x8048980(*(ocb+28), *(ocb+32), ocb, *(ocb+24))` (`0x8048bd8`) — one copy per client into that
client's own slot — then clears the pending rcvid (`0x8048c24`). **That is the copy-to-every-reader
mechanism, at instruction level**: no client can observe or consume another's copy, which is why
reading `ch4` does not disturb the HMI (matches A23/D21 on the car).

**Table.** The io-func table is at `0x804ffdc`; only six slots are populated (`0x8048478`–`0x804848e`):

| slot | handler | note |
|---|---|---|
| `+4` read | `0x8049100` | index-addressed, per client |
| `+8` write | `0x80492a0` | queues outbound, per channel |
| `+12` close_dup | `0x8048f80` | deregisters the client |
| `+16` close_moc | **0** | not provided |
| `+20` notify | `0x8049540` | QNX `ionotify`; subscription is per subscriber |
| `+24` devctl | `0x8049680` | the entire control surface (§3) |
| `+28` unblock | `0x8049900` | |

There is **no** `ioctl`, `mmap`, `fcntl`, `lseek`, `dup` or `stat` handler — those requests get the
resource manager's default error. `devctl` is the only way in. **PROVEN** (table census).

**Outbound.** `write` takes a tx slot (`0x8047400`), fills `[len][chan]`+payload (`0x8049354`–
`0x804936c`, payload copied with `resmgr_msgread` `0x8049372`), pushes it (`0x8047440`,
`0x8049396`) and kicks transmission with `0x80451a0(chan)`. Writes above **254 bytes** are refused
with `0xf0` (`0x80492e6`–`0x80492ee`). A global priority list orders the shared FPGA channel
(strings `dev-ipc: Priority list`, `Level (%u) -> Entry (%u, %u)`).

## 3. The complete devctl family (PROVEN — every comparison in the handler)

The handler compares **seven** constants in total; anything else returns 89 (`0x8049702`). Two are
accepted only on `/dev/ipc/ioc/onoff` (`chan+0x74 == 0`, tested at `0x80496e4`); the rest only on
channel nodes.

| dcmd | node | data | meaning | anchor |
|---|---|---|---|---|
| `0x80010507` | chN | 1 B in, **0 or 2 only**, else 89 | **set blocking mode** (per open) | dev-ipc `0x80497f0`–`0x8049808` (stores **OCB+48**); consumer `0x804937a` |
| `0x40010501` | chN | 1 B out | **get priority** | dev-ipc `0x8049860`–`0x8049868` (`chan+0x70`); ipc-test `0x8041690` |
| `0x80010502` | chN | 1 B in | **set priority** | dev-ipc `0x80498c0`–`0x80498d6`; ipc-test `0x80416d2` |
| `0x40040505` | chN | 4 B out | **get client count** (`chan+0x90`, under `0x8047bc0`) | dev-ipc `0x8049744`–`0x804975e` |
| `0x40040506` | chN | 4 B out, value `0xfe` | max payload / channel limit (**INFERRED**: equals the 254-byte write cap) | dev-ipc `0x8049840`; cap at `0x80492e6` |
| `0x503` | onoff | none | **startup / communication on** (`0x8047ac0`, sets global byte `0x804ffa8`) | dev-ipc `0x80496f2`; ipc-test `0x8041852` |
| `0x504` | onoff | none | startup (unconditional variant) | dev-ipc `0x80496fc`; ipc-test `0x80418c6` |

Three independent sources agree, so none of these is guessed:

1. **dev-ipc itself** — the comparison chain and the branch bodies (addresses above).
2. **The vendor's own client** — `private/dumps/live-ftp-20261215/mnt/EFS_RO/opt/bin/ipc-test`: `devctl(fd,
   0x40010501, &b, 1, NULL)` at `0x8041690` for `getPriority`, `0x80010502` at `0x80416d2` for
   `setPriority`, `0x503`/`0x504` at `0x8041852`/`0x80418c6` for `startup`/`shutdown`.
3. **The vendor's documentation, shipped as a script** — `opt/bin/iocecho.ipc` documents
   `setPriority(id, priority)` with **"high: 0, default: 100, low: 255"**, which is exactly the
   one-byte field at `chan+0x70` (initialised to 100 at `0x8047660`).

Cross-check on the newest client: `CicHighEceUsaRoot` opens `/dev/ipc/ioc/ch2`
(`0x82e9930`–`0x82e9932`) and immediately issues `devctl(fd, 0x80010507, {0}, 1, NULL)`
(`0x82e995c`–`0x82e9960`), logging `Could not set on/off channel to blocking mode!`
(`0x8477a30`) on failure. **PROVEN** — and it proves a third-party process may hold a channel client
and set its *own* blocking mode; it says nothing about other clients.

**What is absent (the actual answer).** There is no dcmd, and no non-devctl path, that can
(a) make one client exclusive, (b) stop or disable another client, (c) set an event mask that
suppresses delivery to others, or (d) re-point another client's index. Priority is per channel
(tx ordering for everyone); blocking mode, slot index and notify subscription are per open. The
only whole-system control is `/dev/ipc/onoff` start/stop — that silences **us as well as the HMI**,
and on this unit it would also cut the CAN bridge (`ch2` to `CicHighEceUsaRoot`). Not a lever.

(Dormant code note: read and devctl also special-case channel index `0xff` — `0x80491a4`,
`0x8049724`. No node is created with that index in this configuration, so those branches are
unreachable here. **PROVEN** for the special-case, **INFERRED** for unreachability.)

## 4. The HMI side — where input is received

| claim | label | evidence |
|---|---|---|
| `HmiMain` contains **no** `/dev/ipc` string | PROVEN | 0 hits over the 19,604,384 B carve (`strings -a`, this session) |
| `HmiMain` never opens an input device | PROVEN | 4 `open` sites only: `/proc/%s/as` at `0x821ef76` and three generic helpers (`0x8d6c9f8`, `0x8d75c00`, `0x8d767e6`, path from a struct per `HMIMAIN-VIDEO-PATH.md` §3) |
| `HmiMain` is not wired to `dev-ipc` at boot | PROVEN | `starter.cfg`: HmiMain `RequiresInterface` = 16 (`BMWOTFagent`), 33 (`IFS2Ready`), 39, 40 — `dev-ipc` provides only 4, 5, 6 (`ch2/ch5/ch6`) |
| `HmiMain` receives keys as framework service events | PROVEN (symbols) | `CMainMenuCCSController::onCCSRotaryEncoder(CSvcFunctionProxy)` `0x824dbb4`, `CMFLKeysController::onPushRotaryButton(CSvcFunctionProxy)` `0x827b268`, `CHmiButtonInputHandler` etc. |
| The only in-HMI key *consumer* that forwards outbound is the TUI state | PROVEN | `CTerminalUIState::onKeyInputEvent` `0x8f43934` → `CPxyAuxiliaryInput` peer (B28) |
| Which process/plugin reads `ch4` | **UNKNOWN** | not HmiMain, not `CicHighEceUsaRoot` (ch2 only), not `CicHighEceUsaSecond` (ch7 only), not `dev-videoctrl`. Plugins are `dlopen`ed `.so`s from `/mnt/EFS_RO/Hmi/data/ro/Plugins/`, and **no plugin code is in the dumps at all** — the FTP mirror kept only placeholders (`libPIM.so` is the 5 bytes `dummy`) |
| Any HMI-side flag an external process can set | **UNKNOWN, none found** | the HMI's key state is the toolkit focus + plugin page; the only documented lever is `addHandlerWithMap` on a focused page, which needs a plugin installed at boot |

Consequence: even if a driver-level gate existed, the HMI does not take its keys from `dev-ipc` in a
way this dump exposes — so "gating the driver" was never the same question as "stopping the HMI".
The empirical fact (reading `ch4` does not stop the HMI) is therefore doubly explained: per-client
delivery **and** the HMI not being the reader.

## 5. Answer

**No.** In this build there is no driver-level, HMI-level or framework-level mechanism by which an
independent process can stop the HMI acting on input while our app runs. The levers that exist are:

| lever | effect | usable? |
|---|---|---|
| plugin page focus + `addHandlerWithMap` | toolkit consumes keys on the focused page | only by installing a plugin (EFS_RO write, forbidden) or the untested second-HmiMain route |
| `devctl 0x80010507` blocking mode | our own reads block/don't | no effect on any other client |
| `devctl 0x80010502` priority | tx ordering on that channel | no effect on rx delivery |
| `devctl 0x504` on `/dev/ipc/onoff` | stops the whole IPC core | destructive; also kills our input |
| override the plane + re-assert `show(301)` every 500 ms | hides the menu, keys still act | what we do today |

**What would settle the remainder** (in value order):
1. **On car, read the ch4 client count**: `open("/dev/ipc/ioc/ch4", O_RDONLY)` then
   `devctl(fd, 0x40040505, &n, 4, NULL)` with the HMI running. `n == 1` proves the HMI is not a
   `ch4` client and its input arrives elsewhere; `n >= 2` identifies it as a peer and says the
   remaining lever is HMI-side focus. Read-only, no writes, no takeover. The driver imports no
   credential API at all (84 PLT entries; `analysis/inputown/README.md` regenerates the list).
2. **Re-validate the devctl list on the live driver**: send one unlisted dcmd (e.g. `0x40010503`)
   and expect `89`/`ENOSYS`. `fs0p2` is the *fallback* image, and `HMIMAIN-VIDEO-PATH.md` §1.5
   already warns the live `/usr` can differ from the carve.
3. **FTP the plugin tree read-only** (`/mnt/EFS_RO/Hmi/data/ro/Plugins/*/*.so`) and grep it for
   `/dev/ipc` — that closes the one UNKNOWN above without touching the unit.


### Correction — the client-count devctl was measured and is NOT a client count (2026-12-17)

This document (and the campaign's C2) claimed `devctl(fd, 0x40040505, &n, 4, NULL)` yields the
number of clients attached to the channel, and that `n==1` would prove the HMI never reads `ch4`.
**Measured on the car with `p_mem`:** the value is `1` when only our probe holds the device, still
`1` with a second reader (`cat`) verifiably open, and `1` again after releasing it. So the value is
constant and the inference is **withdrawn**. What the devctl actually reports is unknown.

What did hold up, from the same session:
- `/dev/ipc/ioc/debug` reports per-channel statistics. **Channel 4: rx 42,102 msgs, size 254, ~90/s**
  — the channel is in active use, so the "nobody reads ch4" idea is dead on its own.
- `CicHighEceUsaRoot` (the ESA app, pid 14) contains `/dev/ipc/ioc/ch2` **and the format string
  `/dev/ipc/ioc/ch`**, i.e. it builds channel paths dynamically; `HmiMain` contains **zero**
  `/dev/ipc` strings. So the `ch4` consumer is ESA, not the HMI — INFERRED, consistent with every
  measurement we have.

Consequence for B28: input reaches the HMI **through ESA's component layer**, the same host that
owns video. Any input-ownership work therefore belongs with the component transport, not with
`dev-ipc` controls, which are per-client and cannot gate another consumer.
