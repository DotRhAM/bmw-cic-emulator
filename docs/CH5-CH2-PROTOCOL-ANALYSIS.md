# CH5 / CH2 Protocol Analysis — Offline Decode of PCH4 Capture Logs

Static analysis only. No device access, no writes to the unit, nothing executed on hardware.
Decoding scripts: `$TMPDIR/opencode/ch5parse.py`, `ch5fields.py`, `ch5cadence.py`, `ch5outliers.py`.
Every claim below carries **PROVEN** (shown from the bytes) / **INFERRED** (consistent, not proven) /
**UNKNOWN**.

---

## 0. Provenance caveat — read this before trusting the filenames

| Claim | Status |
|---|---|
| All four logs print the identical banner `path=/dev/ipc/ioc/ch4`, differing only in `seconds=` and `pid=` | **PROVEN** (banners are byte-identical apart from those two fields) |
| `FA DE` appears 0 times in `sw-ch5.out`, `a26-ch5-act.out`, `sw-ch2.out`, `a26-ch2-act.out` | **PROVEN** (byte-pair grep, 4/4 files, 0 hits) |
| The banner `path=` field is hardcoded / not the real channel, and the four files really did come from ch2 and ch5 | **INFERRED** — the ch5 files decode perfectly under a non-ch4 framing (§1), and no file contains a single ch4 frame |
| Which `/dev/ipc/ioc/ch*` node each file actually came from | **UNKNOWN** — asserted by the operator, not by any byte in the log |
| The tool's ch4 decoder failed on all four files (`messages=0 reported=0`, `resyncs=1473` of 1488 bytes on ch5-idle) | **PROVEN** — consistent with "this is not ch4 data" |

Action item: re-confirm the channel per capture before any conclusion is used operationally.

---

## 1. ch5 framing — the model is **PROVEN**

```
frame = T:u8  S:u8  L:u16le  body[L]  TICK:u16le        total = L + 6
```

Tested by parsing the concatenated stream and requiring every byte to be consumed:

| File | bytes | frames | consumed | leftover | frames landing off a read boundary |
|---|---|---|---|---|---|
| `sw-ch5.out` (idle, 4 s) | 1488 | 98 | 1488 | 0 | 0 |
| `a26-ch5-act.out` (active, 20 s) | 7440 | 490 | 7440 | 0 | 0 |

- **PROVEN**: `L` is the body length in bytes, little-endian, at offset 2; `total = L + 6` holds for all 588 frames (no exceptions, no truncation, no leftover).
- **PROVEN**: gating check — every frame's `T` byte lands on a value in {`0x01,0x02,0x03,0x0f,0x10`}; a wrong offset would produce garbage types. 588/588 valid.
- **PROVEN**: the two bytes after the body are a 16-bit **free-running counter**, little-endian: monotonically non-decreasing across all 588 frames, 0 violations (deltas 0…110).
- The competing hypothesis from the brief (`len` at offset 0, or a "type" at offset 1) is **refuted**: `0x0f 03 10 00 …` decodes as `T=0x0f S=0x03 L=16`, total 22, which is exactly the observed read length; reading `L` at offset 0 gives `0x0f03 = 3843`, impossible.
- **UNKNOWN**: meaning of `S` (byte 1). It is constant per class (`{01→00, 02→0f, 03→0f, 10→00, 0f→03}`) and never varies within a class in either capture. Could be a port/route/direction tag; no evidence to choose.

### Read boundaries — reads are message-aligned, **not** arbitrary chunks

| Claim | Status |
|---|---|
| Every `read()` returned exactly one whole frame (588 frames / 588 reads, all four size classes) | **PROVEN** — read-length histogram exactly equals frame-size histogram `{10:4, 12:25, 14:40, 20:25, 22:4}` (idle), `{10:20, 12:125, 14:200, 20:125, 22:20}` (act) |
| No message spans two reads; no read contains two messages | **PROVEN** — 0 of 588 frames start or end off a read boundary; 0 reads with >1 / 0 frames |
| Therefore the channel has datagram (one-message-per-read) delivery semantics | **INFERRED** — a fast reader draining a stream in frame-sized writes produces the same observation; the writer emits one frame every ~40 ms, giving the reader ample time |

