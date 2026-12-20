# Android Auto in the emulator, triggered by the plugin mechanism: feasibility (2026-12-18)

Static analysis only. QEMU was not run, the car was not touched, and no third-party script was run.
No certificate or key file was opened. Labels: **proven** = read from a file or from a logged emulator
run named here; **inferred**; **untested**.

Sources: `third_party/bmw-cic-androidauto` (local, HEAD `79cc3bc` 2026-12-13); `third_party/bmw-cic-mmi` (cloned
`--depth 1` today, HEAD `8fbff78` 2026-12-18 15:59, never commit); `emu/plugin-notes/plugin-loop.md`;
`docs/AA-INTEGRATION-BLUEPRINT.md`, `docs/F13-PROFILE.md`, `docs/LEDGER.md` (D26, B23, B29, B30),
`docs/PXY-VIDEO-SERVICE.md`, `docs/CIC-VEHICLE-NETWORK-REVIEW.md`, `docs/EMULATION-AND-DEV-LOOP.md` §1a;
`private/dumps/runtime-20261217/pci-v.txt`; `analysis/boot/ifs-directory-listing.txt`; `emu/qemu-src/hw/sh4/r2d.c`.

## 0. Short answer

Yes, we can start now. The first useful probe needs **no new emulator hardware**: put AAPlugin into the
emulator image exactly as NopPlugin was put there, then let its built-in autoconnect run Connect.
The expected end state is libcicaa saying "Waiting for phone on USB..." (untested).
This also rehearses AAPlugin's `create()` against the car's own HmiMain, which is the boot-loop
question G2 cares about.

Getting further (a phone session, video, audio) needs, in order: a byte transport to a phone, a
host-side substitute for the DM642 video DSP, and the HMI video route. None of these exist in the
emulator today.

## A. How each project installs and starts itself

### A.1 Local `bmw-cic-androidauto` (AAPlugin 1.1.2, PolyForm Noncommercial 1.0.0, josemalm32)

