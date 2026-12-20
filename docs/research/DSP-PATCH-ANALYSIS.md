# DSP Patch Analysis — what the three `dvd_dm642.bin` word patches actually buy

**Date:** 2026-12-16   **Status:** live
**Scope:** the three word patches applied in RAM by the AA port (`AA/src/dspload/dspload.c:49-53`): where each word sits in `dvd_dm642.bin`, what kind of code/data it is, and whether the patches gate H.264 decoding or something else. **Out of scope:** the DSP's full decoder architecture, `avSync*` internals, and any car action.

**TL;DR**
- The three patches are a **resolution ceiling** (two `mvk` limit constants: 720 px → 800 px, and `pic_width_in_mbs` 46 → 51) and a **frame-drop policy** change (a store → NOP). None of them touches codec selection.
- The **stock image already contains the H.264 decoder** (`IS_H264_MP_Dec_C64x` rev 1.9.4.41.2.4, `BufAPI(H264)`, `ITT_DEC_STR_H264_MP/BP`) and a `vddSelectDecoder`; H.264 is not gated by these patches.
- The patches are **not framing/container** either: no patched bit intersects a fourcc, property id, tag, NAL-prefix or parser-mode field. The host's `prop(121,0x21,'AVC1')` travels as a 32-bit message *value*, never as an image constant.
- Every bit-diff matches `dspload.c`'s comment arithmetically (+5 macroblocks for both width patches, canonical C64x NOP for the third), so the comments are accurate.
- **Consequence:** a DSP reset is *not* needed to decode H.264 from this image — only to get width > 720 or to stop the late-frame drop.

**Read this if** you are deciding whether our own video path must reboot the DSP or load a patched image.  **Skip it if** you only need the AA plugin's wiring (`AA-INTEGRATION-BLUEPRINT.md §4.1` owns that).

---

## 1. The three patches, verbatim

From `third_party/bmw-cic-androidauto/src/dspload/dspload.c` (`:15-23` comment, `:49-53` table). Words in the file are big-endian of a little-endian C64x memory; the value *as written in the file* is the instruction word (see §3.1).

| # | file offset | DSP address | original | patched | `dspload.c` comment (intent) |
|---|---|---|---|---|---|
| 1 | `0x094518` | `0x81f147e4` | `0x02016829` | `0x02019029` | `vddSetupDecoder` width check 720 → 800 (`mvk 0x2d0,a4` → `mvk 0x320,a4`) |
| 2 | `0x1ddcfc` | `0x819527ec` | `0x02801728` | `0x028019a8` | H.264 SPS `pic_width_in_mbs` limit 46 → 51 (`mvk 0x2e,a5` → `mvk 0x33,a5`) |
| 3 | `0x09ba68` | `0x81f1bd34` | `0x000c0275` | `0x00000001` | late-frame skip counter: `stw A0,*A3` → NOP ("p-bit kept, so the execute packet is unchanged") |

Verification logic in the loader is a plain compare-and-refuse: if the word is neither the original nor already the patched value, the image is rejected (`dspload.c:128-133`), so a wrong image fails closed instead of half-patching.

## 2. Verification against the image

Source: `private/dumps/live-ftp-20261215/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin` (2,363,004 B). **PROVEN-STATIC: all three original words are present at the stated offsets and match exactly** — no mismatch, no already-patched image.

The image is a TI boot table: entry word `0x819de0a0` at file `0`, then `{size, addr, data}` records in big-endian words.
Parsing it independently of `dspload.c` (our parser maps 29 sections cleanly, then desynchronises at file `0x17ef39` where a zero-size record appears) gives:

| # | containing section (file data → load address) | derived RAM | matches `dspload.c`? |
|---|---|---|---|
| 1 | `0x0003fd34` size `0x0ecd80` → `0x81ec0000` | `0x81f147e4` | **yes, exactly** |
| 3 | same section | `0x81f1bd34` | **yes, exactly** |
| 2 | header `@0x1d2888`, data size `0x1e5e0` → `0x81947380` (spans `0x81947380`–`0x81965960`) | `0x819527ec` | **yes, exactly** |