Consequence: there is **no terminator and no CRC**. Ch4's `FA DE` does not exist here; the trailer is a timestamp, so any CRC-looking equidistribution test would be meaningless.

---

## 2. ch5 message classes, sizes and cadence

`TICK` is the same 16-bit counter for all classes, so it is a usable sample clock.

| T | S | n idle | n act | total size | body | cadence (tick period, exact) | idle % | act % |
|---|---|---|---|---|---|---|---|---|
| `0x02` | `0x0f` | 40 | 200 | 14 | 8 × `0x00` (constant) | 100 ticks, delta set {90,99,100,110} idle / {98…102} act | 40.82 | 40.82 |
| `0x10` | `0x00` | 25 | 125 | 20 | counters + tick copy | **160 ticks, delta set = {160} exactly** | 25.51 | 25.51 |
| `0x01` | `0x00` | 25 | 125 | 12 | u32 counter + tick copy | **160 ticks, delta set = {160} exactly** | 25.51 | 25.51 |
| `0x03` | `0x0f` | 4 | 20 | 10 | `01 01 01 01` (constant) | 1000 ticks, {999,1000} | 4.08 | 4.08 |
| `0x0f` | `0x03` | 4 | 20 | 22 | `4e 02 44 02` + 12 × `0x00` (constant) | **1000 ticks, delta set = {1000}** | 4.08 | 4.08 |

- **PROVEN**: `0x01` is always immediately followed by `0x10` at the *identical* tick — 150/150 occurrences, delta 0, no other class ever shares a tick with a same-tick neighbour (0 cases). They are one atomic publish pair.
- **PROVEN**: class distribution is identical in both captures to 2 decimal places (40.82/25.51/25.51/4.08/4.08 %).
- **PROVEN**: totals are exactly the periodic schedule over the window — active 20 s: 200 = 10 Hz, 125 = 6.25 Hz, 20 = 1 Hz. No surplus frame exists to be a "user input" message.
- **PROVEN**: byte rate is 372.000 B/s in both captures (1488/4 and 7440/20); 24.5 msg/s in both.
- **INFERRED**: one tick ≈ 1 ms. Tick spans are 3899 in a 4 s run and 19904 in a 20 s run → 975…995 ticks/s, i.e. tick period 1.005–1.026 ms. So real cadences are ≈100 ms (10 Hz), ≈160 ms (6.25 Hz), ≈1 s. A 16-bit 1 kHz counter wraps every 65.5–67 s.
- **UNKNOWN**: the absolute epoch of the counter; whether 6.25 Hz has any meaning beyond "160 ms".

### Decoded fields

| Class | Offset | Field | Behaviour | Status |
|---|---|---|---|---|
| all | body end (trailer) | `TICK` u16le | free-running, monotone, 0 violations / 588 | **PROVEN** |
| `0x01` | 0–3 | u32 counter | increments **82415 median per 160 ticks**, min 82405 / max 82444 (jitter ±0.02 %) — a hardware clock, not an event stream | **PROVEN** monotone u32; **INFERRED** clock |
| `0x01` | 2–3 | = high word of same counter | +1/+2 per interval, +30 total in 3.84 s — consistent with carry of the u32 | **PROVEN** |
| `0x01` | 4–5 | = `TICK` | byte-identical to the frame trailer in 150/150 frames | **PROVEN**; why duplicated: **UNKNOWN** |
| `0x10` | 0, 4, 8 | 3 × u16 counters | monotone; ≈12.1 Hz, ≈12.3 Hz, ≈30.9 Hz (tick-normalised); deltas are jittery (0…14) with no clean divisor of the tick | **PROVEN** monotone; **INFERRED** rates; meaning **UNKNOWN** |
| `0x10` | 2, 6, 10 | `0x0001`, `0x0002`, `0x0002` | constant | **PROVEN** constant; meaning **UNKNOWN** |
| `0x10` | 12–13 | = `TICK` | byte-identical to trailer in 125/125 | **PROVEN** |
| `0x0f` | 0–1, 2–3 | `0x024e` (590), `0x0244` (580) | constant in both captures | **PROVEN** constant; meaning **UNKNOWN** |

