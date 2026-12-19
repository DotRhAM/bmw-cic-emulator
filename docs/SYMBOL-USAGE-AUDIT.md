# Symbol-usage audit — which APIs BMW's own binaries actually call

Scope: static, read-only. Corpus = **453 SH-4 ELFs**: 237 ELF files in the file-level dumps, 172 ELFs
inside `flash-20261215/fs0p2.img` (the root IFS, named from its own directory table), 44 ELFs carved
from `fs0p3.img`. Method: walk `PT_DYNAMIC → DT_SYMTAB/DT_STRTAB` and classify every family-matched
name as **defined** (`st_shndx != 0`) or **imported** (`st_shndx == 0`), then run a raw printable-string
scan of the same bytes as a cross-check. Reproduce: `python3 .tmpdis/symbol_usage_scan.py dumps -o out.json`
(add `--ifs-map <tsv>` to restore fs0p2 unit paths; without it ELFs are labelled `fs0p2@0x<off>`).

Evidence labels: **PROVEN-STATIC** = a deterministic byte/tables read, reproducible. **INFERRED** =
follows from the evidence but not directly observed.

Critical coverage fact: `HmiMain`, `CicHighEceUsaSecond` and `mme` exist **only inside `fs0p2.img`**.
A scan restricted to the file-level dumps (what an earlier probe almost certainly did) sees **zero**
production users of `gf_`, `egl`, `GLES`, `lmgr` — they are not missing, they are un-extracted.

## Headline — the decision-relevant answers

1. **`gf_vcap_*` — confirmed, nobody uses it.** 16 `gf_vcap_*` exports in `libgf.so.1`, **0 importers
   and 0 dlsym-style name strings in all 453 ELFs.** Video capture is dead code on this unit.
   (**PROVEN-STATIC**)
2. **`egl*` — yes, exercised, but by exactly one binary.** `CicHighEceUsaSecond` (nav) imports 15 EGL +
   67 `gl[A-Z]*` GLES entry points and has `DT_NEEDED libGLES_CM.so.1`. `HmiMain` imports **zero** of
   either. So GLES/EGL is load-bearing only for the map renderer; the whole 2-D HMI is `gf_`.
   (**PROVEN-STATIC**)
3. **`lmgr*` — yes, `HmiMain` imports 13** (`lmgrHMIConnect`, `lmgrRegisterDisplayable`,
   `lmgrLockDisplay`, `lmgrGetVfb`, …) beyond the client library itself. Caveat: the nav app carries a
   **statically compiled, stripped copy** of the same client (55 strings incl.
   `lmgrGetVfb/PLayermanagerClientQnx.c`) — absence of an import is *not* absence of use. (**PROVEN-STATIC** / **INFERRED**)
4. **`snd_mixer_*` — the earlier "none" claim is REFUTED.** `mpegts-transmitter` (in
   `/mnt/EFS_RO/usr/bin`) imports `snd_mixer_open`, `snd_mixer_group_read`, `snd_mixer_group_write` and
   links `libasound.so.2`; the same binary also sits in `fs0p3.img`. **`snd_ctl_*` is confirmed**: 25
   exports, zero importers anywhere. (**PROVEN-STATIC**)
5. **`dspipc_*` — 6 importers, all in the media/DSP chain:** `writer_dm642.so` 12, `mmipc_writer.so` 10,
   `mmipc_encoder.so` 9, `CicHighEceUsaSecond` 6 (`dspipc_create`/`simple_open`/`simple_read`/…), plus
   `dspipc-dm642.so` and `dspipc-dra300.so` which import exactly `dspipc_getNewMessageId` — i.e. the
   per-DSP modules sit on top of the generic layer rather than beside it. (**PROVEN-STATIC**)
6. **Two surprises worth re-planning around.** (a) `png_*`/`jpeg_*` are imported by **nobody** —
   `HmiMain` *defines* its own 24 `png_*` + 8 `jpeg_*` symbols, i.e. the image codecs are statically
   linked into the HMI app; `img_codec_png.so` is only ever reached through `libimg` by
   `mme-imgprc-gf.so`. (b) **Five families are present but never called:** `gf_vcap_`, `snd_ctl_`, `Pf`
   (Photon font client), `hidd_` (USB HID DDK), `Atapi` (`libmldr`). (**PROVEN-STATIC**)

