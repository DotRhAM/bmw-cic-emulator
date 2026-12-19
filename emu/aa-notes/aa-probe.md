# First Android Auto probe in the emulator (aa-feasibility §D) — 2026-12-18

Emulator only; the car was not touched. Labels: **proven** = from a logged emulator run named here or a file;
**inferred**; **untested**. The AA head-unit cert/key were copied by path only (CLAUDE.md §6.3 exception);
their contents were never opened, printed or logged. Upstream install scripts were not run.

## 0. Result

The **unmodified** AAPlugin 1.1.2, built with our SDK, loads into the car's real HmiMain with the full CIC
stack running; its autoconnect presses Connect; libcicaa connects to io-usb and reaches
`Waiting for phone on USB...` → `No phone` after 30 s, then autoconnect retries every cycle. The main menu is
pixel-identical to the no-plugin baseline. **Proven, 2/2 runs** (`aa-rhA2`, `aa-rhA3`).

## 1. Build (`emu/aa/build.sh`)

- Reimplements upstream `tools/build.py` compile/link lines for `libcicaa.so` and `AAPlugin.so` only
  (no cicaalive, dspload, aapsplash). Plus `aadl` (our 20-line dlopen diagnostic, `emu/aa/aadl.c`).
- mbedTLS: `third_party/mbedtls-3.6.7` = `github.com/Mbed-TLS/mbedtls` at **068ff080b369adfac81509f9b57b2afabaf82dc5**,
  the commit pinned by the AA repo's submodule (`git ls-tree HEAD third_party/mbedtls`; = tag v3.6.7). Generated
  sources are in the tree at that commit; the `framework` submodule is not needed. Upstream's
  `patches/mbedtls-3.6.7-x509-utc-offset.patch` is applied to a copy in `emu/aa/build/patched/`. 0 mbedTLS warnings.
- **Compiler: identical version.** Container `ntosh-gcc-3.3.5` reports `3.3.5 (qnx-nto)`, the version upstream
  names; ours is the Linux-hosted build, theirs the win32/cygwin one. Same flags. Only diagnostic: the known
  `__movstrSI12_i4` libc note (upstream filters it too). Byte-identity with an upstream release binary: untested
  (no release binary in the clone).
- Outputs (proven): `AAPlugin.so` 79,016 B, NEEDED libAppFramework.A.so / libCoreFramework.A.so / libecpp-ne.so.4 /
  libc.so.2, exports `pluginAppInfo`; `libcicaa.so` 316,768 B, NEEDED libusbdi.so.2 / libasound.so.2 / libc.so.2.
  ~75 s per full build.

## 2. Staging (`emu/aa/run.sh`, guest script `emu/m4/etc/aa.sh`)

- Image `cod-aa-NAME` = `us-best.args` + extra mkcod args, via `M4V_EXTRA`:
  `Plugins/AAP/{AAPlugin.manifest,AAPlugin.xml}` (upstream, unmodified) + our `AAPlugin.so`;
  `etc/aa/{libcicaa.so,hu.crt,hu.key}`; car `sbin/io-usb` (carved from fs0p2 ImageFS at 0x4de000/0x1e02b, same
  bytes as `$TMPDIR/opencode/boot/p2/sbin/io-usb`), car `lib/libusbdi.so.2`, `lib/libasound.so.2`,
  `lib/dll/devu-ohci.so` (byte-identical to the fs0p2 copies, `cmp`); `usr/bin/aadl`.
- `aa.sh` = `m4v.sh` + before HmiMain: `ln -sP /dev/shmem/hbdebug /mnt/hbdebug`, copy `/etc/aa/*` to
  `/mnt/hbdebug/aap/`, `touch logs.on` (+ `autoconnect.on` unless `AA_NOAUTO=1`), `io-usb $IOUSBARGS &` (no `-d`:
  no host controller). `/dev/fs0p0` guard kept. No cicaalive, no dspload, no DSP image: nothing touches a DSP.
- Two staging facts (proven, run `aa-rhA1`):
  - `/dev/shmem` has **no mkdir** (`Function not implemented`), but names containing `/` create implicit dirs, so
    `cp`/`open(O_CREAT)` under `/mnt/hbdebug/aap/...` work; AAPlugin's own `mkdir(logs)` fails harmlessly.
  - `M4V_EXTRA` entries are 0444 and unaligned. Executables and shared objects must be **0555 + 4 KiB aligned**
    (as `m4seed.json`): otherwise `io-usb` fails with `Invalid argument` and AAPlugin's `dlopen(libcicaa.so)`
    fails silently (autoconnect every 2 s, no `cicaa.log`). `run.sh` patches the spec and rebuilds.
    That dlopen failed because of the unaligned deps is inferred (the fix made it work; not isolated further).

## 3. Runs (emu/run/, 120 s after HmiMain launch, shots at 45/80/120 s)

