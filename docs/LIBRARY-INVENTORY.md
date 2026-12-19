# Library inventory — what the unit already provides vs. what we compile

Scope: static inventory only, from the dump set of 2026-12-15. No car access, no network.
Sources: `private/dumps/lib-20261215/lib_listing.txt`, `private/dumps/lib-20261215/lib/`, `private/dumps/lib-20261215/lib/dll/`,
`private/dumps/lib-20261215/lib/dll/mmedia/`, `private/dumps/CICDUMP-20261215-1321/files/usr_lib/lib/`,
`third_party/downloads/qnx632-sdk/target/qnx6/{usr/include,shle/lib,shle/usr/lib}`.

Evidence labels: **PROVEN** = I saw the file / symbol / header. **INFERRED** = follows from what I
saw but was not directly observed.

Reproduce: `python3 probes/elf_exports.py <lib>` (works on section-header-less ELFs); it prints
`N named symbols` first line — those counts are quoted below.

---

## QUESTION A — What the unit already provides

### A.1 By function

| Function | Files (path on unit) | Size | Identity evidence |
|---|---|---|---|
| Compression | `/usr/lib/libz.so.2` | 69 915 | **PROVEN**: `deflate`, `inflate`, `compress2`, `uncompress`, `crc32`, `adler32`, `deflateInit2_`; string `deflate 1.2.3 Copyright 1995-2005` → **zlib 1.2.3** |
| XML | `/usr/lib/libexpat.so.2`, `/usr/lib/libxml2.so.1` | 77 072 / 602 112 | **PROVEN**: expat `XML_ParserCreate`/`XML_Parse`/`XML_ParseBuffer`/`XML_SetCharacterDataHandler` (66 exports); libxml2 `xmlReadFile`/`xmlReadMemory`/`xmlParseMemory`/`xmlDocGetRootElement` (1 455 exports) |
| SQL | `/usr/lib/libsqlite3.so.1` | 471 040 | **PROVEN**: `sqlite3_open_v2`, `sqlite3_prepare_v2`, `sqlite3_exec`, `sqlite3_bind_text`, `sqlite3_column_int64`; string **3.6.3** |
| Image codecs | `/lib/dll/img_codec_png.so`, `/lib/dll/img_codec_jpg.so`, `/usr/lib/libimg.so.1` | 140 859 / 105 962 / 72 780 | **PROVEN**: png codec exports the full libpng API (`png_create_read_struct`, `png_read_image`, `png_read_info`, `png_set_read_fn`) — 375 named symbols total (libpng + bundled zlib); jpg codec exports libjpeg (`jpeg_read_header`, `jpeg_read_scanlines`, `jpeg_start_decompress`) — 124 named symbols total. `libimg.so.1` is the Photon imaging core (`img_codec_register_dll`, `img_codec_list_bymime`, `img_convert_*`) |
| Fonts / text | `/usr/lib/libFF-T2K.so.2`, `/lib/dll/libfont.so.1`, `/usr/lib/libthirdparty_icu_3_5_bmw.so`, `/usr/lib/libasiacollation.so` | 262 775 / 53 248 / 1 191 936 / 53 248 | **PROVEN**: T2K `T2K_ConvertGlyphSplineType`, `T2K_FindKernPairs`, `AllocGlyphPointMemory`, `ExtractBitMap_blocClass` → FreeType-derived, FreeType-1-style API (no `FT_*`); libfont is the **Photon font-server client** (`PfAttachCx`, `PfExtentComponentsCx`, `PfDynamicLoadCx`); ICU 3.5 with every symbol suffixed `_3_5` (`T_CString_toUpperCase_3_5`); `libasiacollation` = CJK collation only (`unicode_sort_china`) |
| Audio out/in | `/lib/libasound.so.2`, `/lib/dll/deva-ctrl-hb_fpga.so`, `/usr/lib/libaoi.so.1`, `/usr/lib/libaudiomatrixservice.so`, `/usr/lib/libpal_audio.so`, `/usr/lib/libaudiocoder*.so` | 95 805 | **PROVEN**: `snd_pcm_open`-family, `snd_pcm_channel_params`, `snd_pcm_channel_setup`, `snd_ctl_*`, `snd_mixer_*` (210 exports) — this is **ALSA**, not io-audio native |
| Speech | `/usr/lib/libsvox.so` (741 376), `libdsr.so` (405 504), `libsse.so` (278 528), `*recognitionservice.so`, `*spellmatcherservice.so`, `*prompterservice.so` | | **PROVEN**: SVOX TTS (`SVOX_Initialize`, `SVOX_AddUserLexEntry`); `libdsr` = speaker-enrolment recogniser (`DsrF_StartEnroll`, `DsrF_StartRecognition`); `libsse` = 40-export signal/speech engine (`sseProcess`, `sseGetDataString`) |
| Graphics 2D | `/usr/lib/libgf.so.1` (103 677), `/usr/lib/libffb.so.2` (76 862), `/lib/dll/devg-carmine.so` (175 788) | | **PROVEN**: gf `gf_context_create`, `gf_draw*`, `gf_vcap_*`, `gf_3d_target_create` (336 exports); ffb `ffb_core_blit1`, `ffb_chroma_blit`, `ffb_color_translate` (149 exports); `devg-carmine` = the graphics device driver |
| GLES | `/lib/dll/libGLES_CM.so.1` | 130 739 | **PROVEN**: `gl*` + private `egl_gl_*` (229 exports). GLES 1.x common-profile client |
| Compositor | `/usr/lib/libproject_qnxapp_collect_srvlayermanager_client.so` | 24 576 | **PROVEN** (75 exports, per `NATIVE-API-RECOVERY.md`) — `lmgr*` |
| Media pipeline | `/lib/dll/mmedia/*.so` (26 files) | | **PROVEN** names: parsers `aac_parser`, `mpega_parser`, `mp4_parser`, `wma9_parser`, `dmb_parser`, `parser_dvd/vcd/mpgvfile`; streamers `cdda_`, `media_`, `fildes_`, `tmpfile_`; `muxer`, `reader_dvd`, `streamer_dvd`, plus **`writer_dm642.so`** = video/audio out to the TI DSP |
| Media engine | `/usr/lib/libmmedia.so.1`, `/usr/lib/libmme.so.1` | 45 056 each | **PROVEN**: `MmCreateGraph`, `MmCreateFilter`, `MmAcquireChannel` / `mme_connect`, `mme_audio_get_status` |
| USB | `/lib/libusbdi.so.2` (48 079), `/lib/dll/devu-ehci.so`, `devu-ohci.so`, `devn-asix.so` | | **PROVEN**: `usbd_attach`, `usbd_alloc_urb`, `usbd_close_pipe` (225 exports) → USB **client** DDK, usable by our processes |
| Networking | `/lib/libsocket.so.2`, `/lib/dll/npm-tcpip-v4.so`, `npm-qnet-l4_lite.so`, `lsm-ipfilter-v4.so`, `npm-pppmgr.so`, `nfm-autoip.so` | 139 264 | **PROVEN** (io-pkt stack modules; you do not link these, you use BSD socket calls) |
| DSP IPC | `/lib/libdspipc.so`, `/lib/dll/dspipc-dm642.so`, `dspipc-dra300.so` | 24 576 | **PROVEN**: `dspipc_create`, `dspipc_opencommandchannel`, `dspipc_alloc`, `dspipc_drain` (80 exports) |
| Crypto / TLS | — | — | **PROVEN absent**: no `libssl`, `libcrypto`, `libmbed*`, `libcurl` anywhere in the dump set |
| Misc BMW/OS | `libqdb.so.1` (QNX DB), `libcam.so.2` (SCSI CAM), `libhiddi.so.1` (HID DDK), `libmldr.so` (ATAPI/media loader), `libscp_core.so`, `libbmwqkcp.so.1`, `libtools.so` (UTF-16/8 helpers), `libcpp.so.3` + `libcpp.so.4` + `libecpp-ne.so.3/.4` (C++ runtimes), `libbacktrace.so.1` | | **PROVEN** via prefixes in parens |

