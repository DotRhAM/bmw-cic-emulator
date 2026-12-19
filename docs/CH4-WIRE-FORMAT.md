# CH4 wire format — derived from the `ipc-test` samples

**Date:** 2026-12-16 · **Status:** static analysis only (no car, no network)
**Sources:** the `ipc-test` dumps (`CE`, `CF`, `D0`, `D1`, `D2`, `D3` — one message each except `D1`,
which is two messages in one read), the author's soft-button example, the author's two `cicinput.c` search patterns
(`third_party/cicinput/cicinput.c:63,71`), and our own text captures (`private/captures/*.log`).
**Corroborating third source:** Harman's CHBIpcProtocol magic is `0xFADE`
(`third_party/PCM-Forge/research/IPC_PROTOCOL_REFERENCE.md:12`, `BAP_PROTOCOL_REFERENCE.md:112-120`).

**Label legend.** **PROVEN** = fits every sample/quoted string with no exception.
**INFERRED** = fits some, or fits all only under one stated assumption. **UNKNOWN** = no evidence.

**Validation artefact:** `$TMPDIR/opencode/ch4parse_test.py` (scratch, 6.3 KB) implements the spec in §6 and
parses all nine quoted messages plus a resync and a split-read case — output `ALL CHECKS PASS`.

---

## 0. The layout in one line

```
[seq][cnt] L 00 00 | srcFBlock srcInst | FktID(BE16) | FBlock | 00 plen 00 FF | payload(plen) | FA DE
```

12-byte body header · optional 2-byte prologue `[seq][cnt]` **only on the first message of a read** ·
`L == plen + 11` always · message total = `12 (or 14) + plen + 2`.

---

## 1. Field table

The `Off` column is the absolute offset **when the `[seq][cnt]` prologue is present** (the normal
case: first message of a read); the number in parentheses is the body-relative offset used when the
prologue is absent. `seq`/`cnt` exist only in the prologue form.

| Off | Width | Endian | Field | Value seen | Fixed / variable | Label |
|---|---|---|---|---|---|---|
| 0 | 1 | — | **seq** — read/message sequence counter | `CE CF D0 D1 D2 D3` (consecutive) | variable, wraps `FF`→`00` | **PROVEN** present + consecutive; **UNKNOWN** per-read vs per-message |
| 1 | 1 | — | **cnt** — messages in this read | `01`, `02` (02 only in `D1`, the only read with 2 messages) | variable | **PROVEN** that 02 ⇒ 2 messages; **INFERRED** that it is a message count |
| 2 (0) | 1 | — | **L** — length = `plen + 11` (= total − 5 with prologue, total − 3 without) | `0F 13 0C 0E 0D 0D 13 12` | variable | **PROVEN** for all 9 quoted messages |
| 3 (1),4 (2) | 2 | — | **`00 00`** — constant in all 9 quoted messages | `00 00` | fixed | **PROVEN** constant; **UNKNOWN** meaning (reserved / implicit "to HMI") |
| 5 (3) | 1 | — | **src FBlockID** | `E5`, `05`, `C0`, `15` | variable | **PROVEN** (matches our text's `[E5:01]`, `[05:00]`, `[C0:03]`) |
| 6 (4) | 1 | — | **src InstID** | `01 00 03 02 0C` | variable | **PROVEN** |
| 7 (5),8 (6) | 2 | **big** | **FktID**, 12-bit value in 16 bits (high nibble always 0) | `0C10 0C20 0C27 0220 0221 0621 0401 0C02 021F` | variable | **PROVEN** (see §4 — 3 exact matches, no 4-digit FktID in 3 000+ capture lines) |
| 9 (7) | 1 | — | **FBlockID** | `0C` in all 9 quoted messages | constant here, variable in principle | **PROVEN** (this is the `0xC` column of our text) |
| 10 (8) | 1 | — | `00` | `00` | fixed | **PROVEN** constant |
| 11 (9) | 1 | — | **plen** — payload length in bytes | `04 08 01 03 08 02 02 08 07` | variable, 0 allowed (`0xC10` plen 0 exists in our logs) | **PROVEN** |
| 12 (10) | 1 | — | `00` | `00` | fixed | **PROVEN** constant |
| 13 (11) | 1 | — | **`FF`** — header/payload delimiter | `FF` | fixed | **PROVEN** — always immediately before the payload |
| 14 (12) … 13+plen (…) | plen | — | **payload** | family-specific | variable | **PROVEN** |
| 14+plen (12+plen) | 2 | — | **`FA DE`** — message terminator | `FA DE` | fixed | **PROVEN** — always the last 2 bytes of the message |

Notes that are load-bearing:

- **The FktID is big-endian at 7–8, not little-endian.** The prompt's `20 0C = 0x0C20` reading is
  refuted by our own capture lines (§4). `CF`'s bytes `02 20 0C` decode to **FktID `0x220`, FBlock
  `0x0C`**, and `[05:00=>HMI …] 0x220 0xC - (0008) 00 00 01 01 00 00 01 00` is literally in our
  log. Under the little-endian reading that line could not exist (it would have to read `0xC20` with
  FBlock `0x02`).
- **`L` is redundant** — it is a pure function of `plen`. That redundancy is the parser's best
  checksum (§6).
- **Byte 1 is not always `01`.** `D1` has `02` and carries two messages — the second byte is a count,
  not a constant.

---

## 2. Length arithmetic

Author's byte counts: `17, 20, 24, 24, 41, 18, 18, 24`. Every count that corresponds to a frame is
reproduced exactly (the list has one extra `24` — see §5.7).

| Sample | prologue | L (body 0) | plen (body 9) | header | payload | `FA DE` | **total** | author says | `L + 5` | `16 + plen` |
|---|---|---|---|---|---|---|---|---|---|---|
| `CE` | yes | `0F`=15 | 4 | 14 | 4 | 2 | **20** | 20 | 20 ✓ | 20 ✓ |
| `CF` | yes | `13`=19 | 8 | 14 | 8 | 2 | **24** | 24 | 24 ✓ | 24 ✓ |
| `D0` | yes | `0C`=12 | 1 | 14 | 1 | 2 | **17** | 17 | 17 ✓ | 17 ✓ |
| `D1` msg1 | yes | `0E`=14 | 3 | 14 | 3 | 2 | **19** | 41 (both) | 19 ✓ | 19 ✓ |
| `D1` msg2 | **no** | `13`=19 | 8 | 12 | 8 | 2 | **22** | (in the 41) | — | 22 = `12+8+2` ✓ |
| `D2` | yes | `0D`=13 | 2 | 14 | 2 | 2 | **18** | 18 | 18 ✓ | 18 ✓ |
| `D3` | yes | `0D`=13 | 2 | 14 | 2 | 2 | **18** | 18 | 18 ✓ | 18 ✓ |
| soft-button | yes | `13`=19 | 8 | 14 | 8 | 2 | **24** | 24 | 24 ✓ | 24 ✓ |
| `E5` 0xC10 (pattern) | unverified | `12`=18 | 7 | 12 | 7 | 2 | **21 or 23** | — | 21 = `12+7+2`; 23 = `14+7+2` |

Three worked examples as required:

1. **`D0`** — 17 bytes total, `L = 0x0C = 12`, so `12 + 5 = 17` ✓ and `plen = 1` at offset 11 with
   payload `20` at offset 14 and `FA DE` at 15–16 ✓. The author's `17` is exactly `L + 5`.
2. **`CF`** — 24 bytes, `L = 0x13 = 19 = plen(8) + 11`, header 14, payload 8, trailer 2 →
   `14 + 8 + 2 = 24 = L + 5` ✓.
3. **soft buttons** — 24 bytes, `L = 0x13 = 19`, `plen = 8` at offset 11, the 8 button-state bytes
   at 14–21, `FA DE` at 22–23 ✓. `19 = 8 + 11`.

**`D1` proves where a message ends.** `D1` is 41 bytes and holds two messages:

```
off 0  D1 02 0E 00 00 05 00 02 1F 0C 00 03 00 FF 0A 05 0D FA DE   (19 bytes)
off 19 13 00 00 05 00 02 20 0C 00 08 00 FF 00 00 01 01 00 00 00 00 FA DE   (22 bytes)
```

- msg1's `L = 0x0E = 14` → msg1 = `14 + 5 = 19` bytes, and indeed `FA DE` sits at 17–18.
- Byte 19 (`0x13`) is therefore the next message's first byte, and it is **not** `0xD2` (the next
  sequence number) — it is `0x13`, which for that frame is `L = plen(8) + 11 = 19` ✓. So the second
  message has **no `[seq][cnt]` prologue**; its body header starts at 19 and is 12 bytes,
  `12 + 8 + 2 = 22` ✓.
