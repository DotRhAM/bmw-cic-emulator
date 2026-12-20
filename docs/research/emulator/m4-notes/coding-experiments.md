# Coding experiments: US best-evidence coding and menu-entry gates (2026-12-18)

Labels: **proven** = seen in a logged emulator run this session (artefacts `emu/run/m4-shotcod-*`, `emu/run/m4-consolecod-*.log`, `emu/run/cod-*.res`), **inferred**, **untested**.
ALL coding here is **synthetic** (not car data; real Cod_Master is in no dump). Output dirs are `emu/m4v/coding/out/synthetic-<name>/` with a `SYNTHETIC.txt` marker (review G6).
Display driver used for every run: snapshot `emu/m4v/coding/out/snap/devg-qsm501.so` (md5 prefix 9bd1694d, copy of emu/m4v/build at 14:15 on 12-18; qsm501.conf and m4v.sh snapshotted too), so all pictures are like-for-like. `APIX_CID` is NOT shipped in these images (the car has none, G4); no run with it was made, so the effect of dropping it vs. serving it is **untested** (no difference seen in the menu versus earlier APIX_CID runs, but those had other differences).

## Tooling (new, all under emu/m4v/coding/)
- `us-best.args`: the named generator invocation (below). `mkcod.py NAME ARGS [--queue F]` builds coding + image `emu/ifs/out/cod-NAME.ifs` (spec `emu/ifs/cod-NAME.json`), without APIX_CID, with the snapshot driver. `run.sh NAME [extra args]` builds and boots it (2 shots, 45 s and 80 s; 3 parallel runs under load are too slow, use 2) and dumps the OTF log.
- `bisect.py` (ddmin over the 401 active two-valued features, pixel-band detector `rows.py`), `filterqueue.py` (own MOST-registry variants; default queue untouched), `pngamp.py` (crop + gain, used to read the near-black top row).
- Reproduce final: `cd emu/m4v/coding && ./run.sh usfinal` -> `emu/run/m4-shotcod-usfinal-80.png` (= `emu/run/cod-us-menu.png`).

## Results
1. **BAUREIHE: 0x0d is right, 0xdf is wrong (proven).** A/B on the same image (runs `bdf` = 0xdf, `b0d` = 0x0d, `b00` = 0x00):
   - 0x0d: OTF `VehicleDatabaseSubsystem::init: opened vehicle DB </hbp/rw/ResDB.vehicle-f13-76617>`, no ResDB errors.
   - 0x00: `Missing file: /hbp/rw/ResDB.vehicle-unbekannt-76617` then a copy of `ResDB.vehicle-argb8888-unbekannt` (variant = unbekannt).
   - 0xdf: neither line appears (no alias matches, so no vehicle DB is opened) and the log fills with `ResDB debug: fatal, could not read database header`, `PeerDatabase.h:201 !"could not initialize"` assertions and `getBitmapStream() failed id:0x1200d9a5/a7/a9...` (failed bitmap loads). The menu looks the same (`cod-proof-baureihe-0xdf.png` vs `-0x0d.png`), which is why 0xdf seemed to work. Cause of acceptance: it is not accepted, it is silently tolerated (the byte is non-zero, so the variant check passes; the F13 DB is simply never opened) - **inferred** from the missing open line. Both generators fixed to 0x0d: `firmware/tools/mkcoding_v.py` line 44, `emu/m4/mkcoding.py` line 11. Correction entry for coding-review §1.2/§3.2, hmimain-boot item 8, cafd.md: BAUREIHE=F13 byte is 0x0d (docs/ not edited per instructions).