### A.2 The ten libraries asked about — direct answers

| Wanted | Present? | Exact file + evidence |
|---|---|---|
| zlib | **YES** | `libz.so.2` in `/usr/lib`, **1.2.3**, `deflate`/`inflate`/`crc32`/`adler32` **PROVEN** |
| sqlite3 | **YES** | `libsqlite3.so.1` in `/usr/lib`, **3.6.3**, `sqlite3_open_v2`/`prepare_v2` **PROVEN** |
| expat | **YES** | `libexpat.so.2` in `/usr/lib`, `XML_Parse`/`XML_ParserCreate` **PROVEN** |
| libxml2 | **YES** | `libxml2.so.1` in `/usr/lib`, `xmlReadFile`/`xmlParseMemory` **PROVEN** |
| libpng | **NO standalone lib**, API available | no `libpng.so*` in dumps; `img_codec_png.so` exports the complete `png_*` API **PROVEN**. INFERRED: linkable directly, but it is a libimg plugin — an init-time dependency on libimg is plausible, so prefer going through `libimg`/`img_codec_register_dll` |
| libjpeg | **NO standalone lib**, API available | `img_codec_jpg.so` exports `jpeg_*` **PROVEN**; also `libjpeg.so.3` + `jpeglib.h`-less libs in the SDK (`libjpeg.a/.so.3`) |
| FreeType | **NO `libfreetype`**, equivalent present | `libFF-T2K.so.2` = FreeType-derived renderer with `T2K_*`/`FF_*` API, **not** the `FT_*` API **PROVEN** (zero `FT_*` symbols). Unit text path = Photon font server (`libfont.so.1`) + this + ICU 3.5 |
| ALSA / io-audio | **YES, both models** | `libasound.so.2` with `snd_pcm_*`/`snd_ctl_*`/`snd_mixer_*` **PROVEN**; the device is served by `deva-ctrl-hb_fpga.so` (io-audio style). Header `sys/asoundlib.h` exists in the SDK |
| GLES | **YES** | `libGLES_CM.so.1` in `/lib/dll`, 229 exports **PROVEN** |
| Fonts | **YES** | `libfont.so.1` (Pf), `libFF-T2K.so.2`, `font_api.h`/`font_defs.h` in SDK · **PROVEN** |