## The matrix

One row per family (keeps the whole matrix readable); importer counts are **distinct imported symbols**.
Duplicated library copies (`/usr/lib`, `/lib/dll`, `fs0p2`) are collapsed. "Definer" = the file that
provides the symbols and is therefore excluded from "who uses".

| family | binaries that import it (symbols) | definer (exports) | verdict |
|---|---|---|---|
| `gf_` | CicHighEceUsaSecond 50, HmiMain 31, layermanager_client 11 | libgf.so.1 142 | **IN PRODUCTION** |
| `gf_vcap_` | — | libgf.so.1 16 | **AVAILABLE-BUT-UNUSED** |
| `egl` | CicHighEceUsaSecond 15 | libGLES_CM.so.1 14, libgf.so.1 39 | **IN PRODUCTION** |
| `GLES` | CicHighEceUsaSecond 67 | libGLES_CM.so.1 122 | **IN PRODUCTION** |
| `lmgr` | HmiMain 13 | layermanager_client 20 | **IN PRODUCTION** |
| `dspipc_` | writer_dm642 12, mmipc_writer 10, mmipc_encoder 9, CicHighEceUsaSecond 6, dspipc-dm642 1, dspipc-dra300 1 | libdspipc.so 21 | **IN PRODUCTION** |
| `snd_pcm_` | libpal_audio 14, mpegts-transmitter 14, CicHighEceUsaSecond 8 | libasound.so.2 81 | **IN PRODUCTION** |
| `snd_mixer_` | mpegts-transmitter 3 | libasound.so.2 30 | **IN PRODUCTION** (single consumer) |
| `snd_ctl_` | — | libasound.so.2 25 | **AVAILABLE-BUT-UNUSED** |
| `snd_` (all) | mpegts-transmitter 18, libpal_audio 14, CicHighEceUsaSecond 9 | libasound.so.2 142 | IN PRODUCTION |
| `AudioMatrix_` | librecognitionservice 1 | libaudiomatrixservice 10 | **IN PRODUCTION** (thin) |
| `AmxSvcComp_` | libsaipservice 4, libprompterservice 2, librecognitionservice 2, libsaopservice 2 | libaudiomatrixservice 7 | **IN PRODUCTION** |
| `Mm` | io-media-margi 33, srv-dvdplayer 16 | libmmedia 54, writer_dm642 7 | **IN PRODUCTION** |
| `mme_` | CicHighEceUsaSecond 114 | libmme 144, mme 76, mme-imgprc-gf 1, mdp-gracenote 1 | **IN PRODUCTION** |
| `Ao` | io-media-margi 12, libmmedia 9, srv-dvdplayer 5, libmmfilter 2, 25 mmedia plugins 1–3 each | libaoi.so.1 25 | **IN PRODUCTION** |
| `src_` | — | none | **ABSENT** |
| `usbd_` | devb-umass 26, vdev-medialaunch 23, usbPowerMonitor 9, CicHighEceUsaSecond 7 | libusbdi.so.2 53, devn-asix 45 | **IN PRODUCTION** |
| `img_codec` | mme-imgprc-gf 2 | libimg 7, img_codec_jpg 1, img_codec_png 1 | **IN PRODUCTION** |
| `img_` | mme-imgprc-gf 9, CicHighEceUsaSecond 3 | libimg.so.1 44 | **IN PRODUCTION** |
| `png_` | — (nobody imports it) | img_codec_png 296, **HmiMain 24 (static)** | **IN PRODUCTION** (static link) |
| `jpeg_` | — (nobody imports it) | img_codec_jpg 68, **HmiMain 8 (static)** | **IN PRODUCTION** (static link) |
| `sqlite3_` | CicHighEceUsaSecond 55, libunidb_sqlite3so 53, qdb 40 | libsqlite3.so.1 145 | **IN PRODUCTION** |
| `SQLite` (legacy ident) | — | — | **ABSENT** (strings only) |
| `T2K_` | CicHighEceUsaSecond 5, libFF-T2K-fm 4, libFF-T2K-cache 1 | libFF-T2K.so.2 26 | **IN PRODUCTION** |
| `Pf` | — | libfont.so.1 44 | **AVAILABLE-BUT-UNUSED** |
| `Dsr` | librecognitionservice 40 | libdsr.so 62 | **IN PRODUCTION** |
| `SVOX` | libaudiocoder_tts 23 | libsvox.so 133 | **IN PRODUCTION** |
| `sse` | libsaipservice 13, libdsr 7 | libsse.so 16 | **IN PRODUCTION** |
| `ffb_` | devg-carmine 11 | libffb.so.2 123 | **IN PRODUCTION** (driver-internal) |
| `hidd_` | — | libhiddi.so.1 54 | **AVAILABLE-BUT-UNUSED** |
| `Atapi` | — | libmldr.so 19, streamer_dvd 2 | **AVAILABLE-BUT-UNUSED** |

