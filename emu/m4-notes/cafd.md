# CAFD (PSdZData coding data) for the CIC: what could and could not be decoded (2026-12-18)

Labels: **proven** = from a file / real command output this session; **inferred**; **untested**.
Analysis only. No car access. `private/dumps/` untouched. No VIN/cert/key/FSC content below (paths only). Nothing committed.
Artifacts: `emu/m4v/coding/cafd/` (tool, model, rules, outputs), raw CAFs in `third_party/downloads/psdz-cafd/` (local, uncommitted).

## 0. Headline

1. **The PSdZData `.caf` files are encrypted; I could not decode the rules or defaults (proven).** All 110
   `cafd_000000f9.caf.*` files in v4.51.11 (and by the same listing sizes in v4.40.21) are XML wrappers
   `<caf isEncrypted="true" isNormalized="true" isCompressed="true" version="01.01.07|01.02.00|01.03.00">` around a
   base64 **CMS EnvelopedData** blob: one RSA-1024 key-transport recipient (issuer CN `FZGSec-CA`, under BMW's fzg-pki),
   content cipher AES-128-CBC (checked with `openssl asn1parse`). Decrypting needs the recipient's **private key**.
   `psdzdata/security/` (v4.40.21 listing: `sec_auth_l3/l4`, `sec_ncdkeys`, `sec_transkeys`, `sec_keyreference`,
   `sec_certificates.pem`, `sec_security.lic`) is for diagnostic security access / NCD signing, not CAF decryption
   (inferred from names; I did not extract or open them). The PSdZ/E-Sys host decrypts CAFs internally; that key lives in
   BMW software. I did **not** go looking for it in the ISTA/E-Sys installs (extracting a vendor private key is
   outside this task's remit and CLAUDE.md §6.3/§7 posture). **Decision for the user**, see §6.
2. **No `cafd_000000f8` exists in either archive (proven).** v4.51.11: 110 x f9 (plus 8 x f5 and the rest); v4.40.21:
   110 x f9. Same 110 versions in both (004.010.005 .. 007.056.119), same sizes.
3. **HmiMain's own table already is the decoded parameter list of f9 006.008.004** (names, block, first offset, mask,
   value aliases, ids; 630 features, 1985 records). I exported it to JSON. What it lacks: defaults and the FA/VO rules.
4. **Correction to `coding-review.md` (proven from the static record): BAUREIHE=F13 is value 13, byte `0x0d`, not
   `0xdf`.** Record `0x091cd0b4`: word3 = `0x0dff` = (value 0x0d << 8) | mask 0xff; id 0x755; alias `va_BAUREIHE_F13`.
   F10 = 0x0a, F01 = 0x01 follow the same pattern. `0xdf` looks like a misreading of `0x0dff` (hmimain-boot.md item 8 and
   coding-review §1.2/§3.2 repeat it; the generator baseline `setv('System_Adjustment',7,0xff,0xdf)` still writes it).
   With 0xdf no BAUREIHE alias matches (mask 0xff, values max 131). Why the emulator "worked" with 0xdf is unexplained
   (maybe only PRODUKTLINIE mattered, or another path keys on the nonzero byte): **untested**. Cheap test: rerun with
   `0x0d` and watch `Missing file ...unbekannt` / `ResDB.vehicle-f13-*`. Append this as a correction entry (CLAUDE §8);
   I have not edited coding-review.md.

## 1. Car's CAFD id/version (step 1)

- `fs0p6` / `private/dumps/live-ftp-20261215/mnt/logistics/`: entries `SVK02/04/05/06` hold `000000F8.bst` (512 B), plus 396/512 B
  `.bst` for the other SWE ids and an 8-byte `20101000.bst` style. Layout is signature-wrapped: 12-byte header, 128-byte
  block, short trailer, 0xFF padding (proven by hexdump). `000000F8.bst` starts `06 00 00 03`; the first byte 0x06
  differs from the SWFL-like entries (0x08) which fits "process class 6 = CAFD" (**inferred**). The trailer text
  (`0202JP0`) is not decodable as a version. **The car's CAFD version is not recoverable from these files (proven by
  inspection); only its id F8 is (inferred from the name).**
- HmiMain's table = `0_F01_001_cafd_000000f9_006_008_004.fdl` (proven earlier). Closest archive versions:
  006.008.005 (nearest), .010, .105, .107, .155, .205, .207, .218; 006.003..006.009 are all present; **006.008.004 itself is
  absent**. All are encrypted, so nearness is moot for now.
- Whether the car's "F8" and HmiMain's "F9" differ in content is **untested** (a CAFD id covers one HU family; F8 vs F9
  may be an ECE/US or navigation-generation split; unknown).