### A.3 Names that lie (confirmed by exports)

| File | Not what it sounds like | Actually |
|---|---|---|
| `libcam.so.2` | camera | **SCSI CAM** (`cam_configure`, `cam_devinfo`, `cam_device_opt`, 248 exports) **PROVEN** |
| `libhmibidi.so` | HMI bidirectional input | **FriBidi** `fribidi_*` internal run machinery (67 exports) **PROVEN** |
| `libecpp-ne.so.3/.4` | some codec | **embedded C++ runtime** — 231 mangled/`__cxa`/`_Znw`-class symbols, `__cxa_pure_virtual`, `_ZdlPv` **PROVEN** |
| `libhiddi.so.1` | HMI DDI | **USB HID DDK** (`hidd_connect`, `hidd_device_inserted`) **PROVEN** |
| `libfont.so.1` | a font file | **Photon font-server client** (`Pf*`) **PROVEN** |
| `libmldr.so` | "media loader" is right, but | it is the **ATAPI/CD control** layer (`AtapiCtrlCmd`, `AtapiCtrlOpInquiry`) **PROVEN** |
| `libimg.so.1` | image data | **Photon imaging framework core**, not a codec **PROVEN** |
| `libsse.so` | SSE SIMD | a **speech/signal engine** client (`sseProcess`, `sseCreate`) — no SH4 SIMD exists anyway **PROVEN** |
| `libasiacollation.so` | general unicode | **collation/sort only** (`unicode_sort_china`) **PROVEN** |

Practical note: `libz`, `libsqlite3`, `libexpat`, `libxml2` live in **`/usr/lib`, not `/lib`**. Our
binaries carry `DT_NEEDED libz.so.2` etc. and there is no RPATH, so the runtime `LD_LIBRARY_PATH`
must include `/usr/lib` or those binaries will fail to load. INFERRED from dump layout + the
no-RPATH fact in `FINDINGS.md`.

---

## QUESTION B — What is worth compiling ourselves

Constraints that apply to everything below: GCC 3.3.5 (C89/C99, no C11, no `_Thread_local`,
no C++11), SH4A, `-m4 -ml`, `libc.so.2`, no `/dev/random`, no RPATH.