2. **Language (proven).** With LANGUAGE_2/3 = spanisch_us(16)/franzoesisch_can(15) the OTF log says `Language 16 / 15 not supported by the text DB`, `(1U < uNumLanguages) assertion`, `Language 3 not available, will use 1 instead` -> German UI. This build's text DB supports at least deutsch(1), english_us(3), spanisch(4), franzoesisch(6). With LANGUAGE_2=spanisch, LANGUAGE_3=franzoesisch: no assertions, `setDBLanguage (0 -> 3)`, whole menu English ("Telephone, Contacts, Vehicle Info, Settings", runs `langA/langB/usfinal`). So the earlier "English not working" was a bad second/third language, not the registry.
3. **CD/Multimedia (Entertainment) entry: not gated by coding (proven).** It is the TOP row of the main menu, present even in the baseline-only coding (run `zero`, `cod-proof-top-row-present-in-zero-coding.png`). Its label is drawn near-black on the black cursor overlay; amplified x10 crop reads "CD/Multimedia" (`pngamp.py`). So it never was missing; it is the row the user identified as the selected element with the transparent overlay. Its music-note picture is the left-side image. No MOST peer needed (present with zero coding and default queue). CDMM_DVD_SINGLE/CDMM_ES made no visible difference to the menu (untested whether they change the CD/Multimedia sub-menu).
4. **Kontakte: ADRESSBOOK alone (proven).** Off (`us1`, `kM`): no row; on (`kA`): "Kontakte" row between Navigation and Fahrzeuginfo. **MACRO_PIM** alone: nothing (`kM`); with ADRESSBOOK it REPLACES Kontakte by "Office" (`kontA`). No MOST peer needed: queue variants without FBlocks 50,51 (telephone, phone book) gave the identical menu (`finNP`).
5. **ConnectedDrive (the old "BMW Dienste"): CONNECTED_DRIVE + ONLINE_BROWSER_LIVE together (proven).** ddmin from all 401 active features (67 runs, `emu/m4v/coding/bisect-cd.log`) -> minimal set {CONNECTED_DRIVE (HMI 56 mask 0x40), ONLINE_BROWSER_LIVE (Telefon_Telematik_Online 39 mask 0x08)}; each alone does not show the row (final two removal tests `bis65`, `bis66`), both do (`fin`). ENT_ONLINE, SL11_BMW_ONLINE, ONLINE_SERVICES, A4A are NOT needed (ENT_ONLINE was dropped by ddmin; the earlier 5-flag run `dienB` lacked ONLINE_BROWSER_LIVE). Label in this build: "ConnectedDrive". No MOST peer needed: identical menu with FBlocks 40,44,24,03,15 removed (`finNA`).
6. **PHONE_TYPE (proven for the menu only).** combox (6) and tcu_us_sa639 (2) give the identical menu (Telefon present; `tcuus`, `finTCU`). Phone behaviour beyond the menu (pairing, SOS/TCU functions) was not tested, **untested**; SA639 vs combox stays undecided by evidence. us-best keeps combox (old assumption); a TCU variant is not distinguishable by the menu.
7. **NAVI_VARIANTE us vs ece, COUNTRY etc.:** menu rows are the same for ece and us (Navigation appears in both; `ece` vs `us1`). The US coding visibly changes: wide-display layout (DISPLAY_VARIANTE=breites_display gives the right-hand "Entertainment Details" pane and clock field), nothing else visible in the menu. Other effects (units, speed locks, options) not examined.
8. Old negative results re-labelled: "ENT_ONLINE/SL11 alone does not add BMW Dienste" is now explained (needs CONNECTED_DRIVE + ONLINE_BROWSER_LIVE); "no Entertainment entry" was a misreading (top row).
9. Not done: the 0xdf runs `us1, zero, ece, kontA, dienB, tcuus(1st)` used the wrong BAUREIHE byte; the conclusions drawn from them were re-confirmed with 0x0d (`kA, kM, allC, fin*`). PSdZ cannot supply bytes (CAFD encrypted, cafd.md); I did not use cafd2coding.py.

## Final coding `firmware/profiles/f13-us/coding.args` (SYNTHETIC; byte 7 of System_Adjustment = 0x0d from the generator baseline)
| feature | value | evidence | confidence |
|---|---|---|---|
| BAUREIHE | F13 (0x0d) | ResDB.vehicle-f13 on the car; A/B above | car evidence + proven code path |
| PRODUKTLINIE | l6_w | product-line error gone (m4) | experiment |
| COUNTRY | us | slog collation US, en_US links, NA nav packages | review inference (medium-high) |
| NAVI_VARIANTE | us | NA nav packages mounted | review inference (medium-high) |
| LANGUAGE_1 | english_us | en_US speech/collation | review inference (medium); works (English UI) |
| LANGUAGE_2 / _3 | spanisch / franzoesisch | none; must be languages the text DB has (16/15 are not) | experiment-only |
| RADIO_COUNTRY | us | market | review inference |
| RADIO_SDARS | aktiv | Sirius tuner process live | review inference (car software evidence) |
| SDARS_IN_EXBOX | inbox | srv-siriustuner runs on the CIC | review inference (medium) |
| PHONE_TYPE | combox | phone FBlocks on ring; SA639 equally plausible | assumption |
| DISPLAY_VARIANTE | breites_display | 1280x480 registered | car evidence (display) |
| CDMM_DVD_SINGLE, CDMM_ES | aktiv | DVD drive, Gracenote/music DB present | review inference; no visible effect |
| ADRESSBOOK | aktiv | gates Kontakte | experiment-only (menu); car has phone book FBlock 0x51 |
| CONNECTED_DRIVE, ONLINE_BROWSER_LIVE | aktiv | gate ConnectedDrive; RHMI cache on car | experiment-only |
Left unset: MACRO_PIM (turns Kontakte into Office, no evidence), ENT_ONLINE/SL11/A4A etc., USB/BT audio, ASSIST, CDMM_CHANGER, RADIO_IBOC, TVM.

## Open
- Top-row translucency (alpha 0 overlay) is the display agent's problem; the label is readable only by amplification.
- Entry-order/"Office vs Kontakte" on a real US car: unknown; only the real Cod_Master settles it.
- Sub-menu content of CD/Multimedia and Radio under CDMM_* flags not examined.