So the address column in the comments is not a guess: it reproduces from the container bytes alone. Sites 1 and 3 sit in the **same 970 KB section** (`0x81ec0000`), i.e. the DVD/VDD control code; site 2 sits in a **separate 124 KB section** (`0x81947380`), the shape of a linked-in third-party decoder library.

## 3. What each site is: code, data or descriptor

### 3.1 Byte order and alignment (settles "is the file word the instruction")

Patch 3 replaces its word with `0x00000001`. Read as the file bytes (`00 00 00 01`) that value is exactly the C64x **NOP with the parallel bit set** (bit 0 = p); read byte-swapped (`0x01000000`) it is not any NOP form. The `dspload.c` remark "p-bit kept, so the execute packet is unchanged" is only true under the first reading. **PROVEN-STATIC:** the instruction word is the file word read big-endian, and bit 0 is the p bit.

### 3.2 The three sites in context

Site 1, file `0x094518` (RAM `0x81f147e4`), 32 B each side:

```
000944f8  02 b0 02 f4   01 83 21 62   02 30 22 e7   00 00 00 00
00094508  02 b0 02 e4   00 00 40 00   02 3d 02 f4   00 3d 02 e5
00094518  02 01 68 29 <<                     <- patched word
0009451c  01 94 0a d9   02 90 0a db   03 01 20 2a   02 10 a8 f9
0009452c  01 8c 22 a1   02 94 2d da   01 8c 8f f8
```

Site 2, file `0x1ddcfc` (RAM `0x819527ec`):

```
001ddcec  02 0c 98 da   02 94 29 c0   02 b4 82 54   03 34 82 04
001ddcfc  02 80 17 28 <<                     <- patched word
001ddd00  02 94 6a f8   02 94 2b f0   00 00 00 00   01 98 29 41
001ddd10  02 14 98 b2   00 10 c8 b3   01 b4 a2 54
```

Site 3, file `0x09ba68` (RAM `0x81f1bd34`):

```
0009ba54  00 10 0f d9   02 2c 20 e7   02 bf c0 29   02 e9 00 aa
0009ba64  d0 91 41 23
0009ba68  00 0c 02 75 <<                     <- patched word
0009ba6c  02 c0 fc e9   06 2c 02 f6   02 c0 c6 6b   02 00 0f 28
0009ba7c  02 2c 40 f6   c2 2c 62 e6   02 bc 22 f6
```

**Judgement: code, not data or a descriptor table — INFERRED (high confidence).** Grounds:
1. all three words are 4-byte aligned inside sections whose other content is a dense instruction stream (no long runs of repeated or zeroed entries, which is what a table looks like); the only all-zero words nearby are isolated single NOPs (site 1 at `0x094504`, site 2 at `0x1ddd08`) — NOP padding is a code hallmark;
2. patch 3's replacement is a **canonical C64x NOP**, which has meaning only inside an instruction stream;
3. site 1's neighbourhood contains the same instruction form as the *stride* constant at `0x81f148ac`, whose word `0x0601682b` differs from site 1's `0x02016829` in **only bits 1 and 26** (destination register) — the identical constant loaded into a different register (PROVEN-STATIC). Two independent code sites, one constant: `0x2d0` = 720.
4. site 2's section is a separate linked decoder-library section, consistent with `IS_H264_MP_Dec_C64x` living in its own region.

*What we could not do:* decode the words. No C64x disassembler is available offline (`capstone` is not installed and this analysis was network-free), and a fetch-packet p-bit invariant test was run and did **not** discriminate code from data. The mnemonics in the table above are the AA author's `capstone CS_ARCH_TMS320C64X` output, quoted (`AA/docs/ARQUITECTURA.md` §Parche DSP); **we re-derived the semantics from bits, not from a disassembly.**