- `FA DE` is a **terminator, not a header**: byte 19 after `FA DE` is `0x13`, a length byte, not a
  second `FA DE`. If `FA DE` were the telegram *magic header* (as the PCM notes phrase it), every
  message after the first would begin with it. It does not. **PROVEN trailer.**
- The author's `cnt = 02` in msg1 is consistent with the read carrying 2 messages, and his `41` is
  `19 + 22`.

**The relation is exact and universal:** `L = plen + 11`, `total = 12 + plen + 2 + (2 if prologue)`.
Note the consequence: **`L` cannot tell you whether the prologue is present** (it cancels out). Only
`cnt` (byte 1, `01`/`02`) distinguishes the two forms — see §6.1.

---

## 3. Mapping our text form onto their bytes

Our text line, verbatim from `private/captures/dir-press.log`:

```
[E5:01=>HMI 0:27:41.965] 0xC10 0xC - (0007) 01 1D C4 80 01 1E 00
```

Reconstructed on the wire. Offsets here are **body-relative**: if this frame also carried a
`[seq][cnt]` prologue it would sit *before* byte 0 and nothing below would move (U6 — the author's
search pattern starts at `L`, so it cannot tell us whether a prologue preceded it):

| body off | bytes | text field | note |
|---|---|---|---|
| 0 | `12` = 18 = 7+11 | — | **our text drops `L`** |
| 1–2 | `00 00` | — | dropped |
| 3–4 | `E5 01` | **`E5:01`** | source address, byte-for-byte ✓ |
| 5–6 | `0C 10` | **`0xC10`** | FktID BE16 ✓ |
| 7 | `0C` | **`0xC`** | FBlockID — a real wire byte, not derived ✓ |
| 8 | `00` | — | dropped |
| 9 | `07` | **`(0007)`** | plen, printed in **decimal** by the trace tool ✓ |
| 10–11 | `00 FF` | — | dropped |
| 12–18 | `01 1D C4 80 01 1E 00` | **payload, 7 bytes** | 1:1, no change ✓ |
| 19–20 | `FA DE` | — | dropped |
| (before 0) | `seq cnt` | — | **our text drops both**, if present |

Same mapping for `E5:01 0xC20` (from `private/captures/dir-seq.log`):

```
[E5:01=>HMI 0:32:31.589] 0xC20 0xC - (0007) 01 1D F9 01 01 1D 01
```

| body off | value | text |
|---|---|---|
| 3–4 | `E5 01` | `E5:01` |
| 5–6 | `0C 20` | `0xC20` |
| 7 | `0C` | `0xC` |
| 9 | `07` | `(0007)` |
| 12–18 | `01 1D F9 01 01 1D 01` | payload verbatim |