| Want | On unit? | Verdict | Constraint / reason |
|---|---|---|---|
| SHA-256 (package receipts, integrity) | **absent** — only CRC32/Adler32 in zlib **PROVEN** | **BUILD — yes, top priority** | The runtime-management spec explicitly requires *"SHA256 receipts … verifiable on QNX by means of a native framework tool; no Python installed in the car"*. A single-file public-domain SHA-256 (~150 lines, no deps, uint32 ops only) compiles unmodified with 3.3.5. Do not use 64-bit rotates: rely on libgcc `__ashldi3` (present in the unit's libc/libgcc) or write the shift pair out |
| JSON parser | **absent** (no `libjson*`, no cJSON/jsmn in tree) **PROVEN** | **DEFER** — no consumer exists yet | Manifests/plugin config are XML (expat present) and our IPC is fixed structs. If a JSON need appears, `jsmn` (~200 LOC, C89, no malloc, no libc beyond `ctype`) is the correct pick; `cJSON` is fine too but needs `malloc`+`strtod` formatting paths |
| TLS | absent on unit, **but already vendored by us** | **DO NOTHING** | CFW's `libcicaa` already builds **mbed TLS 3.6.7** with `ntosh-gcc-3.3.5 -std=c99` (`AA-INTEGRATION-BLUEPRINT.md:681`). Adding a second TLS stack is pure risk. TLS is *not* pointless: wireless AA needs it — it is simply already solved |
| H.264 software decoder | **absent**, and infeasible | **DO NOT ATTEMPT** | (1) The unit's video path is the **TI DM642 DSP** via `libdspipc` + `mmedia/writer_dm642.so` **PROVEN** — the ARM-side never decodes. (2) The SDK's prebuilt `libavcodec.so.1` registers only `h263 mjpeg mpeg1video mpeg4` **PROVEN** (codec-name strings) — no H.264 at all. (3) SH4A @ 792 MHz is scalar, no SIMD; a C-only baseline H.264 is >10× short of 480p real-time, so it would ship as a slideshow. Not a toolchain limit — a hardware one |
| Font/text renderer | present (Photon font server + T2K + ICU 3.5) and LVGL 8.3.11 already ported **PROVEN** (`third_party/cic-plugin-framework/docs/gfx-lvgl.md`) | **DO NOTHING** | Nothing to gain; LVGL already carries its own bitmap fonts |
| Image decode (PNG/JPEG) | present as `img_codec_*.so`, full libpng/libjpeg APIs exported **PROVEN** | **DO NOTHING** | If a non-libimg path is ever needed, the SDK ships `libjpeg.so.3`; only `jpeglib.h` is missing (headers ≤ 6b are header-only to vendor, no build) |
| Scripting (Lua / SDL) | absent | **NO** | YAGNI: the UI is LVGL in C, the workers are C, the supervisor is C. An interpreter buys nothing and Lua 5.1 on SH4 re-introduces float/`longjmp` portability work for zero requirement |
| SQLite amalgamation | present 3.6.3 | **DO NOT BUILD** — but **do** supply a header | `sqlite3.h` is **MISSING from the SDK**. Take the public-domain 3.6.3 header (or hand-declare the ~12 calls we use: `open_v2/prepare_v2/step/finalize/bind_*/column_*`). Mixing a newer header with 3.6.3 risks `SQLITE_VERSION_NUMBER` guards — pin to 3.6-era |
| zlib | present 1.2.3 | **DO NOT BUILD** — header pin only | SDK's `zlib.h` is **1.1.4** **PROVEN**; zlib only enforces major-version agreement, so linking the 1.1.4 header against the unit's 1.2.3 lib is safe **INFERRED**. For strict build reproducibility keep a 1.2.3 `zlib.h` copy |
| expat | present | **DO NOT BUILD** — header only | `expat.h` is missing from the SDK **PROVEN** even though `libexpat.a/.so.2` ship in it. Vendor the header (or declare the 8 functions we use). Old expat's parsers are opaque, so header/impl skew is low risk **INFERRED** |
| protobuf runtime | absent | **DEFER** | AA's wire framing lives in CFW's `libcicaa/aa_core.c`. A vendor-grade protobuf-C is not buildable with 3.3.5 without C99-isms; if we ever need it, hand-roll varint+tag walking (~300 lines C) rather than porting |

Net: exactly **one** library is worth writing — SHA-256. Everything else is either already on the
unit, already vendored by us, or physically infeasible.

---

## QUESTION C — Header availability in the SDK

SDK include root: `third_party/downloads/qnx632-sdk/target/qnx6/usr/include/` (198 top-level entries).

| Subsystem | Header in SDK? | Consequence |
|---|---|---|
| `libgf` (draw/display/blit) | **NO** — `gf/gf.h` absent, and **zero** `gf_*` prototypes exist anywhere in the include tree (`grep -rl gf_context_create` → nothing) **PROVEN** | **HAND-DECLARE.** `out/build-gfx.sh` already does this; it scrapes `gf_*` names out of our own source. Signature errors here are silent stack corruption |
| layermanager (`lmgr*`) | **NO** — `grep -rl lmgr` over the whole include tree → 0 files **PROVEN** | **HAND-DECLARE.** 75-export client; wrong arg count = crash or a stuck exclusive overlay (see the black-screen incident) |
| GLES / EGL | **NO** — no `EGL/`, no `GLES/`, no `gl.h` **PROVEN** | **HAND-DECLARE** if we ever call GLES directly |
| `libdspipc` | **NO** (`dspipc*.h` absent) **PROVEN** | **HAND-DECLARE** (80 exports) |
| Photon widgets (`Pt*`) | **YES** — `Pt.h` + 109 `photon/Pt*.h` + 171 `photon/*` headers **PROVEN** | No hand-declare — but the unit's dump has **no `libph.so`/`libPt.so`** (INFERRED: do not build against Photon widgets; nothing on the unit would resolve them) |
| Photon font / imaging APIs | **YES** — `font_api.h`, `font_defs.h`, `font_types.h`, `photon/imaging/Pi*.h` **PROVEN** | No hand-declare for the font server path |
| Graphics device driver API | **YES** — `graphics/` with 14 headers: `ffb.h, display.h, draw.h, disputil.h, vid.h, vmem.h, mode.h, rop.h, vesa.h, vcap.h, tv.h, 3d.h, dinline.h, vbios.h` **PROVEN** | `ffb.h` declares 65 `ffb_*` functions and **0** `gf_*` — it is the driver-side API, not the client API |
| ALSA (`snd_pcm`) | **YES** — `sys/asoundlib.h` (declares `snd_pcm_open`), `sys/asound.h`, plus native `ado_pcm.h` **PROVEN** | No hand-declare. Matches the unit's `libasound.so.2` |
| USB client (`usbd_*`) | **YES** — `sys/usbdi.h` (declares `usbd_attach`) **PROVEN**; top-level `usbdi.h`/`usbd.h` absent (those are driver-DDK naming) | No hand-declare for AOA/USB work |
| `devctl` / `ioctl` | **YES** — `devctl.h` (`extern int devctl(int fd,int dcmd,void*,size_t,int*)`), `ioctl.h`, and `sys/dcmd_*.h` set **PROVEN** | No hand-declare. `sys/dcmd_graphics.h` and `sys/dcmd_audio.h` are absent — driver-specific dcmds would be numbers, not symbols |
| POSIX core | **YES** — `pthread.h`, `sys/mman.h`, `sys/neutrino.h`, `sys/resmgr.h`, `sys/iofunc.h` (iofuncs merged here), `sys/dispatch.h`, `sys/syspage.h`, `sys/trace.h`, `process.h`, `spawn.h`, `dlfcn.h`, `unistd.h`, `sys/stat.h` **PROVEN** | No hand-declare. Note `mman.h` (bare) and `sys/iofuncs.h` are absent; include the `sys/` spellings |
| Logging | `sys/slog.h` + `sys/slogcodes.h` **PRESENT**, `sys/slog2.h` **MISSING** **PROVEN** | Use classic `slogf`; slog2 is not declared |
| `zlib.h` | **YES**, version **1.1.4** **PROVEN** (`zconf.h` too) | Header/lib skew vs unit 1.2.3 — see B |
| `sqlite3.h` | **NO** **PROVEN** (SDK has no libsqlite3 either) | Hand-declare or vendor the 3.6.3 header |
| `expat.h` | **NO** (yet `libexpat.a/.so.2` ship in the SDK) **PROVEN** | Vendor header only |
| `jpeglib.h` / `png.h` / freetype headers | **NO** **PROVEN** (though `libjpeg.a/.so.3` and `libFF-T2K.so.2` ship as libs) | Vendor header only if we bypass `libimg` |
| `mmedia` engine API | **YES** — `mmedia/{mmedia,media_interfaces,mediafilter_defs,medialib_defs,mmconvenience}.h` **PROVEN** | No hand-declare for the media graph |
| `libgf`/GLES link libs | **NO** in `shle/usr/lib` **PROVEN** (no `libgf*`, no `libGLES*`) | Must stub-link against the unit's SONAMEs, exactly as `out/build-gfx.sh` does |

Rule this table implies: **every hand-declared prototype we ship must be generated from the real
library's exported symbol list, never typed from memory.** A wrong argument count on SH4 is not a
compile error in the stub build and not a linker error at load — it is a register/stack mismatch at
call time.

### Biggest single gap

Not a missing feature — a **missing ABI contract**. The three APIs our renderer and DSP path depend
on (`libgf.so.1` 336 exports, layermanager 75, `libdspipc.so` 80) have **no headers in the SDK and no
vendor documentation**, so their prototypes exist only as hand-written C in our tree. That makes
them the only place where a typo compiles, links, loads, and then corrupts the stack on the car; the
exclusive-overlay failure we already hit is exactly this class of failure. Secondary gap: **no
SHA-256 on the unit**, which the package-receipt design already requires — that one is a 150-line
fix.