## 4. What actually changes, bit by bit (PROVEN-STATIC)

| # | bits that change | encoded field: before → after | arithmetic |
|---|---|---|---|
| 1 | 15,14,13,12,11 (low half `0x6829`→`0x9029`, +`0x2800`) | bits 15:11: `13` → `18` (+5) | +5 macroblocks × 16 px = **+80 px** = 720 → 800 ✔ matches the comment |
| 2 | 11,10,9,7 (low half `0x1728`→`0x19a8`, +`0x280`) | bits 15:7: `46` → `51` (+5) | exactly the `pic_width_in_mbs` limit in the comment ✔ |
| 3 | whole word `0x000c0275` → `0x00000001` | a store instruction → serial NOP, p bit preserved | removes the write, keeps packet timing ✔ |

Two patches, both "+5 macroblocks", both magnitude limits. Nothing here is an identifier: no fourcc, no tag, no property id, no pointer, no table index.

## 5. The verdict: codec, framing, or something else

**Neither (a) codec enablement nor (b) framing/container. It is (c)-flavoured: a resolution ceiling plus a frame-drop policy. INFERRED, high confidence.**

- Against **(a)**: an "AVC1 rejected" would look like a fourcc/stream-type compare against a *value* (`0x41564331`) or a stream-type enum. The changed fields are magnitude fields inside a 5-bit/9-bit window, and the words being changed load *the same constant* as an unrelated stride computation elsewhere (§3.2.3). There is also no codec-id test anywhere near them: the image's fourcc selector is a different function (`vdd/aSync` area, `unsupported audio stream 4cc=%c%c%c%c` at file `0x170620`, `Video FourCC = %d` at `0x170c28`), and site 1/site 3 are separated from it by several KB inside the same section.
- Against **(b)**: a parser-mode, sample-format or NAL-length-prefix flag would be a small enum or boolean, and the two width patches would not both land on limit constants that scale exactly with the pixel/MB change. The `avcC` and 4-byte NAL length prefixes are host-side (`cicaalive.c:378-380`, `:329-364`) and never appear in the patched words.
- **For (c)**: patch 1 = PAL output width ceiling in decoder setup; patch 2 = the same ceiling enforced while parsing the SPS, in the decoder library; patch 3 = the `avSync` late-frame drop counter. A fourth DSP limit (`0x81952814`, total macroblocks 1620) and a fifth (`0x81f148ac`, frame-pool stride 720) are not patched — which is why the port settles at 720 px wide and calls 800 "striped", a coherent story about *ceilings*, not about codecs (`AA/docs/ARQUITECTURA.md`).
- Nothing points to a licence/signature check: a case-insensitive search of the image in both byte readings finds no `licen[cs]e`, `cert`, `serial`, `activat` or `protect` string (the three case-insensitive `RSA` hits are inside compressed/word-reversed data, not text), and the loader itself enforces byte-exactness on our side (`dspload.c:128-133`).

## 6. Cross-check against what the host declares

Our side declares the video stream with `prop(121,3,0)`, `prop(121,0x20,0x80000002)`, `prop(121,0x21,0x41564331)` (`'AVC1'`), `prop(121,0x24,0x1f)`, `prop(30,0,2)`, a 92-byte template blob and the `avcC` (`cicaalive.c:373-380`). `prop()` packs each value as an 8-byte `{value, tag}` entry with `tag = 0x80000000 | (type << 24) | sub` (`cicaalive.c:315`), so the video fourcc is the *value* `0x41564331` under tag `0xF9000021`, and `prop(121,0x24,0x1f)` under tag `0xF9000024`.