---

## 3. THE KEY QUESTION — does ch5 correlate with the user's actions? **No.**

| Test | Result | Status |
|---|---|---|
| New message class only in active capture | none (`only-in-active = []`) | **PROVEN** |
| Class disappears in active capture | none | **PROVEN** |
| Body change in the constant-body classes (`02`,`03`,`0f`) | 1 distinct body each, identical across both captures | **PROVEN** |
| Extra/missing frames vs the ideal 10 Hz / 6.25 Hz / 1 Hz schedule | exact integer match in both captures (200/125/20 in 20 s) | **PROVEN** |
| Cadence change around the actions | period delta sets unchanged (`{160}` exactly, `{1000}` exactly) | **PROVEN** |
| Discrete step-change (event marker) in the only variable fields | 1 marginal outlier in 124 intervals (`w0` +9 vs median 1); no clustered or repeated anomaly; class `0x01`'s u32 clock has 0 intervals above 2× median | **PROVEN** (no clustering) |
| Any field value outside the monotone trend | none — all six variable fields are monotone in both captures | **PROVEN** |

**Answer: negative.** Nothing in the ch5 read direction correlates with MENU, the 3 right rotations, or
the knob press. ch5 in these captures is a **closed, clock-locked telemetry stream**: every frame is a
scheduled periodic publish at a fixed rate, and the only content is a 1 ms timestamp plus free-running
counters. The bodies of the three fixed-body classes are byte-identical between idle and active.

**One honest anomaly** (do not over-read it): class `0x10`'s first counter runs at 10.42 Hz in idle vs
12.15 Hz in active (+17 %). Class `0x10`'s other two counters moved the other way by ~3 %. This is a
*rate* difference over the whole 20 s window, not a discrete bump, it would imply ~35 extra counts
against 5 user actions, and the two captures are separate runs — so **INFERRED: cross-run drift or a
variable-rate source, not evidence of user-input correlation**.

Caveat on the negative: it covers the **read** direction only. If ch5 or ch2 is the HMI's **write**
path, our `O_RDONLY` capture could never contain the button messages (§5).

---

## 4. ch2 — rate up, content unchanged except one field

| Capture | reads | bytes | msg/s | distinct messages | read lengths |
|---|---|---|---|---|---|
| `sw-ch2.out` (idle, 4 s) | 4 | 36 | 1.00 | 1 | all 9 |
| `a26-ch2-act.out` (12 s) | 15 | 135 | 1.25 | **2** | all 9 |

Message (9 bytes, no FA DE, no tick): `12 00 | 00 31 00 7c | 00 00 | 02`

| Claim | Status |
|---|---|
| 6 of 9 byte positions are invariant across all 19 captured frames (0,1,2,3,4,5,8) | **PROVEN** |
| Bytes 6–7 are `00 00` in 18/19 frames and `0a 55` in exactly 1 (in the active capture) | **PROVEN** |
| ch2 does **not** fit the ch5 frame: `L` at offset 2 would be `0x3100` (12544) or `0x0031` (49) as BE; neither yields a 9-byte frame | **PROVEN** (arithmetic) |
| ch2's low rate (1.0 → 1.25 Hz) is a real increase caused by the user's actions | **INFERRED, weak** — there are no timestamps in the log, `seconds=` is a sleep deadline not a measured wall time, and 4 frames is too small a sample. Rate and content are confounded. |
| ch2's byte-8 `0x02` is a code/footer rather than a length | **INFERRED** — 0x02 is not a length (frame is 9), and it is the only invariant byte in the tail region |
| Meaning of `00 31`, `00 7c`, bytes 6–7, and `0x02` | **UNKNOWN** |

Verdict on the brief's question: **rate, not content.** The only content difference is a single 16-bit
field in 1 of 15 frames. That is not enough to call a correlation, and ch2 carries no other channel of
expression.

### Offline corroboration from `private/dumps/` (read-only, no certs touched)