| Item | What it does | Ref |
|---|---|---|
| Mechanism | **A manifest HMI plugin**, the same mechanism we proved: `Plugins/AAP/AAPlugin.manifest` names `AAPlugin`, type `App`, absolute `<file>`, `<autoStart>true</autoStart>`, MOST pluginAppConnector id 0, `DescFile` absolute. Exports the 20-byte `pluginAppInfo` = `{0,0,0, aap_create, aap_destroy}` | `src/plugin/AAPlugin.manifest`, `AAPlugin.cpp:1591-1598` (proven) |
| Flash files | `/mnt/EFS_RO/Hmi/data/ro/Plugins/AAP/{AAPlugin.so,.xml,.manifest}` | `installer/copie_scr.plain.sh` §2b (proven) |
| HDD files | `/mnt/hbdebug/aap/{libcicaa.so, cicaalive, dspload, hu.crt, hu.key, dvd_dm642_aa.bin}`, plus settings, `logs/`, `hmi_profile.txt` | `src/common/aap_paths.h` (proven) |
| Optional | `/mnt/hbuser/*/ro/Plugins/AAP/{xml,manifest}`, used by an alternate HmiMain started with `-ro=` | installer §2c (proven) |
| Installer | An encoded `copie_scr.sh` on a USB stick, run as root while the CIC boots. It does `mount -uw /mnt/EFS_RO`, copies, `mv -f` over existing plugin files on update, deletes a legacy `Plugins/CMD`, `mount -ur`, then **`dspload sysreboot`** (`sysmgr_reboot`) if anything changed | installer (proven) |
| Boot hooks | No `starter.cfg` edit and no `START_*` flag. Boot persistence is the plugin directory itself (HmiMain scans it at every boot) plus `<autoStart>true`. With `autoconnect.on` present (off by default), Connect is pressed automatically 10 s after plugin start | `AAPlugin.cpp:907-990` (proven) |
| `create()` work | Registers handlers, `location_init`, `iba_profile_select()`, which reads HmiMain code at 47 fingerprint addresses and **writes `/mnt/hbdebug/aap/hmi_profile.txt`**, `iba_capture_pu()`, then starts an aux thread polling every 100 ms. No USB, DSP or spawn at create | `AAPlugin.cpp:1545-1575, 353-361, 866-873` (proven) |
| On Connect | `dlopen(/mnt/hbdebug/aap/libcicaa.so)` → `cicaa_start()` (worker thread) → poll thread runs `dsp_patch_ensure()` (spawns `dspload linked/on`: a RAM-only `pathmgr_symlink` over `dvd_dm642.bin` plus a `devctl` DSP reboot) → on first video, spawns `cicaalive` and builds the native HMI video and audio route | `AAPlugin.cpp:1131-1181, 1210-1245, 654-665` (proven) |
| Phone transport | **USB only.** libcicaa is an io-usb client (`libusbdi`, `usbd_connect`). It switches the phone to AOA (`18d1:2d00/2d01`), then uses bulk IN/OUT. No Wi-Fi or TCP. The protocol layer `aa_session()` takes an abstract `aa_transport_t {send, recv}`, so another transport is a small, contained change | `libcicaa/aa_usb_qnx.c`, `aa_core.h:17-34`, `cicaa.c` (proven) |
| TLS | mbedTLS 3.6.7; the HU is the TLS client. Needs `hu.crt` and `hu.key`. **Not shipped by the project** (the user supplies them). The local clone nevertheless contains `certs/AAHU.CRT` and `certs/AAHU.KEY` (path only; not opened). Without the files the worker stops at "AA certificate missing" **before** the USB wait | `cicaa.c` worker (proven) |
| Video | H.264 from the phone → shared-memory ring `/cicaa_live` → separate process `cicaalive` → `libdspipc` → **the car's TI DM642 DSP** (stock decoder; the three RAM patches raise the 720 px limit and remove a late-frame drop) → video-in → layer CID 28. HmiMain's `CPxyVideo*` services route source 8 to sink 1 | blueprint §3.1, §4.1, `DSP-PATCH-ANALYSIS.md` (proven) |
| Audio | Default "BT Audio": no AA audio over USB. "AA Audio": AAC → `/cicaa_audio` → cicaalive → DM642, with audio connection `0xC4`. Microphone and voice: io-audio `FACBMIC` / `FABSDS`, connection `0x31` | blueprint §4.2 (proven) |
| Input | The plugin's terminalUI page (210) handlers take iDrive rotary, push and directions and pass them to `cicaa_input`. It also hooks steering-wheel and voice keys by patching HmiMain vtable slots (fingerprint-checked), at the first Connect | `AAPlugin.cpp:1500-1540` (proven) |
| Build | Windows QNX Momentics 6.3 `ntosh-gcc-3.3.5`; link-only stub libraries from symbol lists. mbedTLS is a submodule, **empty in our clone** | README, `tools/build.py` (proven) |
| Our build | Profile `B1107-501-1123S (F30 Rev 76617)` is **our HmiMain**: 47/47 fingerprints match the `fs0p2` carve, the padded SHA-256 matches. The emulator runs that same carve | LEDGER D26, `F13-PROFILE.md` (proven statically); match at run time untested |

### A.2 `bmw-cic-mmi` (wdijahah), cloned today

- **`aa/` is byte-identical to our local clone** (`diff -rq` shows only `.gitmodules` and `.gitattributes`
  differing; both at AAP_VERSION 1.1.2, CHANGELOG 2026-11-26). For Android Auto it adds **nothing** (proven).
- What it adds:
  - **`cpl/`: CPPlugin, Apple CarPlay**, wired and wireless.
    - Same manifest mechanism: `Plugins/CPL/`, `<autoStart>true`, plus `/mnt/hbdebug/cpl/`.
    - Same stick `copie_scr.sh`, `mount -uw`, reboot pattern, plus a recovery (uninstall) stick and a
      read-only `/dev/fs0` dump stick.
    - Transport:
      - Wired: its own userland usbmux, lockdown and iAP2 stack.
      - Wireless: a userland **RTL8821CU USB Wi-Fi/BT driver plus lwIP** inside the process, so it
        does not use io-net (`cpl/src/cic/usb_rtl8821cu_qnx.c`, `cpl/src/lwip_port/`, `cpl/src/net/`).
    - Video: a replacement **H.264 High-profile decoder blob for the DM642** (`com/c64avc`, needs TI
      CGT 7.4.24), patched into the DSP image in RAM by its own `dspload`.
  - **`com/wireless/realtek/`**: the RTL8821CU firmware.