**PROVEN-STATIC correlation result: there is none between those ids and the patched bits.**
- `121` (=`0x79`), `0x21`, `0x24`, `0xF9` appear nowhere in the three patched words before or after, and the changed bit sets (§4) do not overlap any tag-shaped field.
- The image contains **no plaintext `AVC1` and no plaintext `M4AC`**, raw or with each 32-bit word byte-reversed (0 occurrences of either, both readings). Codec fourccs reach the DSP as runtime message values, and the DSP builds/compares them as code immediates — nothing to find as a string. **INFERRED** that the DSP's stream-type comparison is an immediate compare; **UNKNOWN** its exact site (our immediate-field model is not reliable enough to locate it, see §3.2).
- One curiosity worth flagging: the 92-byte template carries `0x01e00320` at word 7 — height `0x1e0` = 480, width `0x320` = **800** — and the host overwrites only bytes `0x1c/0x1e` with the live `w`/`h` (`cicaalive.c:366-376`, taken from a BMW `writer_dm642` capture). So the stock capture already declares 800 to the DSP while the decoder's own ceiling is 720. **UNKNOWN** how the two reconcile (probably the ceiling applies at PAL output setup, the blob at SPS/decoder init). This deserves a `LEDGER` row of its own; it is not resolved here.

## 7. Codec capability as the image itself states it (PROVEN-STATIC)

Strings are stored word-reversed; offsets below are file offsets in that reversed reading.

**Library banners — what is actually linked in:**

| file offset | banner |
|---|---|
| `0x174c60` | `IS_H264_MP_Dec_C64x_$Revision: 1.9.4.41.2.4 $` |
| `0x174cc8` | `BufAPI(H264) $Revision: 1.1.1.1 $` |
| `0x178ab0` | `IS_HEAACV2_DEC_C64_XDM_$Revision: 3.0 $` |
| `0x179ea8` | `IS_MPEG2_Dec_C64x_$Revision: 1.32 $` |

**Decoder-name registry** (a contiguous table of `ITT_DEC_STR_*` at `0x2197c4`–`0x21985x`): `WMV9_AP`, `DIVX311`, `H263`, `WMV9`, `MPEG4`, `MPEG2`, **`H264_MP`**, **`H264_BP`**. This is the reference-decoder naming scheme, so presence of a name is weaker than a banner — but `IS_H264_MP_Dec_C64x` is a banner, and it is in the image.

**Runtime/support strings:** `vddSelectDecoder` (`0x16f538`), `vddStartDecoder`, `vddAssembleDecodeUnit_H264` (`0x16f560`), `vddSetupDecoder` (`0x16f598`), `vddDecode`, `ParseAVCCData` (`0x16f4a0`), `Video FourCC = %d` (`0x170c28`), `unsupported audio stream 4cc=%c%c%c%c` (`0x170620`), `IS_MPEG2_Dec…`, `ReEstablishVport`, `avSync: skip frame at output, id=%d (%d frames to skip)` (`0x172768`).

**Reading (INFERRED, high confidence):** the stock firmware is a full DVD/AVC player. H.264 decode, `avcC` parsing and a stream-type selector are all present *before* any patch; the codec set is chosen by the fourcc value the host sends, not by any of the three words we change. Audio capability is likewise stock (`HEAACV2` banner), which is consistent with the port's AAC path needing no patch.

## 8. Decision consequence

**The DSP reset (the `pathmgr_symlink` + `devctl(DSPIPC_REBOOT)` pair that loads the patched image) is *not* required for our own H.264 path, because the stock image already contains and selects the H.264 decoder, and all three patches only raise a 720-px ceiling (two words) and disable a late-frame drop (one word) — so a stream ≤720 px wide, delivered without depending on sparse frames after a late one, decodes unpatched.**

Caveats we must carry:
- Decoding **≤720 px** is the stock ceiling. 800 px needs patches 1+2 *and* the unpatched stride/macroblock limits make it stripe anyway (§5), so a >720 path is not a "codec" question at all.
- Patch 3 exists because AA delivers a frame only when the screen changes (`dspload.c:24-30`). A DVD-like continuous stream does not need it. A change-driven source might — unless PTS is withheld: the DSP's `Show Vid no pts` path skips the lateness test entirely (`AA/docs/ARQUITECTURA.md`, `vlead_ms.txt = nopts`), which would make patch 3 unnecessary too. **INFERRED, untested on the car.**

