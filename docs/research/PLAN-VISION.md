# BMW CIC Head Unit — Custom Software

Dec 14, 2026 · @isaac

The real goal is to own the CIC as a programmable computer on the car's bus: to understand how it works and run custom software on it. Android Auto is one target, and the hardest. A built-in fault-code reader, custom gauges, and other personal tweaks are others — several of them easier. The shared groundwork — root access, running custom QNX code, drawing to the screen — is largely done; what's missing is the CIC's internal logic, which means checking its firmware directly.

## Targets — a programmable head unit

The point is a platform, not a single feature. Once the CIC runs your code and you understand its internals, each of these becomes an app on the same foundation:

- **Built-in diagnostics (no scanner).** A CIC screen that reads fault codes (DTCs) from the car's ECUs: send diagnostic requests through the central gateway (ZGW) to each module, read its fault memory (UDS service 0x19 / the KWP equivalent), decode the codes against a fault-code table, and render a list. No video, no Google certificate — just bus access, data, and a simple UI. The open question to verify is whether the CIC can originate diagnostic sessions through the ZGW, or whether you route them another way.
- **Custom gauges / live data.** Oil temperature, boost, coolant, battery — values already on the bus, drawn on the screen or fed into the HUD's existing fields.
- **Android Auto.** The hardest target (video compositing + the certificate); the deep-dive below treats it as the stress case.

**They share one foundation and differ only at the top.** The SH4 build environment, root access, reliable on-screen rendering, iDrive input, and car-bus access serve all of them (see the gap analysis). That's why the diagnostics reader is the smart first build: it exercises the whole platform — compile, deploy, draw, read input, talk to the bus — while dropping Android Auto's two hardest pieces (video decode/compositing and the cert). Prove the platform there, and AA becomes an increment rather than a leap.

## The target

CIC (Car Information Computer) is BMW's infotainment generation from roughly 2008–2013, the predecessor to NBT. A 2012 F13 650i with the 8.8" screen is **CIC High**. Three hardware facts decide how much of the NBT Android Auto work transfers — and the answer is "the ideas, not the binaries":

|  | CIC (your 650i) | NBT (the AA projects) |
| --- | --- | --- |
| CPU | Hitachi SuperH (SH4) | Intel x86 |
| QNX version | 6.3.2 | 6.5 |
| Era | \~2008–2013 | 2013–2016 |
| Reuse | Compile for SH4 from scratch | n/a |