The author's own `cicinput.c` direction pattern (`p[9]` = `CIC_UP`) is the raw-byte proof of the same
neighbourhood, and it agrees byte for byte (mask wildcards at payload 2–3 only):

```
12 00 00 E5 01 0C 20 0C 00 07 00 FF 01 1D ?? ?? 01 1D 01
L  ---- src  FktID FBlk  plen  FF  |------ payload --------|
```

and his hard-key variant (`p[1]` = `CIC_MENU_BTN`) shows the third payload shape, `… 00 00 <key>`:

```
12 00 00 E5 01 0C 20 0C 00 07 00 FF 01 1D ?? ?? 00 00 01
                                                     ^^ pad/knob family marker is 1D/1E,
                                                        hard keys put key code here
```

**What our text form drops or normalises (explicitly):**

1. **`seq` and `cnt`** — never shown. Our text therefore cannot answer "how many messages came in
   one read"; only a raw reader can.
2. **`L`** — never shown (it is redundant with `(000N)` anyway).
3. **`00 00`, `00`, `00`, `FF`** constants and the **`FA DE`** trailer — stripped; our text is
   payload-oriented, not wire-faithful.
4. **FBlock is a real wire byte**, not synthesised: it is offset 9. Our earlier note that "`0xC10`
   and `0xC20` are both FBlock `0xC`" is consistent because offset 9 is `0C` in every sample.
5. **Direction/destination** — our text prints `=>HMI`, but the wire has **no destination field** in
   these frames (offsets 3–4 are constant `00 00`; every one of the 3 000+ traced frames is
   `=>HMI`). The trace port view is already filtered to HMI.
6. **Timestamp** — local to the trace tool, not on the wire.
7. **Payload bytes are byte-identical** — our text payloads (7 bytes for `0xC10`/`0xC20`) are exactly
   wire offsets 14… anyone can verify a frame by comparing these directly.

---

## 4. Proof that the two forms describe the same frames

Four of the raw samples decode to lines that already exist in **our** capture file
`private/captures/cic7331-active.log`, matching on **source, FktID, FBlock, plen and every payload byte** —
and they land in the same order as our log's burst (lines 2, 3, 4, 6):

| raw sample | decodes to | our existing line |
|---|---|---|
| `D2` | `05:00  0x221  0xC  plen 2  00 00` | `[05:00=>HMI 1:02:41.086] 0x221 0xC - (0002) 00 00` |
| `D3` | `05:00  0x621  0xC  plen 2  00 00` | `[05:00=>HMI 1:02:41.093] 0x621 0xC - (0002) 00 00` |
| `CF` | `05:00  0x220  0xC  plen 8  00 00 01 01 00 00 01 00` | `[05:00=>HMI 1:02:41.489] 0x220 0xC - (0008) 00 00 01 01 00 00 01 00` |
| `D0` | `C0:03  0xC27  0xC  plen 1  20` | `[C0:03=>HMI 1:02:41.624] 0xC27 0xC - (0001) 20` |

`D2` and `D3` are also the decisive test of the FktID endianness: they are identical except one byte
(`02` vs `06` at offset 7) and decode to **two different FktIDs** (`0x221`, `0x621`) — and both of
those exact lines are in our log. A little-endian reading would make them the same FktID (`0xC21`)
and push the difference into an unexplained "flag" byte, which is strictly worse.

Independently, the `0xC10` pattern decodes to `E5:01 / 0xC10 / FBlock 0xC / plen 7` and its payload
shape `01 1D … 1E 00` is exactly the `E5:01` family in our captures (393 lines, 79 of them `0xC10` at
plen 7).

---

## 5. Mismatches, corrections, and still unknown

**Mismatches in the supplied description (all resolved):**

1. **`FA DA` vs `FA DE`.** The prose say `FA DA`; every quoted string (9 messages) and our own notes say
   `FA DE`. Harman's CHBIpcProtocol magic is `0xFADE` (PCM-Forge references). **Verdict: `FA DE`;
   the `FA DA` in the prose is a typo. PROVEN.**
2. **"first byte is message sequence number"** — true only for the **first** message of a read.
   `D1`'s second message has no `seq` byte (`0x13` there is `L`, proven by `0x13 = 8+11` and by the
   fact that the next sequence value would be `0xD2`, not `0x13`). **CORRECTED: `[seq][cnt]` is an
   optional prologue.** Whether `seq` counts reads or messages is **UNKNOWN** (both fit).
3. **"`FF` separates header from payload"** — correct, and stronger than stated: `FF` is always the
   last byte of the 12-byte body header (absolute offset 13 with a prologue, 11 without), always
   preceded by `00` and by `plen`. **PROVEN.**
4. **"payload length is carried in the header"** — there are **two** length-ish fields: `plen`
   (body offset 9) and `L` (body offset 0). Only `plen` is needed; `L = plen + 11`. **PROVEN.**
5. **`0x0C10` / `0x0C0C` / `0x0C1F` / `0x0C21` / `0x0C27` are not a single family of "`0x0Cxx`"** —
   they are 16-bit big-endian FktIDs `0xC10`, `0xC1F`, `0xC21`, `0xC27`. Frames whose source is
   `05:00` carry neighbouring values (`0x220`, `0x221`, `0x621`), with an 8-byte bitmap payload
   instead of the 5-byte `KK 00 00 00 DD` form — **INFERRED** as the same pad traffic seen at a
   different hop, not proven. `0x0C0C` does **not** occur in any sample; the `0C 0C` in the
   soft-button string is `FktID = 0C 02` followed by `FBlock = 0C`, i.e. FktID `0xC02`.
6. **`D0`'s "short form" implies no optional field.** `D0` is a clean 17-byte message:
   `seq=D0, cnt=01, L=0x0C(=1+11), 00 00, src=C0:03, FktID=0x0C27, FBlock=0C, 00, plen=01, 00, FF,
   payload=20, FA DE`. Nothing is missing except the fact that its payload is one byte.
   **The "short" form that does exist is the missing `[seq][cnt]` prologue**, not an optional header
   field.