- **Coverage of our unit:** cpl's supported list includes **`CIC_L6_1107 B1107-501-1123S Build 46`**
  with DSP image 2363004 (`cpl/README.md`). Our unit is exactly that build and DSP size (2,363,004 B,
  `private/dumps/live-ftp-20261215/.../dvd_dm642.bin`). Claimed by them; untested by us.
- README requirement: **coding `REMOTE_HMI = aktiv`** for any plugin to load. This matches our proven
  predicate (`plugin-loop.md` §1.3).
- Recency: the shallow clone shows one commit dated today. The history depth is unknown.

### A.3 Licences

| Code | Licence |
|---|---|
| `bmw-cic-androidauto` and `bmw-cic-mmi/aa/` | **PolyForm Noncommercial 1.0.0** (Required Notice: josemalm32) |
| `bmw-cic-mmi/cpl/`, `com/c64avc/` | **GPL-3.0** |
| `bmw-cic-mmi/cpl/src/dsp/` (cicaalive, dspload derivatives) | PolyForm Noncommercial 1.0.0 |
| `com/wireless/realtek/` | Realtek firmware licence |
| Third-party submodules and code | mbedTLS Apache-2.0 / GPL-2.0+, lwIP BSD-3, FAAD2 GPL, Monocypher, playfair, opus (see `bmw-cic-mmi/NOTICE`) |

Local noncommercial study and emulator use is permitted under both licences. Never commit or
redistribute them (CLAUDE.md §7).

### A.4 CLAUDE.md conflicts in the upstream install method (do not use their installer on the car)

| Upstream action | Rule |
|---|---|
| Stick `copie_scr.sh` run as root at boot, doing `mount -uw` itself | H2/H6. G2 prescribes a manual `mount -uw` → copy → `sync` → `mount -ur` from a shell |
| `mv -f` over existing plugin files on update; deleting `Plugins/CMD` | G2 forbids modifying or deleting existing `EFS_RO` files. Update means uninstall the directory, then install new |
| `dspload sysreboot` | H8 |
| `/mnt/hbuser/*/ro/Plugins` alternate copies | outside G2 |
| `/mnt/hbdebug/aap` binaries, cert, `hmi_profile.txt` written at every boot by `create()` | PERSISTENT; `/mnt/hbdebug` is not in §3's allowed list, so it needs §2 classification and approval |
| `autoconnect.on` | makes Connect effectively boot-triggered (+10 s). Keep it off on the car until proven |
| `<autoStart>true</autoStart>` in the manifest | listed under H6. Our NopPlugin manifest has it too. Inferred to be covered by the G2 exception ("a plugin directory installed under gate G2"); **flag it to the user explicitly** |
| `dspload on`: RAM `pathmgr_symlink` + `devctl(/dev/dspipc/dm642.0/ctrl, 0x8004050c)` DSP reboot | EPHEMERAL (lost on reboot), but resets a car DSP; an on-car experiment needing approval |

## B. Fit with our proven plugin mechanism

- **Both AAPlugin and CPPlugin are manifest plugins**, using exactly the loader path we proved
  (scan → manifest → allowed check → `dlopen` → `pluginAppInfo` → create at +12) (proven).
  No adaptation is needed.
- **G2 fit (car, later):** one new directory `Plugins/AAP/` with three new files, no existing file
  touched. This is G2-shaped (inferred), with these conditions:
  1. P1–P3 and the no-op-first order still apply. AAPlugin is "real code", so it comes after the
     no-op has survived a boot and been uninstalled and reinstalled.
  2. `REMOTE_HMI` must not be `nicht_aktiv`. The car's value is **unknown**; changing coding is
     outside G2.
  3. AAPlugin's `create()` is light but not trivial: fingerprint reads, a `hmi_profile.txt` write, a
     thread. A crash there is the boot-loop case (proven for a NULL write in our crash variant).
     **The emulator can rehearse exactly this `create()` on the identical HmiMain**, which is the
     main reason to do the probe below.
  4. The HDD half (`/mnt/hbdebug/aap`) is a separate PERSISTENT approval.
- **Could AA be started from our own plugin instead?** Yes (inferred): a plugin `create()` or a button
  handler can `dlopen(libcicaa.so)` and call `cicaa_start()`, as AAPlugin does at Connect. That would
  only give the USB/protocol half. The video route, layer and input page logic live in AAPlugin.cpp,
  so reusing AAPlugin itself (PolyForm NC: modification for noncommercial use is allowed) is far
  cheaper than re-implementing it.

## C. Emulator gap list for AA, ranked