- Extraction cost, measured: v4.51.11 `swe/cafd/cafd_000000f9*` sits at ~12.57 GB of the solid stream; one pass took
  **107 s**; v4.40.21 offset would be ~17.03 GB (~110 s). Copy on the laptop: `/tmp/psdz-cafd/psdzdata/swe/cafd/`; on the Mac:
  `third_party/downloads/psdz-cafd/` (110 files, 6.4 MB). Listing of 4.51.11 at `wsl:/tmp/psdz-check/list451.txt`.

## 2. What the CAF file is (step 2) and what is NOT decoded

Proven: wrapper attributes and CMS structure above; encrypted size ~47.5 KB for a 66 KB file. Compression + normalisation
flags imply the plaintext is a compressed, normalised coding description (**inferred**; plaintext never seen).
Not decoded: block table, parameter defaults, FA/VO expressions. I know of public descriptions of the FDL/CAFD
content from memory, but I cannot verify any structural claim against bytes, so none is repeated here as fact.
Cross-check against HmiMain's table: **not possible** (nothing to compare; the table is the only decoded view).
Block ids 0x3000..0x3005 -> HMI, ExBox, Audio_System, Telefon_Telematik_Online, System_Adjustment, APIX (inferred in
coding-review §1.3; the table's block order matches). Features per block (proven count): HMI 249, Telefon_Telematik_Online 132,
ExBox 103, Audio_System 74, System_Adjustment 41, APIX 29, CAF_ID/SIGNATURE 2.

## 3. The tool (step 3)

`emu/m4v/coding/cafd/cafd2coding.py` (restricted Python expressions; no `eval` of arbitrary code):

| command | does |
|---|---|
| `inspect FILE.caf` | prints wrapper facts; exits 3 on encrypted. Does not decrypt. |
| `build --order O.json --rules R.json --out DIR` | writes HMI, ExBox, Audio_System, Telefon_Telematik_Online, System_Adjustment, APIX, CAF_ID (zeros; real content unknown) + `manifest.json` (+ `SYNTHETIC.txt` if the order is marked assumed). **`APIX_CID` is not emitted** (car has only `APIX`, review G4). |
| `build --defaults-only` | only identity: BAUREIHE from the order and PRODUKTLINIE=l6_w. **This is not a CAFD default set**: CAFD defaults are unknown, all else is zero. |
| `deps --rules R.json` | lists FA fields and SA codes the rule set reads |
| `export-params OUT.json` | regenerate the model from `analysis/hmimain/HmiMain.elf` via `mkcoding_v.py` (import only; shared file not modified) |

Placement is HmiMain's rule (value << ctz(mask) at the FIRST offset). `params-f9-006-008-004.json` = the model. If the
user later supplies a decoded CAFD/FDL, only the rules file (and, if the layout differs, the params) needs replacing;
a reader for the plaintext FDL format was **not** written (format unseen).

## 4. FA dependencies (step 4a). All **inferred** from feature names / aliases, not from CAFD rules

- **Series** (`BAUREIHE`, 57 values E60..F35/RR; `PRODUKTLINIE`; `MODELL` = brand letter B/M/R, value 66='B' for BMW).
- **Type key**-driven (drivetrain/body): `TYP_LENKUNG`, `GETRIEBETYP`, `TYPE_OF_FUEL`, `ZYLINDERZAHL`, `HYBRID`, `BEV`,
  `ANTRIEB`, `BAUART`, `MDRIVE*`, `IHKA_VARIANTE`.
- **Market / L-code / country**: `COUNTRY` (11 values, us=11), `NAVI_VARIANTE`, `RADIO_COUNTRY`, `DAB_LAENDERVARIANTEN`,
  `LANGUAGE_1..3`, `EINHEITEN_*`, `DATUMSFORMAT_*`, `AREA_CODE_DVD`, `SWT_ARABIC`.
- **SA / option codes** (feature -> option): navigation (`NAVI_*`, `SL15/16/17`), Sirius (`RADIO_SDARS`, `SDARS_IN_EXBOX`),
  DAB/TV (`RADIO_DAB*`, `TVM_VARIANTEN`), audio system (`AUDIO_SYSTEM_CIC` stereo/hifi/top_hifi/M individual), head-up
  display (`HEADUP_DISPLAY`, `HUD_*`), night vision, rear-seat entertainment (`RSE*`), USB/Bluetooth/AUX/DVD (`CDMM_*`,
  `USB_AVAILABLE`), online/ConnectedDrive/apps (`ENT_ONLINE`, `CONNECTED_DRIVE`, `SL11_BMW_ONLINE`, `ONLINE_*`, `A4A`),
  telematics/assist/eCall (`ASSIST*`, `ECALL*`, `TELEX`), driver-assist displays (`PDC`, `RVC_CIC`, `RPA_CIC`,
  `LANE_*`, `SPEEDLIMIT_INFO`, `ACC_*`), display type (`DISPLAY_VARIANTE`).
- **The only SA numbers proven by the table**: `PHONE_TYPE` aliases `tcu_ece_sa633` (1), `tcu_us_sa639` (2), `mulf_sa644`
  (3); the others are `inbox_champ2`, `becker_inbox`, `combox` (6), `inbox_entry` (7), `no_phone`. Interesting: a US car
  with a factory telephone option would be `tcu_us_sa639`, not `combox` (the proposed value is an unverified guess).
- Exact SA numbers and the Boolean structure: only the decrypted CAFD (or ISTA's feature tables) can give them. `deps`
  on the shipped rules lists what the *assumed* rules read: FA fields `series`, `market`; SA codes 609, 6FL, 6AK and the
  placeholders X-SDARS/X-COMBOX/X-WIDE-DISPLAY/X-DVD-DRIVE/X-ONLINE. 609/6FL/6AK are option numbers from memory
  (untested); every `X-*` is a placeholder token, not a BMW code.

## 5. Assumed-US output (step 4b) and comparison (step 5)

`emu/m4v/coding/cafd/out-assumed-us/` (with `SYNTHETIC.txt` and `manifest.json`), made from `order-assumed-us-f13.json`
(F13, US, assumed SA list) + `rules-assumed-us.json` (a transcription of coding-review §3.2). **SYNTHETIC/ASSUMED; the
rules are not CAFD-derived**, so agreement with §3.2 is by construction, not confirmation. `out-defaults-only/` = identity only.

Byte-level difference vs `us-best.args` built by `mkcoding_v.py` (proven by diff): the tool equals it plus the extra §3.2
rows (CDMM_USB, USB_AVAILABLE, CDMM_AUX_HU, ENT_HUDRIVE_INSTALLED, USB/BT audio, ENT_ONLINE/CONNECTED_DRIVE/SL11/ONLINE_SERVICES/A4A);
`us-best.args` has only 12 flags and the 0xdf baseline. The only conflict is **System_Adjustment[7]: 0xdf (generator) vs
0x0d (tool, from the table)**, see §0.4. `coding-experiments.md` does not exist yet, so no comparison with it.
Worth noting for the experiments: `PHONE_TYPE` has a US factory alternative (SA639), and COUNTRY `kanada` (4) vs `us` (11).

## 6. Getting the real answer (step 4c; options for the user)

Offline, no car touch:
1. **Decode with the user's own tooling**: E-Sys (or ISTA/PSdZ) loads these CAFs with its built-in key. Ask it to export
   the CAFD/FDL for `cafd_000000f9` 006.008.x as readable text (the FDL editor / coding-data export; exact menu path
   **untested from here**). A decoded dump gives defaults + rules; then rewrite `rules-*.json` from it.
2. **Supply the real FA** as the E-Sys vehicle-order file (`FA` XML) or an ISTA vehicle-order export, and, best, the
   car's coded NCD/FDL from an earlier E-Sys session if it exists (it carries the actual Cod_Master bytes; coding-review §2).
   Put them under `third_party/downloads/` (uncommitted); `order.json` needs only series, type key, market/country, SA list: do **not** pass
   the VIN.
3. If the user explicitly wants key-based decryption of the CAFs outside E-Sys, that is a separate decision (it means
   obtaining a vendor private key from installed software); I did not do or try it.

Later, read-only on the car (**not run**; user present; parent only): the FA is held by the gateway, and the CIC answers
UDS over the same HSFZ path as `probes/hsfz_uds.py`. Class per CLAUDE §2: **READ-ONLY** (ReadDataByIdentifier / FA read, no
write, no session change beyond default). The exact DID/service for the FA is not verified in this repo; the repo
only has the CIC's SVK DIDs (F101/F102/F104/F105, FINDINGS App. B). Expect it to include the VIN: keep output local.

## 7. Open items / follow-ups

- Correction entries: BAUREIHE F13 = 0x0d (coding-review, hmimain-boot item 8, `mkcoding_v.py`/`mkcod.py` baselines).
- Test 0x0d vs 0xdf in the emulator.
- Get a decoded CAFD (or the car's NCD) -> replace the assumption rules; only then are "defaults" and SA numbers real.
- Car's CAFD version/F8-vs-F9 remains unknown.