7. **Author's byte-count list has 8 numbers for 7 frames**, and `0xC10`/`0xC20` frames are **23**
   bytes, not 24. The 7 numbers that map to frames are all exact.

**Still UNKNOWN (do not invent a meaning for these):**

| # | Item | Why it cannot be settled statically |
|---|---|---|
| U1 | Meaning of offsets 3–4 (`00 00`) | constant in all 9 quoted messages; cannot be a destination because every traced frame is `=>HMI` while sources vary |
| U2 | `cnt` semantics: messages-in-read vs fragments vs something else | only one sample has `02`, and it happens to be the only 2-message read |
| U3 | `seq` counts reads or messages; whether it is global per channel | `D1`'s msg2 has no `seq` at all, so per-message and per-read are indistinguishable |
| U4 | Whether `L` is an 8-bit field at 2, or a 16-bit LE field at 2–3 | byte 3 is `00` in every sample |
| U5 | `L` behaviour for large `plen` (our logs have `plen 62`) | no raw sample with `plen > 8`; if the relation breaks, fall back to the scan in §6 |
| U6 | Why `E5:01` frames appear without a prologue in the author's patterns | a search pattern need not begin at the message boundary, so the pattern alone does not tell us whether those frames carried a prologue |
| U7 | Payload semantics of `0xC01`, `0xC02` (soft buttons), `0xC1F`, `0xC21`, `0xC27`, `0x401`, `0x220` (8-byte) | only the button-state bytes and the `0xC10`/`0xC20` families are understood |
| U8 | Whether `plen = 0` messages carry no payload bytes at all | our logs contain them (`0xC10 (0000)`), but no raw sample does |
| U9 | Whether a message can be split across two `read()` returns | `ipc-test`'s `read(0,0,-1)` gives no evidence; the reader must assume **yes** (see §6) |
| U10 | Source `15:0C` (soft buttons) and `15:02` (`CE`) — instance `0C` is higher than any instance in our traces (`00…0F`) | one sample each; not contradictory, just unverified |

---

## 6. Parser specification

### 6.1 Validation predicate (all four must hold before accepting a message)

> **Superseded 2026-12-16 — read the "Parser corrected (2026-12-16)" note at the end of this
> document instead.** Clauses 1 and 3 below are *wrong*: `body[1..2]` and `body[10..11]` (and
> `body[8]`) are family-specific, not constant, and requiring them rejects every real input frame.

For a candidate start at `b[0]`, with `base = 2` (prologue) or `0` (no prologue):

1. `b[base+1] == 0x00 && b[base+2] == 0x00`   — the reserved pair
2. `b[base+9] == plen` and `b[base] == (plen + 11) & 0xFF`
3. `b[base+8] == 0x00 && b[base+10] == 0x00 && b[base+11] == 0xFF`
4. `b[base+12+plen] == 0xFA && b[base+13+plen] == 0xDE`

plus, if `base == 2`: `b[1] ∈ {1, 2}` (and `b[1] != 0`), which is what distinguishes the two forms.
Total consumed = `base + 14 + plen`. Optional secondary check: `FktID = (b[base+5]<<8)|b[base+6]` must
be `<= 0xFFF` (true of every FktID in 3 000+ capture lines).

Expected false-accept rate: the four constraints plus a 16-bit trailer are ≥ 48 bits of structure
before `plen` even matches, so random-byte acceptance is ~2⁻⁴⁰. `L == plen + 11` alone (one 8-bit
equation) would be 1/256; do not rely on it alone.

### 6.2 Algorithm

```
buf = bytearray()                       # carry across read() calls
loop:
    buf += read(fd, 4096)               # may return 1 message or several
    while buf:
        m = try_msg(buf)                # §6.1, base=2 first, then base=0
        if m:
            emit(m);  del buf[:m.total]
            continue
        if len(buf) < MIN_MSG:  break    # MIN_MSG = 14 (12+0+2); 16 if you insist on prologue
        # resynchronise: drop ONE byte, retry (never drop a whole message)
        stat.resync += 1;  del buf[:1]
```

- **Two messages in one read:** never size a message from the `read()` return value. `D1` is the
  proof: 41 bytes = 19 + 22. Loop and consume; do not assume one read = one message.
- **Resync:** single-byte advance with the full predicate. Optionally jump to
  `next occurrence of FA DE` and resume after it — that is the cheapest recovery, because `FA DE`
  only ever terminates a message (proven in §2). Do **not** resync by searching for `FF`, which is
  a common value inside payloads.
- **Straddling:** keep the unconsumed tail in `buf`; a message may span reads (U9). Never discard a
  partial tail — the test script shows a 10/14-byte split of `CF` yields 0 messages from the tail
  alone.
- **Form selection:** try `base=2` only when `b[1] ∈ {1,2}`, otherwise try `base=0`. The two forms
  cannot collide, because the prologue form requires `b[1] != 0` while the no-prologue form requires
  `b[base+1] == 0` at the very same offset.
- **Sanity counters to log for the first live run:** messages/sec, resync events, `cnt` histogram,
  `plen` histogram, `L == plen+11` failures, and the `seq` delta between consecutive first-in-read
  messages (should be `+1 mod 256`).

### 6.3 Reader loop for input events (what to do with a decoded message)

For input purposes only these matter, and the payload is passed through untouched:

| FktID | FBlock | plen | payload | meaning |
|---|---|---|---|---|
| `0xC10` | `0xC` | 7 | `01 1D <cnt> <posHi> <posLo> 1E 00` | knob rotation, 16-bit BE position |
| `0xC20` | `0xC` | 7 | `01 1D <cnt> X 00 1D 01` | pad direction, `X` = `01` up `02` right `04` down `08` left `00` centred |
| `0xC20` | `0xC` | 7 | `01 1D <cnt> 01\|00 00 1E 01` | knob press (`1E` replaces the `1D` marker) |
| `0xC20` | `0xC` | 7 | `01 1D <cnt> ?? 00 00 <key>` | hard key, `<key>` `01` MENU `02` BACK `04` OPTION `08` RADIO `10` MEDIA `20` NAV `40` TEL |
| `0xC02` | `0xC` | 8 | 8 × {`00`,`01`,`02`} | soft buttons 1–8: released / touch-sensor / pressed |
| `0xC20` | `0xC` | 5 | `KK 00 00 00 DD` | pad hardware report, `KK` 8 push … 12 right, `DD` 01 down / 00 up |

Dedupe ±10 ms is still required (every physical event appears ~3×) and is independent of framing.

---

## 7. Is it safe to implement against now?

**Yes for framing, with one cheap live confirmation.** The structure is over-determined: all 9 quoted
messages satisfy `L = plen+11`, `00 00` at body offsets 1–2, `00 plen 00 FF` at body offsets 8–11,
`FA DE` at the very end, and 4 of them reproduce lines already in our log byte for byte. The only field whose behaviour is
extrapolated is `L` for `plen > 8` (U5) — and if it misbehaves, the parser's other three invariants
plus the `FA DE` terminator still frame every message, so a wrong guess cannot corrupt the stream.

**The one live check to run first:** open `ch4`, read for a few seconds, and print `L`, `plen` and
`total` for messages with `plen > 8` (our `0xC10` plen 62 and `0xC22` plen 16 frames are the
targets). If `L == plen + 11` holds there too, the model is complete. If not, keep the parser and
record what `L` actually is.

---

## Coverage gap: the families we actually parse

**Scope.** Every raw sample used above decodes to `0x220`, `0x221`, `0x621` or `0xC27` — **none of
them is a family we parse.** The three families that matter are `0xC20` (pad/knob/hard key),
`0xC10` (knob rotation) and the soft-button family. This section closes that gap from three
sources: the model in §0–§2, the **fourteen literal byte patterns** `p[0]`–`p[13]` in
`third_party/cicinput/cicinput.c:62-174` (raw wire bytes from a working implementation), and
`private/captures/*.log` (5 398 parsed lines, 9 files). All figures below were re-derived from the logs, not
carried over.

### 8.1 The header the model predicts, byte for byte (task 1)

`plen = 7` ⇒ `L = 7 + 11 = 18 = 0x12`. Source is `E5:01` in every `0xC20`/`0xC10` plen-7 line we
have (287 and 79 lines respectively), so that is what the source bytes are filled in with.

**`0xC20`, plen 7 — body header (12 bytes), and the full 23-byte message with the prologue:**

| body off | abs off (with prologue) | byte | field |
|---|---|---|---|
| — | 0 | `ss` | `seq` (row variable; only on the first message of a read) |
| — | 1 | `cc` | `cnt` (`01`/`02`) |
| 0 | 2 | `12` | **L = 18 = plen + 11** |
| 1 | 3 | `00` | reserved |
| 2 | 4 | `00` | reserved |
| 3 | 5 | `E5` | src FBlockID |
| 4 | 6 | `01` | src InstID |
| 5 | 7 | `0C` | **FktID high byte** |
| 6 | 8 | `20` | **FktID low byte** → FktID `0xC20` |
| 7 | 9 | `0C` | **FBlockID `0xC`** |
| 8 | 10 | `00` | fixed |
| 9 | 11 | `07` | **plen = 7** |
| 10 | 12 | `00` | fixed |
| 11 | 13 | `FF` | header/payload delimiter |
| 12…18 | 14…20 | payload | `01 1D …` |
| 19–20 | 21–22 | `FA DE` | terminator |

```
with prologue : ss cc 12 00 00 E5 01 0C 20 0C 00 07 00 FF  01 1D ?? ?? ?? ?? ??  FA DE   (23 B)
no prologue   :     12 00 00 E5 01 0C 20 0C 00 07 00 FF  01 1D ?? ?? ?? ?? ??  FA DE   (21 B)
```

**`0xC10`, plen 7** is the same 12 bytes with **one byte changed**: body offset 6 is `10` instead of
`20` ⇒ `0C 10` = `0xC10`.

```
with prologue : ss cc 12 00 00 E5 01 0C 10 0C 00 07 00 FF  01 1D ?? ?? ?? ?? ??  FA DE
```

**Diff against the `0x220`-family header.** `CF` (src `05:00`, `0x220`, plen 8, no prologue) is
`13 00 00 05 00 02 20 0C 00 08 00 FF`. Body-relative comparison:

| body off | field | `0x220` (plen 8) | `0xC20` (plen 7) | differs | why |
|---|---|---|---|---|---|
| 0 | L | `13` | `12` | yes | plen differs (18 vs 19), not a family byte |
| 1–2 | `00 00` | `00 00` | `00 00` | **no** | — |
| 3 | src FBlock | `05` | `E5` | yes | source, not family |
| 4 | src Inst | `00` | `01` | yes | source, not family |
| 5 | FktID-hi | `02` | `0C` | **YES — the only family-critical byte** | `0x02` vs `0x0C` |
| 6 | FktID-lo | `20` | `20` | **no** | same `0x20` |
| 7 | FBlockID | `0C` | `0C` | **no** | both FBlock `0xC` |
| 8 | fixed | `00` | `00` | no | — |
| 9 | plen | `08` | `07` | yes | plen differs |
| 10–11 | `00 FF` | `00 FF` | `00 FF` | **no** | — |