What the emulator has today (proven, `EMULATION-AND-DEV-LOOP.md` §1a):

- the car's HmiMain, layermanager and io-display, with our SM501 8-layer driver;
- MOST through `fake-mtp`; iDrive input as E5.01 telegrams (M5); coding through `fake-eeprom`
  (`REMOTE_HMI` settable with `--set REMOTE_HMI=-`);
- the plugin loader proven with NopPlugin.

It has **no** io-usb, PCI bus server, NIC driver, io-audio, dev-dspipc/DM642 or HDD (`/mnt/hbdebug`).

Car PCI facts (proven, `private/dumps/runtime-20261217/pci-v.txt`):

| Device | PCI id |
|---|---|
| Xilinx FPGA | `10ee:7534` |
| Fujitsu Carmine GDC | `10cf:202b` |
| Philips ISP1561 (2× OHCI `1131:1561`, EHCI `1131:1562`) | `1131:1561`, `1131:1562` |
| Micrel KSZ8842 Ethernet (`devn-micrel8841.so`) | `16c6:8842` |
| TI DM642 | `104c:9065` |

The car's PCI server is `usr/bin/pci-sh7785` with `pci-l6_B001.cfg` (fs0p2).

QEMU r2d (proven, `r2d.c:283-323`):

- has an `sh_pci` host bridge, which is the **SH7751** PCIC model mapped at `0xFE200000`;
- has an on-board **rtl8139** NIC in slot 2;
- has a USB bus from the SM501's OHCI (with a `usb-kbd`);
- has an SM501 UART0 wired to `serial_hd(2)`.

The SDK ships shle `devn-rtl.so`, `devn-ne2000.so`, `io-net`, `npm-tcpip-v4.so`, `devu-ehci/ohci.so`,
`devc-ser8250` and `libusbdi.so.2` (proven, `third_party/downloads/qnx632-sdk/target/qnx6/shle/`). The car image has
`io-usb`, `io-net`, `ifconfig`, `npm-tcpip-v4.so`, `devu-ehci.so`, `devu-ohci.so` and `devn-asix.so`
(proven, ifs listing).

### Rank 0: certificate (a blocker independent of the emulator)

The phone validates the HU certificate during TLS. For the probe to "waiting for phone" any PEM pair
gets past the presence check (inferred: `slurp` only checks size; parsing happens in `aa_session`).
For a real phone session it must be a certificate the phone accepts.

**This is a user decision.** Agents must not open or copy `certs/AAHU.*` from the clone.

### Rank 1: phone transport (blocks everything past "waiting")

**T1, recommended: a host-pipe device plus the phone's "head unit server" over TCP.**

- Android Auto's developer setting "Start head unit server" listens on TCP 5277, the DHU path. The HU
  connects as a TCP client and speaks the same framing (version, TLS, service discovery), with no AOA
  (inferred from public DHU behaviour; untested here). On the Mac: `adb forward tcp:5277 tcp:5277`.
- Two pieces of work:
  - (a) A QEMU patch: a small MMIO "hostpipe" device (FIFO plus IRQ) in a free physical span, backed
    by a `-chardev socket,host=127.0.0.1,port=5277`. This avoids PCI entirely.
  - (b) A guest resource manager `/dev/hostpipe`, in the same pattern as `fake-ch4` and `fake-mtp`,
    plus an `aa_transport_t` built on `read`/`write` in a libcicaa variant (about 60 lines; the
    session code is untouched).
- Effort 1.5–3 days.
- The same device is reusable for streaming video and audio out to the host, and for the terminal or
  remote session the user asked for.
- **Acceptance:** `cicaa.log` reaches stage 1 (version) then stage 2 (TLS), with the phone showing the
  connection. With an accepted cert: stage 4 (service discovery answered).

**T1-cheap, a variant for stages 1–5 only.** The SM501 UART0 as a 16550 with
`-serial tcp:127.0.0.1:5277` and the SDK or car 8250 driver. No QEMU code. QEMU's 16550 model times
characters at the programmed baud (`serial.c:180-185`), so it is too slow for video but probably
fine for version, TLS and service discovery (inferred; whether the guest driver gets the SM501 UART
IRQ is untested). Effort about 1 day.

**T2: guest networking with rtl8139.**

- QEMU's `rtl8139`, then a QNX PCI server, then `io-net -d rtl` (SDK `devn-rtl.so`) and
  `npm-tcpip-v4`, then slirp. libcicaa gets a TCP socket transport.