### The one test that settles the remainder (no DSP reset)

With the CIC booted normally (the link lives in RAM, so a fresh boot *is* the stock image) and `dspload on` **not** run:

1. Start `cicaalive` pointed at a ≤720-px-wide stream and send it — no `nopts`, ordinary PTS. If the picture appears, H.264 decoding is stock and the reset is unnecessary for the codec. This single observation closes the decision.
2. Only if step 1 fails: repeat with `vlead_ms.txt = nopts`. If it now appears, the blocker was the lateness policy (patch 3), not the decoder.
3. To characterise patch 3 rather than guess: keep PTS, hold the picture still for ~2 s, then send one frame — the DSP log (debug level 10 over the dspipc command channel) prints `avSync: skip frame at output, id=%d (%d frames to skip)`. A non-zero "frames to skip" on the stock image proves the drop is real; a clean display proves patch 3 is optional for us.

None of the three steps reboots the DSP or writes anything.

## 9. Reproduction

```sh
# 1. the three words, and their context
python3 - <<'EOF'
import struct
d=open('private/dumps/live-ftp-20261215/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin','rb').read()
for off in (0x094518,0x1ddcfc,0x09ba68):
    print(hex(off),'%08x'%struct.unpack('>I',d[off:off+4])[0],d[off-16:off+16].hex(' '))
EOF

# 2. boot-table section map (file offset -> RAM address); reproduces 0x81f147e4 and 0x81f1bd34
python3 - <<'EOF'
import struct
d=open('private/dumps/live-ftp-20261215/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin','rb').read()
p=4; secs=[]
while p+8<=len(d):
    sz,ad=struct.unpack('>II',d[p:p+8])
    if sz==0 or p+8+sz>len(d): break
    secs.append((p+8,sz,ad)); p+=8+sz
print(len(secs),'sections, stop at %08x'%p)
for ds,sz,ad in secs:
    if ds<=0x094518<ds+sz: print('site1/3 section data@%08x size=%d -> %08x'%(ds,sz,ad))
EOF

# 3. codec evidence: strings live word-reversed
python3 - <<'EOF'
import re
d=open('private/dumps/live-ftp-20261215/mnt/EFS_RO/DSP/DM642/dvd_dm642.bin','rb').read()
rev=b''.join(d[i:i+4][::-1] for i in range(0,len(d)-3,4))
for m in re.finditer(rb'(IS_H264[A-Za-z0-9_.$: ]{0,40}|BufAPI\(H264\)|ITT_DEC_STR_[A-Z0-9_]+)',rev):
    print('%08x'%m.start(), m.group().decode())
EOF
```

## 10. Correction and limits record

- **Not re-derived here:** the instruction mnemonics (`mvk 0x2d0,a4`, `stw A0,*A3`). They are quoted from the AA author's capstone disassembly. Everything *decision-relevant* in §4–§7 was re-derived from bytes we hold.
- **Attempted and inconclusive:** a C64x fetch-packet p-bit positional invariant, used to separate code from data statistically. It did not discriminate (≈30 % p=1 at the last packet slot in both code and string/data regions), and the result is recorded here so it is not tried again.
- **Container:** our boot-table parse desynchronises at file `0x17ef39` (a zero-size record). Sections holding sites 1/3 and site 2 were each resolved, so nothing decision-relevant depends on the remaining tail.
- **Ownership:** the AA port's own DSP RE notes live in `third_party/bmw-cic-androidauto/docs/ARQUITECTURA.md`; this document owns only the *patch → capability* question. The host-side packet/property format stays with `AA-INTEGRATION-BLUEPRINT.md §4.1`.