So, stated precisely: **`0x220` → `0xC20` is a single structural byte, body offset 5 (`0x02` →
`0x0C`)**. Four bytes differ in total, and only one of them is family-bearing; the other three are
the source pair (offsets 3–4) and the two length-driven bytes (0, 9). **`0xC20` → `0xC10` is a
single byte, body offset 6** (`0x20` → `0x10`). **FBlock is not derived from the FktID** — it is its
own wire byte at body offset 7 and is `0x0C` in every family here, which is exactly why `0x220` and
`0xC20` both print `0xC` in the trace. **PROVEN** (this is a pure re-reading of the model's field
table plus the fourteen patterns below).

**Corroboration of `L = plen + 11` at plen 7 from raw bytes.** `cicinput.c` embeds the header
literally, and it is byte-identical to the prediction above. `p[0]` (`CIC_ROTATE`) opens with

```
12 00 00 E5 01 0C 10 0C 00 07 00 FF   → L=0x12=18=7+11, FktID 0x0C10, FBlock 0x0C, plen 07
```

and **`p[1]` … `p[13]` all open with the same eleven bytes for `0xC20`** —

```
12 00 00 E5 01 0C 20 0C 00 07 00 FF   → L=0x12=18=7+11, FktID 0x0C20, FBlock 0x0C, plen 07
```

That is **fourteen independent literal copies** of the predicted plen-7 header (one `0xC10`,
thirteen `0xC20`) from a working implementation. **`L = plen + 11` at plen 7 is therefore PROVEN for
both families** — but from the author's quoted bytes, never from a dump we made (§8.4).

Note the patterns begin with the `L` byte, i.e. they start at **body offset 0**, so they carry no
evidence either way about the `[seq][cnt]` prologue. This is exactly U6 and it stays **UNKNOWN**:
whether the `E5:01` frames we parse are prologue-less (21 B) or prologue-prefixed (23 B) is still
undecided, and both must be accepted by `try_msg()` (§6.1 handles it).

### 8.2 The soft-button sample (task 2)

```
16 01 13 00 00 15 0C 0C 02 0C 00 08 00 FF | 00 00 00 00 00 00 00 00 | FA DE
```

24 bytes, and it fits the layout **exactly** — `L = 0x13 = 19 = 8 + 11` ✓, `plen = 08` at body
offset 9 ✓, `00` / `FF` at body 8 / 10–11 ✓, payload at 14–21 ✓, `FA DE` at 22–23 ✓.

| off | 0 | 1 | 2 | 3–4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14–21 | 22–23 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| byte | `16` | `01` | `13` | `00 00` | `15` | `0C` | `0C` | `02` | `0C` | `00` | `08` | `00` | `FF` | 8 × `00` | `FA DE` |
| field | seq | cnt | L=19 | reserved | srcFBlk `15` | srcInst `0C` | FktID-hi | FktID-lo | FBlock `0C` | fixed | plen 8 | fixed | delim | payload | end |

Two findings, both corrections rather than bends of the model:

1. **The FktID is `0xC02`, not `0xC0C`, and the "`0C 0C`" in the author's pattern is not a FktID.**
   FktID is the **two bytes at frame offsets 7–8 = `0C 02`**. The `0C 0C` substring in his pattern
   sits at offsets **6–7** = src InstID (`0C`) + FktID-high (`0C`) — adjacent bytes from two
   different fields. Reading it as a `0xC0C` FktID shifts every subsequent field by one and is the
   exact "straddling differently" trap. **PROVEN**, two independent ways:
   `grep -a -c "0xC0C" private/captures/*.log` = **0 in all nine files**, while `0xC02` appears **88
   times** — and the model's own §5.5 already reached this conclusion from the same string.
2. **His stated pattern is 13 bytes and starts at offset 1, not 0.** The pattern
   `01 13 00 00 15 0C 0C 02 0C 00 08 00 FF` spans frame offsets **1–13**; the byte `16` (the `seq`
   prologue byte) at offset 0 is the only byte outside it. That is one omitted byte at the front —
   correct behaviour for a search pattern that is not anchored to the message boundary (same as
   `p[0]`, which starts at `L`), but it means the pattern alone cannot prove whether this frame
   carried a prologue.

His other claim — "the 8 bytes after `FF` are per-button statuses" — is right, and under the model
those 8 bytes are precisely `payload[0..7]` with `plen = 8`, followed by `FA DE`. Every one of them
is `00` in his sample, so his sample documents only the "all released" case.

**Coverage warning (matters for implementation):** our captures contain **no soft-button payload**.
The 88 `0xC02` lines are a different message class entirely — 36 × `plen 1` payload `41` from
`82:00`/FBlock `0x0F`, 49 × `plen 1152…1296` blobs from `40:01`, 2 × `plen 3`, plus a single `plen 8`
line whose payload is `FF FE FF FE …`, not statuses. So soft-button semantics (`00`/`01`/`02`) rest
on **one** 24-byte sample, all-released. `01` and `02` are **UNKNOWN** — we have never seen either.

### 8.3 What `D0` decodes to, and whether that family is in our logs (task 3)

```
D0 | 01 | 0C 00 00 | C0 03 | 0C 27 | 0C | 00 01 00 FF | 20 | FA DE
seq  cnt   L=12=1+11  src    FktID   FBlk        plen=1   payload
```

**FktID = `0x0C27`, FBlock = `0x0C`** (17 bytes total, `L = 0x0C = 12 = 1 + 11` ✓).

`grep -a -c "0xC27" private/captures/*.log`:

| file | hits |
|---|---|
| `cic7331-active.log` | **43** |
| `cic7331-idle.log` | **90** |
| `cic7331-km.log` | **34** |
| `cic7331-run.log` | **58** |
| `cic7331-seq.log` | **66** |
| `dir-press.log` | 0 |
| `dir-seq.log` | 0 |
| `knob-filtered.log` | 0 |
| `knob-rot.log` | 0 |
| **total** | **291** |