## Detail on the four questions that changed or confirmed a belief

**`gf_` by sub-family** — `HmiMain`: context 13, draw 9, surface 6, dev 2, display 1 (**no** layer, **no**
cursor, **no** vcap). `CicHighEceUsaSecond`: context 12, draw 11, surface 7, layer 7, dev 5, cursor 4,
display 4 (**no** vcap). Both link `libgf.so.1` by `DT_NEEDED`. Layer/cursor is nav-only; vcap is nobody's.

**`gl*` false positives are real and excluded.** The `GLES` family matching `^gl[A-Z_]` hits junk such as
`glO(`, `glB?cHin`, `glLMES`, `glOverdraw` inside `fs0p3.img`, `ResDB.bitmap`, `devg-carmine.so` and ICU —
those appear only in raw string dumps, carry no dynsym entry, and are **not** counted as imports. Only
`CicHighEceUsaSecond` (67) and the definer `libGLES_CM.so.1` (122) survive the dynsym test.

**`snd_*`.** `libasound.so.2` exports 81 `snd_pcm_*`, 30 `snd_mixer_*`, 25 `snd_ctl_*`. Importers:
`libpal_audio.so` (14 pcm), `CicHighEceUsaSecond` (8 pcm + `snd_strerror`), `mpegts-transmitter`
(14 pcm + 3 mixer + `snd_strerror`). Nothing imports a single `snd_ctl_*` symbol — the card is opened,
configured via `snd_pcm_channel_*`/plugin calls, and never polled through the ctl interface.

**`dspipc_` + `mme_`.** The DSP path is: `libmme`/`mmedia` plugins → `libdspipc.so` (21 exports) →
`dspipc-dm642.so` / `dspipc-dra300.so` (per-DSP modules that import 1 symbol each from the generic layer).
`mme_*` (144 exports) has exactly one client, the nav app; `sbin/mme` re-exports 76 of them because the
engine is linked into the daemon, so "who imports `mme_`" understates the API's importance.

## Limitations (read before quoting a verdict)

- **`AVAILABLE-BUT-UNUSED` means "no undefined symbol and no dlsym name string in this corpus".** Code
  that is statically linked and stripped cannot be seen this way — the nav app proves the point
  (`lmgr`, 55 strings, 0 imports). For `Pf`/`hidd_`/`Atapi`/`gf_vcap_` I found **no** such strings either,
  so the verdict is strong but not absolute.
- `Pf` nuance: the nav binary carries `DT_NEEDED libfont.so.1` yet imports no `Pf*` entry point
  (**INFERRED**: vestigial dependency, or text goes through `T2K_`/`libFF-T2K*` instead).
- `fs0p0/1/5/6` are compressed/foreign images with no SH-4 ELF headers (0 hits); `fs0p3`'s 44 ELFs are
  unnamed (one adds nothing new — a second `mpegts-transmitter`). HDD partitions (`/mnt/hbnavi`,
  `hbuser`, …) were never imaged, so a library used only by nav content is invisible here.
- Most libraries exist in two or three of the dump trees (`/usr/lib` via `CICDUMP`, `/lib/dll` via
  `lib-20261215`, `fs0p2`); their exports agree, so counts are stable across copies.
- `count` in `symbol-usage.json` is **distinct matching strings** (imports + exports + log text), so it
  exceeds the imported-symbol count for binaries that log their calls; the tables above use the
  imported-symbol count.