- Blocker: no QNX PCI server matches QEMU's bridge.
  - The car's `pci-sh7785` expects the SH7785 PCIC (control base `0xFE040000`).
  - QEMU models the SH7751 PCIC at `0xFE200000`.
  - The config registers `PCIPAR`/`PCIPDR` sit at the same offsets from the base in both (inferred
    from the manuals' register maps; not checked against QEMU source line by line).
  - So it needs a QEMU patch remapping `sh_pci` to the SH7785 base, PCI INTx routed to the IRQs our
    startup declares, and `pci-sh7785` run with a config matching the emulated devices.
- Effort 3–6 days; medium-high risk.
- Payoff: real IP in the guest (telnet or ssh into the emulator, NFS-like staging) and the
  ISP1561/EHCI route for T3.
- The SDK `devn-rtl.so` (6.3.2) is inferred ABI-compatible with the car's 6.3.2 io-net; untested.

**T3: USB passthrough with libcicaa unmodified.**

- QEMU `usb-ehci` (PCI) or the SM501 OHCI, `-device usb-host` passthrough of the phone on macOS, the
  car's `io-usb` + `devu-ehci.so`, and AOA re-enumeration (two usb-host filters: the phone's VID:PID
  and `18d1:2d00/2d01`).
- Needs the PCI server from T2 (or `devu-ohci` taught the SM501 OHCI's local-bus address).
- macOS usb-host claiming an Android phone is plausible (no kernel driver claims it) but untested.
- Effort 5–10 days; high risk. Most faithful to the car.

### Rank 2: video (needed to see anything)

- The real path is the C64x DM642 firmware behind `dev-dspipc`. **Emulating a C64x is not reasonable.**
- **V1: a ring tap (cheapest).** A small guest tool reads `/cicaa_live` (layout in
  `libcicaa/aa_ring.h`) and pushes the H.264 to the host over the hostpipe. The host runs
  `ffplay`/VideoToolbox in its own window.
  - Bypasses cicaalive, the DSP and the HMI route.
  - Effort about 1 day after T1.
  - **Acceptance:** `cicaa.log` stage 7 "video data" and a decoded AA frame in a host window.
- **V2: faithful but native.**
  - A shim `libdspipc.so` in the guest implementing the 10 functions cicaalive uses
    (`tools/libdspipc_symbols.json`). It accepts the 0x8400-byte `MPEG` packets, acknowledges the
    buffer-return callback, and emits the `"Audio Pipe ES buffer is Full"` debug message that starts
    the DSP clock.
  - The shim forwards to the host, which decodes natively.
  - A QEMU SM501 patch shows the frames as a "video-in" plane under the HMI layers at the geometry
    the plugin sets. This is the "native code in QEMU's display device" idea.
  - Effort 4–7 days.
- **The plugin's route is the real gap.** `CPxyVideoSink::SetSource`, `BuildVideoConnection(8→1)`,
  `StartVideo` and audio `0xC4` are served by `CicHighEceUsaRoot` on the car (B29, wire format
  unknown). In the emulator nobody answers them, so AAPlugin will likely report a route failure
  (inferred). For V2 we need either a fake provider (B29 first) or a debug switch in our AAPlugin
  build that skips the route and shows CID 28 directly.

### Rank 3: input

- **Already mostly there.** iDrive reaches HmiMain as E5.01 telegrams through fake-mtp (M5, proven).
  AAPlugin takes them while its terminalUI page (210) has focus (inferred to work unchanged).
- Remaining work: find how the plugin's page is opened from Multimedia. NopPlugin's entry was not
  found (`plugin-loop.md` §5). AA's own XML is the better test case.
- Effort 1–2 days.
- **Acceptance:** the page is shown; Connect is pressed by injected `press`; `cicaa.log` shows input
  forwarded once a session runs.

### Rank 4: audio

- Default "BT Audio" mode needs nothing.
- "AA Audio" needs the DSP shim (V2) to carry AAC to the host. The microphone needs io-audio
  `FACBMIC`/`FABSDS`, which is behind the FPGA `deva-ctrl-hb_fpga`; a fake io-audio is a separate
  project.
- Effort 2–4 days after V2. Lowest priority.

### Rank 5: `/mnt/hbdebug`

- In the guest: `ln -sP /dev/shmem/hbdebug /mnt/hbdebug` from the guest script, staging the files
  from the IFS.
- Trivial; needed by the first probe.

### Also needed: building AA ourselves

- Port `tools/build.py`'s compile and stub lines into an `emu/aa/build.sh` modelled on
  `emu/plugin/build.sh` (SDK container, read-only SDK).
- Clone mbedTLS 3.6.7 (Apache-2.0) into scratch and apply the repo's one patch.
- Their compiler is gcc 3.3.5. Whether the container's `sh-unknown-nto-qnx6.3.0-gcc` is the same
  version is untested.
- Effort 0.5–1 day. Do not run their scripts; reimplement the steps.

## D. Recommended first probe (proposal, not executed): "AAPlugin loads on our HmiMain and libcicaa waits for a phone"

Emulator only; nothing touches the car.

### 1. Build
`emu/aa/build.sh`, new, modelled on `emu/plugin/build.sh`:

- `AAPlugin.so` from the **unmodified** `src/plugin/AAPlugin.cpp`;
- `libcicaa.so` (with mbedTLS 3.6.7 from a scratch clone);
- `aapsplash` is not needed;
- `cicaalive` and `dspload` are **not staged** in this probe, so no `pathmgr_symlink` and no DSP
  `devctl`.

Check that `readelf -d` shows only `NEEDED` libraries the emulator image has
(`libAppFramework.A.so`, `libCoreFramework.A.so`, `libecpp-ne.so.4`, `libc.so.2`, `libusbdi.so.2`,
`libm`).

### 2. Test certificate
`openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=emu-test-hu` into
`$TMPDIR/opencode/aa-emu/`.

- A throwaway, self-made pair, only to pass the presence check.
- **Not** the clone's `certs/`.

### 3. Image
A copy of `emu/plugin/run.sh` (for example `emu/aa/run.sh`) using `M4V_EXTRA` with:

- `mnt/EFS_RO/Hmi/data/ro/Plugins/AAP/{AAPlugin.manifest,AAPlugin.xml,AAPlugin.so}`
  (upstream manifest as is);
- `etc/aa/{libcicaa.so,hu.crt,hu.key}`;
- the car's `sbin/io-usb` and `lib/libusbdi.so.2` from the fs0p2 carve (read-only copy out of `private/dumps/`).

Guest script additions, before HmiMain starts:

```
mkdir -p /dev/shmem/hbdebug/aap/logs && ln -sP /dev/shmem/hbdebug /mnt/hbdebug
cp /etc/aa/* /mnt/hbdebug/aap/
touch /mnt/hbdebug/aap/logs.on /mnt/hbdebug/aap/autoconnect.on
io-usb &        # no -d: no host controller (that io-usb accepts this is untested; otherwise -d ohci on the SM501 OHCI is the follow-up)
```

### 4. Run
`./run.sh aa1 aa --set REMOTE_HMI=-` (aktiv), `--secs 120`.

`--post` collects:

- `cat /mnt/hbdebug/aap/hmi_profile.txt`;
- `cat /mnt/hbdebug/aap/logs/*`;
- `pidin -p HmiMain`;
- `sloginfo`;
- the OTF log.

### 5. Pass criteria

1. OTF shows `Found plugin: AAPlugin` and `OK: AAPlugin (n)`, and HmiMain is alive at 120 s with the
   menu md5 unchanged.
2. `hmi_profile.txt` = `B1107-501-1123S (F30 Rev 76617)`. This turns D26's static match into a run-time
   match on the identical binary.
3. `plugin.log` contains `autoconnect`.
4. `cicaa.log` contains `USB usbd_connect rc=0`, then `STATUS Waiting for phone on USB...`, and about
   30 s later `STATUS No phone`.
5. No crash. Repeat 2/2.

### 6. Interpretation and abort
- A HmiMain death before the first frame = AAPlugin `create()` crashes on this build. **This is the car
  boot-loop case: stop and report.**
- `usbd_connect rc != 0` = io-usb not up. That is a probe fault, not an AA fault.
- Negative control: the same run with `REMOTE_HMI` left `nicht_aktiv` must log `Plugin is not allowed`.

### 7. Next steps, in order
1. T1 hostpipe plus a phone head-unit server, giving stages 1–4.
2. V1 ring tap to a host window, giving stage 7 with a picture.
3. Input page.
4. V2 and the route.