So `0xC27` is **not** a family we never captured — it is one of the *better* represented ones, and
all 291 hits are the same shape: src `C0:03`, FBlock `0xC`, plen 1 (payload `20` ×287, `A0` ×4). The
decoded line exists verbatim in the log at `private/captures/cic7331-active.log:6`:
`[C0:03=>HMI 1:02:41.624] 0xC27 0xC - (0001) 20` — matching §4. **PROVEN.**

The qualifier is *where* it appears: zero hits in the four input-traffic files (`dir-*`, `knob-*`).
`0xC27` is status/notify traffic from `C0:03`, never input. That is consistent with it being the
"short form" sample rather than a key event, and it means we still have **no** raw sample of any
frame our input handler must act on.

### 8.4 Can our text logs confirm `L = plen + 11` at plen 7? (task 4)

**No — explicitly, and for the whole header, not just `L`.** Our text prints exactly five things:
source, FktID, FBlock, `plen` (decimal) and payload. It **drops** `seq`, `cnt`, `L`, all three `00`
header constants, the `FF` delimiter and the `FA DE` trailer (§3). Therefore **no line in
`private/captures/*.log` constrains any header byte**, and the plen-7 invariant is confirmed only by the
author's quoted byte strings in §8.1. Restated as a hard limit: *the text captures can validate the
model's field **values** (source, FktID, FBlock, plen, payload) and nothing about its **framing**.*

**What a live capture must log to confirm it** — `ipc-test` style, undecoded, one line per `read()`:

1. The **raw hex of every byte returned by `read()`**, in order, with no field parsing and no byte
   dropped — including the `[seq][cnt]` prefix if present.
2. The **return value of each `read()`** and a monotone timestamp, so a `FA DE` split across reads is
   visible (still U9).
3. Total bytes consumed and message count per read (so U2/U3 get `cnt` evidence, not a guess).
4. Trigger one knob tick (`0xC10` plen 7), one pad press (`0xC20` plen 7) and one soft button.
   From those lines, read off: `L` at body 0, `plen` at body 9, `00`/`FF` at body 8/10–11, the
   prologue's presence, and `FA DE` at the end. That single dump per family settles plen 7, U6 and
   the trailer for the families we act on.
5. Also grab one `plen 0` (`0xC10` from `EB:01`, 35 lines), one `plen 62`, and one of the
   `plen > 255` blobs (§8.6b) — the model's own U5.

### 8.5 Is the framing safe to implement for `0xC20` / `0xC10` now? (task 5)

**Yes — for `0xC20` and `0xC10`, not only for `0x220`.** Stated plainly, three reasons:

1. **The framing predicate is family-blind.** The §6.1 checks are `b[base+1..2] == 00 00`,
   `b[base] == plen + 11`, `b[base+8] == 00`, `b[base+10] == 00`, `b[base+11] == FF`, and
   `FA DE` at `base+12+plen`. **Not one of them reads the FktID or the FBlock.** Nothing in the
   framing layer can be family-specific, so the framing that is proven for `0x220` is valid for
   `0xC20`/`0xC10` by construction; the family only shows up at body offset 5, which the framer
   never inspects.
2. **The plen-7 header is byte-exact in raw bytes** — fourteen literal copies in `cicinput.c` (§8.1),
   including `L = 0x12 = 18 = 7 + 11`.
3. **The trailer is proven across families** — `FA DE` terminates all 9 raw messages, which come
   from four different sources (`CE`/`CF`/`D0`–`D3`/soft-button), so it is not a `05:00`-specific
   quirk.

What is *not* safe, and must not be confused with framing: the **payload semantics** of the
soft-button family (§8.2 — `01`/`02` never observed), the prologue question (U6, harmless: §6.1
tries both forms), and `plen > 244` (§8.6b).

### 8.6 Corrections found while closing this gap

**(a) §3's "every one of the 3 000+ traced frames is `=>HMI`" is false. PROVEN.**
**1 526 of 5 398** parsed lines are outbound `[HMI=>xx:yy …]`, e.g.
`[HMI=>05:00] 0xCA0 0x1 - (0000)`, `[HMI=>CA:00] 0x247 0xC - (0004) 00 01 F0 7A`. 285 of the
outbound lines carry `0xC20` plen 5 (the `KK 00 00 00 DD` pad report is echoed back). Framing is
unaffected — direction is just the **source** field (body offsets 3–4), which is what the model
already says — but **the event filter must select on source `E5`, not on "whatever the port
yields"**, or every key press will be delivered twice (once from `E5:01`, once echoed from HMI).

**(b) U5 is materially worse than §5 states. PROVEN counts, UNKNOWN cause.**
§5 says "our logs have `plen 62`". The real maximum is **`plen 1296`, with 49 lines above 255** —
every one of them FktID `0xC02`, FBlock `0xC`, src `40:01`, plen in 1152–1296. A single-byte `plen`
field (body offset 9) **cannot express** those values, and `L = plen + 11` exceeds 8 bits for
**plen > 244**. So either `plen`/`L` are wider than one byte, or the trace tool is printing several
concatenated protocol messages as one line. **UNKNOWN**, and *not* resolvable from text. Consequence
for the parser: keep `plen ≤ 244` as a validity gate in §6.1 (add it) and let the resync path take
anything else; it costs nothing for `0xC20`/`0xC10`, whose plens are 0/5/7/8/62.