The CPU difference is the one that bites: CIC is a **Hitachi SuperH (SH4)** chip, not Intel x86. Every compiled NBT component (nanaisu's `nbt-aad`, the video and input helpers) is an x86 QNX binary and will not run on CIC — it all has to be recompiled for SH4, assuming the source is available. The QNX version also differs (6.3.2 vs 6.5), which matters for the toolchain (see below). What *does* transfer is conceptual: the Android Auto protocol logic, and the general approach of dropping native QNX programs onto a rooted unit.

## How Android Auto works

Android Auto is projection, not an app that runs on the car. The phone renders the maps, apps and voice, encodes the screen as an H.264 video stream, and sends it to the head unit. The head unit's job is to decode and show that video, play the audio, and send input back. The receiver is the piece you build on CIC.

```mermaid
flowchart LR
    Phone["Phone - renders everything"] -->|"video + audio (H.264 / TLS)"| Receiver["AA receiver on CIC - YOU BUILD THIS"]
    Receiver -->|"input events"| Phone
    Receiver -->|"decoded frames"| Screen["CIC screen"]
    Knob["iDrive controller"] -->|"knob + click events"| Receiver
```

The accented box is the only new software to write — the phone already does the rendering, and the screen and iDrive knob are BMW's existing hardware. The phone demands a TLS certificate that chains to Google's root, which is the real lock on AA; open receivers reuse a cert extracted from Google's Desktop Head Unit or a licensed unit (the legal gray area). BMW's own signing — firmware flashes, FSC codes — never enters into it.

## Getting in and pushing code

CIC predates the hardened access controls of later units, so getting a shell is comparatively easy, and it ships a software-update hook you can reuse to run your own scripts.

**Access routes**

- **Telnet / FTP over the Ethernet link.** CIC historically exposes telnet and FTP; forensic and hobbyist work has connected to it that way. You reach it at a link-local IP found on the unit with `ifconfig` (emoRaivis located the CIC's IP this way; dolphin78 had working telnet access).
- A one-time unlock / known credentials step is still involved to open the shell. I've deliberately left the specific credentials out of this doc — they're on the linked threads.

**Pushing code — two mechanisms**

1. **The built-in update hook (the firmware-adjacent route you were curious about).** `/etc/mcd.conf` carries a `[SW_UPDATE]` rule that triggers on a file named `/hbautorun.sh` when a disc is inserted. This is the same path BMW's over-the-counter "DVD-in-Motion" patches use — a `.sh` script copied from `/mnt/cd0`. So the unit will run your shell script if you present media with the right autorun file.
2. **Run straight from USB.** dolphin78 ran his OpenGL demo off a plain FAT32 stick: an autorun script in the drive root calls `run.sh`, which does `cd /fs/usb0` then `./run.sh`. He reports **no CIC modification or patch was needed** for this — the unit just executes it.

**Caution:** emoRaivis got locked out after a CIC firmware update and had to look into downgrading. Updates can close these doors, so pin (and back up) your software level before you start.

## CIC filesystem map

The key paths surfaced on the spoolstreet threads so far:

| Path | What it is |
| --- | --- |
| `/usr/Hmi/bin/HmiMain` | The UI + entertainment process (the iDrive HMI). Suspending it with `slay -h HmiMain` frees the screen, but the unit reboots 30–60s later |
| `/usr/HBproject/CicHighEceUsaSecond` | Background services |
| `/etc/mcd.conf` | Config holding the `[SW_UPDATE]` autorun rule |
| `/hbautorun.sh` | The file the `[SW_UPDATE]` rule triggers on when media is inserted |
| `/mnt/cd0` | Mounted update disc |
| `/fs/usb0` | Mounted USB stick (where dolphin78 ran his demo from) |
| `/mnt/hbuser` | Combox/user storage area (CICPortal uploads its binaries here) |
| `/tmp` | Scratch space; update scripts copy a payload here and `chmod +x` it to run |

Note on display internals: CIC uses **two layers and switches between them on every screen update**, which is central to the video problem below. Binaries were reachable over FTP for some and not others, so expect variation across software levels.

## State of the art — what works, where it stalled

Two hobbyists (dolphin78, an F30 owner, and emoRaivis, on an E90 330d), with Deler, did the pioneering work on spoolstreet years ago. They proved the foundation and then hit a wall at exactly the layer Android Auto needs most.

**Working today**

- **Native code runs.** The QNX Momentics compiler was made to work; a console "hello world" was built and run on the CIC. dolphin78 ran a glGears-style OpenGL demo straight off USB with no patching.
- **Graphics reach the screen.** dolphin78 connected to the graphics driver and drew a test image — but only about **10% of the time** it was attempted.
- **A path was identified:** he believes it may be possible to inject graphics into the unit's existing layers — e.g. replacing the navigation display — rather than owning the whole screen. This is the most promising lead for video, and it was never carried through.

**Where it stalled (the hard, unsolved parts)**

- **Stable rendering.** The demo's graphics vanish when the iDrive controller is rotated or the system refreshes the screen. CIC uses two display layers and swaps between them each update; proposed fixes (render to surfaces 2 and 3 and switch layers; vsync; double buffering) were never nailed down. Suspending the HMI with `slay` frees the screen but triggers a reboot after 30–60s.
- **Controller input.** Not solved. The best lead was that a device node under `/dev` exposes the iDrive controller; an external keyboard was the fallback (the XCarLink product reportedly pairs a Bluetooth keyboard with an Android box as a workaround).
- **Video compositing.** No stable overlay of custom content into CIC's pipeline was ever achieved — this is the same unsolved problem as stable rendering, and it's the core of what an AA receiver needs.
- **Android Auto / CarPlay / mirroring:** never reached. The stated goal was offloading to the phone; dolphin78 noted CarPlay is closed and suggested screen mirroring as the more realistic target.

The honest summary: everything up to "draw reliably and read the knob" is done or nearly done. The video-compositing and input-mapping layers — the receiver's actual body — are greenfield on CIC.

## The toolchain problem

You need the **QNX 6.3.2 SDP (Momentics)** cross-toolchain, targeting **SH4**. This is a real hurdle but not a blocker:

- QNX's current free 30-day evaluation is for **7.0 only**, which can't build for a 6.3.2 target. A 6.3.x license isn't something QNX hands out anymore.
- The NBT community works around the equivalent problem by pulling **QNX Momentics 6.5.0 from Archive.org**; for CIC you'd be sourcing the 6.3.x SDP the same way.
- It is demonstrably doable — Deler got the Momentics compiler working and cross-compiled a running SH4 binary for the CIC. Build in a dedicated VM.

Budget real time here before any car work: a reproducible SH4 build environment that produces a binary the CIC will execute is milestone zero.

## Gap analysis — work remaining by layer

The critical path is the two bottom rows: video compositing and input mapping. Everything above them is either solved or a port.

| Layer | Reusable from NBT work? | Remaining work on CIC |
| --- | --- | --- |
| SH4 build environment | No — NBT's is x86 | Source QNX 6.3.2 SDP, stand up a VM. Proven possible |
| Root / shell access | Concept only | Telnet/FTP + the `[SW_UPDATE]` autorun hook. Largely solved |
| AA protocol / receiver logic | **Yes** — aasdk and nanaisu's `nbt-aad` are open source | Recompile the C/C++ for SH4; adapt to CIC APIs |
| AA auth certificate | Yes — same extracted-cert approach | Reuse a cert (the legal gray area, unchanged) |
| H.264 video decode | Partially — decoder libraries are portable | Decide CPU decode vs a CIC hardware decoder, and wire it |
| **Video compositing into display** | **No** — CIC's 2-layer system is its own | The core unsolved problem. Inject into an existing layer (e.g. nav) and hold it stable through refreshes |
| **iDrive input mapping** | **No** — CIC-specific | Reverse the controller `/dev` node, translate events into AA input messages |
| Cluster / nav data to IKE/KOMBI | No | Optional, much later |

A sane milestone order: (0) SH4 build, (1) stable full-screen draw that survives controller input and refresh, (2) read the iDrive knob, (3) decode and display a phone video stream, (4) bolt on the AA protocol + cert. Steps 1 and 3 are where the real research lives.

**Reframed for the platform:** rows 1–3 plus the two bottom rows (rendering, input) and car-bus access are the *platform* — shared by every target. The AA-specific rows (video decode, compositing, auth certificate, the AA protocol) are the top layer of one target only. A diagnostics reader swaps that whole top layer for a lighter one: a diagnostic/DTC stack and a fault-code table. Same foundation, far smaller summit — which is why it's the lower-risk first target.

## The HUD and instrument cluster

The head-up display is itself a projection surface the CIC feeds, but the instrument cluster (KOMBI) sits in the signal path — it is not a direct CIC-to-windshield link.

**Signal chain (CIC cars):** CIC decides/renders the HUD content → sends it over the high-speed serial link (HSD / LVDS / APIX family) to the KOMBI → the KOMBI drives the image to the HUD projector over an HSD cable. The HUD itself is a dumb projector: a \~480×240 TFT split into two zones (speed below, nav/text above). On the F01, the CIC owns content decisions (what's shown, navigation, brightness) while the KOMBI composes and drives the projector — which is why most HUD fault codes resolve to *instrument-cluster* software.

**Two surfaces to the cluster:**

- **K-CAN (control/data):** cheap to explore — a CAN logger on the CIC↔KOMBI bus shows exactly what the CIC sends for a nav arrow or a speed value. Injecting here drives the cluster's *existing* behaviors, not arbitrary pixels.
- **HSD / LVDS / APIX (image):** the rendered-picture path, CIC → KOMBI → HUD.

**The pivotal unknown — who renders the HUD framebuffer:**

- *Pass-through:* CIC renders a near-complete image, KOMBI just relays it → HUD is a CIC-only problem, no cluster firmware needed. Best case.
- *Cluster-composited:* CIC sends structured data, KOMBI draws it → the renderer lives in the KOMBI. The fault-code evidence leans this way.

Resolve it empirically: sniff the CIC↔KOMBI link and inspect the CIC's HUD output interface (the `HUDTerminal`-style content path). If the CIC emits pixels, stay entirely on the CIC side. Only if the cluster renders do you consider touching it — and the KOMBI is a separate ECU (its own processor, firmware, flash protection) running the speedometer and warning lamps, so that's a higher-stakes, last-resort fork, not a casual target.

**Decision tree:** sniff the link first → if the CIC renders the image, keep everything in the CIC (reuse the same video-injection work as the main screen); if the cluster renders it, stop and reassess scope before going near the KOMBI.

## Resources

**CIC-specific (start here)**

- [QNX Development for CIC](https://www.spoolstreet.com/threads/qnx-development-for-cic.1821) — the glGears demo, USB autorun, display-layer notes, controller leads.
- [Anyone thought of building a connected drive server?](https://www.spoolstreet.com/threads/anyone-thought-of-building-a-connected-drive-server.1512) — rooting, QNX 6.3.2 / SH4 identification, binary paths, the graphics-driver test (page 11 is dense with detail; the update-hook discussion is around page 10).
- [superwofy/CICPortal](https://github.com/superwofy/CICPortal) — a working CIC access + FTP/SSH deploy workflow and ConnectedDrive portal reimplementation (archived).
- BMW's published CIC-High open-source components (posted on the forum as `edent/BMW-OpenSource`) — useful for structure, but **open-source libraries only, no BMW HMI apps**.

**NBT reference — same QNX idea, different CPU (don't expect binary reuse)**

- [Sq00ky/Supra-iDrive6-Android-Auto](https://github.com/Sq00ky/Supra-iDrive6-Android-Auto) — nanaisu's `nbt-aad` core.
- [JayJay3071/nbt-android-auto](https://github.com/JayJay3071/nbt-android-auto) and [valinet/nbt-aacp](https://github.com/valinet/nbt-aacp) — the fuller NBT installers (AA + CarPlay).

**Android Auto protocol (the reusable source)**

- [f1xpl/aasdk](https://github.com/f1xpl/aasdk) and [f1xpl/openauto](https://github.com/f1xpl/openauto) — the open-source AA receiver protocol implementation everything descends from.

**Architecture background**

- [KeenLab — Experimental Security Assessment of BMW Cars](https://keenlab.tencent.com/en/whitepapers/Experimental_Security_Assessment_of_BMW_Cars_by_KeenLab.pdf) — head-unit architecture (hu-intel QNX, hu-jacinto) and the update service, for NBT; the split concepts carry back to CIC.

**HUD / instrument cluster architecture**

- [F01 Head-up Display (BMW training)](https://archive.org/download/BMWTechnicalTrainingDocuments/ST811%20F01%20Complete%20Vehicle/06.2_F01%2520Head-up%2520Display.pdf) — the CIC-era ZGM/CIC/KOMBI/HUD network and the CIC's content role. Closest to your car.
- [E70 Head-up Display (BMW training)](https://archive.org/download/BMWTechnicalTrainingDocuments/ST605%20E70%20Complete%20Vehicle/06b_E70%20Head-up%20Display.pdf) — the LVDS / MOST / K-CAN wiring schematic.
- [F25 X3 HUD retrofit thread (xbimmers)](https://x3.xbimmers.com/forums/showthread.php?p=32387827) — practical CIC + KOMBI coding and the HSD-cable view, on your head-unit generation.