| Run | Coding | Plugin | Result |
|---|---|---|---|
| `aa-rhA1` | us-best + REMOTE_HMI aktiv | aa | plugin loaded + profile + autoconnect; io-usb not started, libcicaa not loaded (staging bug above) |
| `aa-rhA-none1` | same | none | baseline: menu md5 `2d05904a16be7e76ecee4a3afa7de684` at 45/80/120 s |
| `aa-rhA2` | same | aa | **PASS** all criteria |
| `aa-rhA3` | same | aa | **PASS** all criteria |
| `aa-rhN1` | us-best (nicht_aktiv) | aa | negative control **PASS** |

Per criterion (rhA2 and rhA3, proven; files `emu/run/m4-consolecod-aa-rhA{2,3}.log`, `cod-aa-rhA{2,3}.res`):

1. OTF `Plugin: /usr/Hmi/data/ro/Plugins/AAP/AAPlugin.manifest`, `Found plugin: AAPlugin`, `OK: AAPlugin (0)`,
   `Integration of application 21 (AAPlugin) took 1453–1503 ms and 524288 memory.`
2. HmiMain alive at 120 s (`pidin -p HmiMain`, same pid); menu md5 `2d05904a…` at 45/80/120 s = no-plugin baseline
   (and = the NopPlugin-era baseline). `emu/run/m4-shotcod-aa-rhA3-120.png`.
3. `hmi_profile.txt` = `B1107-501-1123S (F30 Rev 76617)`: D26's static 47/47 fingerprint match is now a
   **run-time match on the identical HmiMain**.
4. `plugin.log`: `GPS data update=1`, `CIC language data update=1`, `autoconnect`, `keys mfl hook=1`,
   `keys panel hook=1`, `keys voice button hook=1`, `=== AA session ===`, `DSP image missing (reinstall)`;
   repeated `autoconnect` / `=== AA session ===` every ~32 s.
   Note: at the first Connect the plugin **patches HmiMain vtable slots** for MFL/panel/voice keys (in RAM) — on
   the car that happens 10 s after boot whenever `autoconnect.on` exists.
5. `cicaa.log`: `=== libcicaa 1.1.2 ===`, `STATUS Waiting for phone on USB...`, `USB usbd_connect rc=0 (ok)`,
   `AA: connect the phone (30/20/10 s)`, `USB no accessory after 30 s`, `STATUS No phone`,
   `RESULT no Android Auto phone detected` (3 cycles per run). `usbd_hcd_info` line absent (no controller).
   io-usb alive (`pidin -p io-usb`: 2 threads). `aadl` in rhA3: `dlopen … OK`.
6. Negative control `aa-rhN1`: `Error: Plugin is not allowed` / `Loading of plugin failed: AAPlugin`; no
   `hmi_profile.txt`, no plugin log (create never ran); menu md5 identical.
7. No crash in any run (HmiMain never died before the first frame), so the boot-loop case did not occur here.

## 4. Stretch: reaching the plugin page — not reached

- Run `m5-run.py --ifs ../ifs/out/cod-aa-mm.ifs --guest 'ksh /etc/aa.sh' --tag aa-mm --script ../aa/mm-walk.txt`
  (image = rhA config; `mm-walk.txt` first sends the `nm_bootstrap` telegrams of m5-run.py, which `--script`
  mode does not send by itself; without them input is ignored: proven, runs `aa-mm` (first attempt) and `aa-nomm`).
  Log `emu/run/m5-aa-mm-walk.log`, shots `emu/run/m5-aa-mm{0..8}-*.png`.
- **Proven:** with AAPlugin loaded and its MFL/panel/voice key hooks installed (plugin.log, before the first input),
  iDrive still works: click opens CD/Multimedia, rot moves the highlight. The list is the same as with NopPlugin:
  Music search / Current playback / Top 50 / `Please wait…`; the highlight stops at Top 50 (`m5-aa-mm4-rot2.png`).
  **No "Android Auto" row** within 6 detents and 60 s.
- Inferred: the `Please wait…` row is the source/app list that never gets its data in the emulator (no media
  FBlock answers), and `applicationType="Multimedia"` plugin apps are listed there (README: Multimedia → Android
  Auto). Next: find which MOST FBlock/Fkt fills that list (OTF around opening Multimedia) and answer it in
  fake-mtp, or find the RHMI list model for plugin apps in HmiMain (CAppManager → Multimedia menu).

## 5. Next (in order, from aa-feasibility §C)

1. Transport: T1 hostpipe (QEMU MMIO FIFO + `-chardev socket` to the phone's head-unit server, TCP 5277) with an
   `aa_transport_t` on `/dev/hostpipe` in a libcicaa variant → stages 1–4 (version, TLS with the repo cert,
   service discovery). T1-cheap (SM501 UART at 16550) for stages 1–5 only.
2. V1 ring tap of `/cicaa_live` to a host window (stage 7 with a picture).
3. Input page (§4/§6), then V2 + the CPxyVideo route.