**(c) The pad MASK is `payload[4]`, not `payload[3]` — §6.3's direction row is off by one. PROVEN.**
Over the 287 inbound `E5:01`/`0xC20`/plen-7 lines: `payload[3]` ∈ {`00`×142, `01`×143, `02`×2} and
**never** `04` or `08`, while `payload[4]` ∈ {`00`×211, `01`×19, `02`×22, `04`×15, `08`×20} — exactly
the advertised MASK set. `payload[3]` therefore cannot be the mask. The author's patterns settle it
outright: `p[9]`, `p[12]`, `p[10]`, `p[11]`, `p[13]` require `payload[4]` = `01`, `02`, `04`, `08`,
`00` respectively — up / right / down / left / centred, all at pattern index 16 = `payload[4]`, with
`payload[5] = 1D` — and `p[8]` (knob press) requires `payload[4] = 00` with `payload[5] = 1E`.
Corrected rows for §6.3:

| FktID | plen | payload | meaning |
|---|---|---|---|
| `0xC20` | 7 | `01 1D <cnt> <s> <MASK> 1D 01` | pad, MASK `01` up `02` right `04` down `08` left `00` centred |
| `0xC20` | 7 | `01 1D <cnt> <s> 00 1E 01` | knob press |
| `0xC20` | 7 | `01 1D <cnt> ?? 00 00 <key>` | hard key, key at `payload[6]` (unchanged, `payload[4..5] = 00 00`) |
| `0xC10` | 7 | `01 1D <cnt> <posHi> <posLo> 1E 00` | knob rotation (unchanged; `payload[3]` = `7F`/`80`, `payload[5] = 1E`) |

`<s>` ∈ {`00`,`01`,`02`} is a press state — **INFERRED**: it alternates `01`/`00` in ~150 ms pairs,
each press appearing once as `01` and once as `00`. **PROVEN** for the MASK index; **UNKNOWN** for
`<s>`'s meaning.

**Finally, a caveat that invalidates the "family = FktID" shortcut:** a family here is
`(FktID, source, plen)`, not FktID. `0xC10` occurs at plen 7 from `E5:01` (79 lines, knob), but also
at plen 0 from `EB:01` (35), plen 8 from `40:01` (6) and plen 62 from `54:00` (2) — only the plen-7
`E5:01` form is knob rotation. `0xC20` likewise has two shapes keyed on plen (5 = pad report from
`CF:01`, 7 = pad/knob/key from `E5:01`), and `0xC21` appears at plen 3, 7 and 182. **Keying any
dispatcher on the FktID alone will mis-route frames.** **PROVEN.**

---

### Parser corrected (2026-12-16)

**Supersedes §6.1 clauses 1 and 3.** Two body fields that §1 called "fixed `00 00`" and "fixed
`00 FF`" are **family-specific, not constant**. **PROVEN on hardware** (FINDINGS.md §0.5):

| body off | author's `0x220` sample | our `E5:01` `0xC10`/`0xC20` | other frames in the same capture |
|---|---|---|---|
| 1–2 | `00 00` | **`01 02`** | `01 01` (src `00:01`, `E0:00`), `01 04` (src `00:04`) |
| 10–11 | `00 FF` | **`06 00`** | `06 00` |

Evidence: the 12 s `ch4` capture in `tests/ch4/hex-knob-20261216.out` (177 frames, all
prologue-bearing) contains exactly two header flavours, and they move together — every `00 00`
frame carries `00 FF` (`41:01`, `6F:01`, `D6:01`, `F1:02`, `FA:01`), every `01 xx` frame carries
`06 00` (`00:01`, `00:04`, `05:00`, `15:02`, `C0:03`, `E5:01`, `E5:0F`, `E0:00`). So `(body 1–2,
body 10–11)` is one *family* marker pair, not two constants.

`body[8]` was `00` in all 177 captured frames and in all 9 quoted samples — but that is exactly the
kind of "constant" that has already fooled this model once, so it is now **checked loosely**: a
non-zero value is counted and printed (`PCH4 hdr8_note`) and never rejects a frame. It is neither
required nor ignored.

**Corrected validation predicate** (what `p_ch4`/`frame_step()` enforces):

1. `plen = body[9]` and `plen <= 244` (§8.6b — above that `L` cannot fit 8 bits, and the
   `plen 1152…1296` blobs are not input)
2. `body[0] == (plen + 11) & 0xFF`
3. `FktID = body[5..6]` BE16, high nibble `0` (`<= 0xFFF`)
4. `body[12+plen..13+plen] == FA DE`
5. total `= base + 12 + plen + 2`, `base = 2` iff byte 1 ∈ {`01`,`02`} else `0`

**Removed:** `body[1..2] == 00 00`, `body[10..11] == 00 FF`, `body[8] == 00` — none of them
discriminates, and requiring them rejected every input frame (a 15 s rotation capture: 45 parsed
messages, 44 skipped gaps, zero input families in the histogram).

**Not weakened:** the remaining rules are still `L == plen+11`, `plen <= 244` and a 16-bit trailer
at a computed offset, plus a 12-bit FktID — measured false-accept rate is 0 over 200 KB of random
bytes, and 0 even with `FA DE` planted every 20 bytes.

**Offline verification (`--replay`).** `p_ch4 --replay <file>` parses a `--hexall` dump (its
`PCH4 hex aa bb …` lines, regrouped at each `PCH4 hexread` marker so chunk boundaries match
`read()` boundaries) through the *same* parser, opening no device. Against
`tests/ch4/hex-knob-20261216.out`: **177/177 messages, 0 resyncs, 16 rotation frames**
(`cnt` `4F`…`5E`, position `32768→32772→32764→32767`, i.e. `8000→8004→7FFC→7FFF`), and the 48
`0x220`-family frames (`05:00` and `D6:01`) parse as their own family and are **never** reported as
input. Two-message reads, the prologue-less second message (`D1`) and the pad/knob-press/hard-key
shapes are covered by `tests/ch4/hex-two-in-one-read.out` and `tests/ch4/hex-pad-synthetic.out`.