`private/dumps/live-ftp-20261215/mnt/EFS_RO/opt/bin/iocecho.ipc` is a vendor diagnostic script:

```
open(0, /dev/ipc/ioc/ch2, RDWR)
write(0, 0, 1,  12, 00, 00, 00, 00, 00, 00, 00, 00)
read(0, 0, 1)
```

| Claim | Status |
|---|---|
| A vendor tool writes **9-byte** `12 00 …` frames to ch2, opened **RDWR** | **PROVEN** (script text in the dump) |
| ch2's message shape is therefore `id:u8, sub:u8, payload[7]` — fixed size, no length field, matching the 9-byte reads | **INFERRED** — the echo tool's write and our captured frames share the same `12 00` prefix and the same 9-byte size |
| The observed 1 Hz `12 00 00 31 00 7c …` stream is a **poll request** broadcast by the HMI, or a **device reply** | **UNKNOWN** — the two are indistinguishable from the bytes alone |
| ch2 is bidirectional / at minimum writable by a userland client | **PROVEN** (RDWR open in vendor script) |
| `starter.cfg` declares **7** ioc channels (`-c 7 -n ipc/ioc`) and mounts `ch2` and `ch5`; PCI vendor id `0x10EE` = Xilinx | **PROVEN** (config text) |

---

## 5. Could ch2 or ch5 be the HMI→device (outbound) direction?

| Evidence | Points to | Status |
|---|---|---|
| ch5 is a fixed-rate 24.5 msg/s stream with a 1 ms stamp in every frame and zero response to input | **device → HMI** (periodic status broadcast) | **INFERRED** |
| ch5 emits 372 B/s regardless of user activity; a command channel would be near-silent when idle | **device → HMI** | **INFERRED** |
| ch5's cadences (10 Hz / 6.25 Hz / 1 Hz, one atomic pair) are publish-schedule numbers, not request/reply | **device → HMI** | **INFERRED** |
| ch2 is opened **RDWR** and written with a 9-byte `12 00 …` by a vendor tool | **bidirectional request channel**, so it *can* carry HMI→device | **PROVEN** writability; direction of the observed frames **UNKNOWN** |
| ch2's content is 6/9 bytes constant for 12 s and 1–1.25 Hz | looks like a periodic **poll or keepalive**, either direction | **UNKNOWN** |

**Best current reading:** ch5 = inbound telemetry (high confidence by structure); ch2 = a bidirectional
command/poll channel whose observed frames are one direction of a request/reply pair.

### What would settle it (ordered, cheapest first)

1. **Offline, no car:** grep the HMI/resource-manager binaries in `private/dumps/` for the string
   `/dev/ipc/ioc/ch5`, then disassemble the call site to recover the flags argument passed to `open()`.
   `O_RDONLY` vs `O_WRONLY`/`O_RDWR` decides direction without touching the vehicle.
2. **Offline, no car:** scan `/proc/<pid>/fd` style info already captured (`pidin`, `ls -l /proc/*/fd`)
   for which process holds ch5 and with what flags.
3. **On car, read-only:** single capture of `ch4` and `ch5` **in the same run**. If ch5's 16-bit tick
   (or the `0x01` u32 counter) appears, or scales, into ch4 payloads, they share a producer clock and
   ch5 is same-side inbound.
4. **On car, requires explicit go-ahead:** one non-destructive `write()` of a benign 9-byte frame to ch5
   from a scratch program, then watch ch4/ch5 for any change. This is a car action — escalate to the
   operator, do not run it from analysis.

---

## 6. Next steps

1. Resolve the channel-provenance caveat (§0) — confirm each file's true node before anything is built on the labels.
2. Grep the dumps for `/dev/ipc/ioc/ch5` open flags (fully offline; decides direction in one step).
3. Re-capture ch5 with a **per-read timestamp** and a longer window while a *single* deliberate action is
   performed, so a rate/structure anomaly can be aligned to wall time. Without timestamps in the log,
   event correlation is unprovable even if it exists.
4. Give ch2 a deliberate state-changing stimulus (something that must change a reported value) and diff
   the 9 bytes; that is the cheapest way to identify its payload fields.
