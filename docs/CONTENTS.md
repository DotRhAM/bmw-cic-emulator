# Contents — every document, section by section

**Generated** by `probes/gen-doc-contents.py`. Do not edit by hand;
re-run the script after changing headings or adding documents.

**Corpus:** 50 documents, 19397 lines. Anything under ~200 lines is meant to be read whole; anything over ~800 is meant to be jumped.

Use this when you need one section of a long document. The routing
table in `INDEX.md` tells you *which* document; this tells you where
inside it.

## `AA-INTEGRATION-BLUEPRINT.md` — 1120 lines
_Integration Blueprint — Third-party apps inside a BMW CIC head unit (Harman "BMW L6", QNX 6.3.2, SH7785)_

- L21 — 0. Executive summary
- L36 — 1. Load mechanism
  - L38 — 1.1 The contract: manifest + XML + `.so`, in `Plugins/<DIR>/`
  - L92 — 1.2 The `Plugins/<DIR>` naming convention — and the "4 bytes" claim
  - L122 — 1.3 The exported ABI: a 20-byte descriptor with two function pointers
  - L164 — 1.4 Discovery timeline
  - L178 — 1.5 Alternate HmiMain from disk
- L187 — 2. Plugin API surface
  - L189 — 2.1 What is linked vs. what is `dlsym`'d
  - L219 — 2.2 `Delegate{object, stub}` — the whole callback ABI is two words
  - L243 — 2.3 Page creation: `terminalUI` id 210
  - L291 — 2.4 Text: `updateModel` and the UTF-16 trick
  - L302 — 2.5 Threading rule (this is the one that hangs the HMI)
  - L331 — 2.6 Call sequence (end to end, with lines)
- L370 — 3. Internal HmiMain addresses
  - L398 — 3.1 Video source/sink (the DVD player's native path: source 8 → sink 1)
  - L423 — 3.2 Layer manager / compositor
  - L441 — 3.3 Audio connection (`CPxyConnectionMaster`)
  - L453 — 3.4 Input / iDrive
  - L490 — 3.5 Geometry
  - L505 — 3.6 Executor / marshalling
  - L510 — 3.7 The fingerprint mechanism: `kIbaProfiles`, `kXlat`, `kSigFix`, 47 fingerprints
- L579 — 4. Native transports it drives
  - L581 — 4.1 `libdspipc` → TI DM642 video decoder (own writer process)
  - L635 — 4.2 Audio
  - L649 — 4.3 Shared-memory rings (the HmiMain ↔ helper boundary)
  - L662 — 4.4 USB AOA via `io-usb`
  - L687 — 4.5 `/dev`, IPC and file inventory
- L705 — 5. Build and link model
  - L717 — 5.1 `stub_lib()` — link-only shared objects
  - L748 — 5.2 mbedTLS wiring
  - L766 — 5.3 Toolchain facts a new project must inherit
- L780 — 6. Deploy / install
  - L782 — 6.1 The mechanism: encoded `copie_scr.sh` on a FAT32 stick, run as root at boot
  - L793 — 6.2 What is copied where
  - L811 — 6.3 Privileges: the only place the flash is remounted
  - L825 — 6.4 Restart / uninstall
  - L835 — 6.5 There is a second, quieter install path already on the unit
- L845 — 7. Vehicle data: what it does and does not touch
  - L847 — 7.1 It **reads** exactly two RHMI data models, and only on activation
  - L877 — 7.2 It does **not** touch the vehicle network
  - L898 — 7.3 It **writes** only to its own files
  - L905 — 7.4 Doc/code discrepancies worth knowing
- L918 — 8. Reusable vs. Android-Auto-specific
- L953 — 9. Gap analysis for your goal
  - L958 — 9.1 Goal (a) — UI integration: **demonstrated, twice, in two different ways**
  - L971 — 9.2 Goal (b) — communicating with the car: **not demonstrated at all**
- L1041 — 10. Fragility assessment
  - L1043 — 10.1 What breaks when BMW ships a different `HmiMain`
  - L1068 — 10.2 Stable surface (safe to build on)
  - L1086 — 10.3 Unstable surface (assume it breaks)
- L1097 — Appendix A — Minimum viable skeleton for "my own app in the CIC UI"
- L1111 — Appendix B — Where to verify what (open items)

## `BLUETOOTH-COMBUS-ARCHITECTURE.md` — 1004 lines
_Bluetooth / Combox Architecture — 2012 F13 CIC (QNX 6.3.2, SH4, Harman "BMW L6")_

- L17 — VERDICT
- L35 — 1. Who imports `libpal_bt.so`, and is there a BT daemon?
  - L37 — 1.1 Nobody imports it (PROVEN)
  - L83 — 1.2 No BT daemon, no HCI tool, no BT device owner (PROVEN)
- L140 — 2. The HCI transport: UART, CSR BlueCore, `/dev/serfpga1`
  - L142 — 2.1 The four exported entry points that matter
  - L190 — 2.2 The device path and the speed
  - L221 — 2.3 Which side configures what (PROVEN by call graph + data flow)
  - L256 — 2.4 The chip family
- L300 — 3. What carries BT over MOST — and what `libtnservice.so` is
  - L302 — 3.1 The MOST address model (from `CIC-VEHICLE-NETWORK-REVIEW.md` §B.5)
  - L324 — 3.2 The phone/BT FBlock in SECOND (PROVEN)
  - L356 — 3.3 The Combox as a MOST device (INFERRED, strongly supported)
  - L387 — 3.4 AVRCP is a *remote device capability*, not a local stack
  - L405 — 3.5 `libtnservice.so` is **not** telephony (PROVEN)
- L444 — 4. The Bluetooth / telephony proxy surface in `HmiMain`
  - L446 — 4.1 Method: `m_FactoryInstID_<NAME>` is a *provider* declaration
  - L481 — 4.2 What the CIC asks the phone/Combox to do — the vocabulary
  - L567 — 4.3 The server side lives in the *other* binary
  - L581 — 4.4 Known tension — unresolved
- L598 — 5. How the unit decides a Combox is fitted
  - L602 — 5.1 Coding — the static answer: `fPHONE_TYPE` = `vCOMBOX`
  - L659 — 5.2 MOST device registration — the authoritative runtime answer
  - L698 — 5.3 Coding + MOST together explain the three-way variant space
  - L707 — 5.4 The persisted connection table (a fallback artefact)
  - L731 — 5.5 How a standalone program could answer it **without** `HmiMain`
- L766 — 6. What the audio path implies
  - L768 — 6.1 There is no Bluetooth radio in this unit — PROVEN
  - L791 — 6.2 The CIC's complete PCM inventory has no telephony or BT device — PROVEN
  - L812 — 6.3 The audio model is source→sink signalling only
  - L867 — 6.4 Consequence for the AA design
- L888 — 7. What becomes possible, and what collides
  - L890 — 7.1 The MTP / MOST dispatch bus is a real, named, attachable interface
  - L904 — 7.2 FBlock dispatch itself
  - L914 — 7.3 Concrete capabilities, with reachability evidence
  - L926 — 7.4 Who already owns what — the collision analysis
  - L947 — 7.5 The collision mechanisms that *do* exist
  - L988 — 7.6 What is undetermined

## `BOOT-CHAIN.md` — 239 lines
_BOOT-CHAIN — how this CIC boots, and what a boot-path flag actually changes_

- L25 — 0. Bottom line
- L35 — 1. The boot medium
- L52 — 2. Power-on → HMI, in order
  - L65 — 2b. The same sequence as *observed* — two live boot logs agree
- L80 — 3. The three boot-path flags — and five siblings from the same tool
- L108 — 4. Watchdogs — three independent ones
- L164 — 5. Networking and telnet ordering
- L192 — 6. Recovery from a no-HMI or bad-HMI boot
- L205 — 7. What is NOT in the dumps (and the exact artefact that would answer it)
- L214 — 8. What a boot-path flag change actually risks (documented, not guessed)

## `CFW-ASSESSMENT.md` — 502 lines
_CFW (cic-plugin-framework v0.8.6) vs. our verified reverse-engineering_

- L23 — 1. What CFW actually provides
  - L25 — 1.1 The public surface is four headers (2 855 lines of docs, 324 lines of API)
  - L37 — 1.2 What it abstracts away
  - L54 — 1.3 What the app must still do itself
- L71 — 2. Does it wrap vehicle data / Kombi / HUD? — **the decisive question**
  - L73 — 2.1 What CFW declares: our exact 14 names
  - L94 — 2.2 What it actually wires — and where it stops
  - L125 — 2.3 Kombi and HUD
  - L141 — 2.4 Therefore: how much does CFW close?
- L150 — 3. Deployment reality — flash vs. HDD, every write, and recovery
  - L152 — 3.1 The split
  - L173 — 3.2 Every flash write, in order (`packaging/installer/copie_scr.plain.sh`)
  - L193 — 3.3 Recovery and rollback — quoted
  - L217 — 3.4 Space reality check (the one number CFW cannot give us)
- L227 — 4. Load mechanism — agreement and divergences
- L263 — 5. Toolchain expectations
- L292 — 6. Host / IDEmu testing — what can be proven before the car
  - L294 — 6.1 What I actually ran (`python3 tools/run_host_tests.py`, then per-suite)
  - L306 — 6.2 What the host actually validates
  - L319 — 6.3 What it cannot validate
- L336 — 7. Evidence quality — strict triage
  - L338 — 7.1 Backed by artifacts in the repo (verifiable here)
  - L349 — 7.2 Self-marked untested ("pending", "not yet tested", "IDEmu")
  - L364 — 7.3 Unverifiable from here
- L383 — 8. First-app plan — minimal smoke test
  - L385 — 8.1 The assertion to prove, and the smallest artifact that proves it
  - L411 — 8.2 Staged gates
  - L422 — 8.3 The safest first execution step — stated plainly
  - L435 — 8.4 What must NOT be done
- L462 — 9. Remaining reverse-engineering — the shortest list
- L494 — 10. One-paragraph recommendation

## `CH4-WIRE-FORMAT.md` — 652 lines
_CH4 wire format — derived from the `ipc-test` samples_

- L18 — 0. The layout in one line
- L29 — 1. Field table
- L66 — 2. Length arithmetic
- L116 — 3. Mapping our text form onto their bytes
- L190 — 4. Proof that the two forms describe the same frames
- L214 — 5. Mismatches, corrections, and still unknown
- L261 — 6. Parser specification
  - L263 — 6.1 Validation predicate (all four must hold before accepting a message)
  - L284 — 6.2 Algorithm
  - L316 — 6.3 Reader loop for input events (what to do with a decoded message)
- L333 — 7. Is it safe to implement against now?
- L348 — Coverage gap: the families we actually parse
  - L358 — 8.1 The header the model predicts, byte for byte (task 1)
  - L442 — 8.2 The soft-button sample (task 2)
  - L482 — 8.3 What `D0` decodes to, and whether that family is in our logs (task 3)
  - L516 — 8.4 Can our text logs confirm `L = plen + 11` at plen 7? (task 4)
  - L539 — 8.5 Is the framing safe to implement for `0xC20` / `0xC10` now? (task 5)
  - L559 — 8.6 Corrections found while closing this gap
  - L607 — Parser corrected (2026-12-16)

## `CH5-CH2-PROTOCOL-ANALYSIS.md` — 196 lines
_CH5 / CH2 Protocol Analysis — Offline Decode of PCH4 Capture Logs_

- L10 — 0. Provenance caveat — read this before trusting the filenames
- L24 — 1. ch5 framing — the model is **PROVEN**
  - L43 — Read boundaries — reads are message-aligned, **not** arbitrary chunks
- L55 — 2. ch5 message classes, sizes and cadence
  - L74 — Decoded fields
- L89 — 3. THE KEY QUESTION — does ch5 correlate with the user's actions? **No.**
- L117 — 4. ch2 — rate up, content unchanged except one field
  - L139 — Offline corroboration from `private/dumps/` (read-only, no certs touched)
- L159 — 5. Could ch2 or ch5 be the HMI→device (outbound) direction?
  - L172 — What would settle it (ordered, cheapest first)
- L188 — 6. Next steps

## `CIC-CONNECT-RUNBOOK.md` — 342 lines
_CIC Connect Runbook — exact, verified steps_

- L10 — 0. HARD CONSTRAINT — must run on THIS Mac
- L28 — 1. Physical + link bring-up
- L53 — 2. Reach the CIC (ping + ARP)
- L73 — 3. Port check (plain TCP connect, sends no data)
- L95 — 4. FTP as root — ACTIVE MODE is mandatory
  - L122 — FTP quirks (important)
- L133 — 5. Telnet root shell — raw socket with IAC handling
- L200 — 6. Troubleshooting (subagent failures seen)
- L213 — 7. One-line health check (copy-paste)
- L229 — SSH transport (2026-12-16)
  - L237 — CLI
  - L254 — How selection is decided
  - L289 — Key path
  - L300 — Guard: shared, not duplicated
  - L308 — FTP uploader: SUPERSEDED
  - L325 — Verification status

## `CIC-DUMP-FORENSIC-REVIEW.md` — 583 lines
_BMW CIC / Harman "BMW L6" — Forensic Dump Review_

- L9 — Addendum — verified corrections (added 2026-12-15, after later probes)
- L37 — 0. Headline findings (read this first)
- L51 — 1. INVENTORY
  - L62 — 1.1 `CICDUMP-20261215-1321/` — **live filesystem pull over USB, produced by a script on the unit**
  - L68 — 1.2 `flash-20261215/` — **raw per-partition flash images (the whole point)**
  - L92 — 1.3 `live-ftp-20261215/` — **live FTP pull of a running system (same unit family, different day)**
  - L103 — 1.4 Overlap / duplication
- L112 — 2. ELF INVENTORY
  - L114 — 2.1 Method (reproducible)
  - L147 — 2.2 The libraries you specifically asked about
  - L163 — 2.3 Full shared-object table (SONAME → size / exports), root filesystem as carved from `fs0p2.img`
- L202 — 3. DEPENDENCY GRAPH
  - L204 — 3.1 The application (`/usr/HBproject/CicHighEceUsaSecond`, 34,553,856 B)
  - L225 — 3.2 The HMI (`/usr/Hmi/bin/HmiMain`, 19,611,648 B)
  - L242 — 3.3 Boot / system binaries
  - L253 — 3.4 SONAME version drift — **flag this**
- L272 — 4. BUILD PROVENANCE (highest-value section)
  - L274 — 4.1 The metadata carrier is a QNX section called **`QNX_info`**, not `PINFO` in the text sense
  - L317 — 4.2 `.comment` — GCC versions, only where not stripped
  - L336 — 4.3 Leaked build paths (the best evidence of how it was built)
  - L369 — 4.4 Build artefacts in the tree — **none**
- L383 — 5. PROCESS / BOOT MODEL
  - L385 — 5.1 Boot chain
  - L413 — 5.2 Layer map (from `starter.cfg` + `pidin.txt`)
  - L423 — 5.3 How a NEW process gets started at boot — concretely
  - L432 — 5.4 The `/usr` discrepancy you must know about
- L443 — 6. "ALONGSIDE" FEASIBILITY
  - L445 — 6.1 Can an independently built SH4 binary link against the app-layer libraries?
  - L457 — 6.2 Is `libc.so.2` good enough to link C code?
  - L470 — 6.3 Smallest viable "hello, alongside"
  - L486 — 6.4 What would BLOCK a standalone process today
- L498 — 7. GAPS (what this dump cannot tell you)
- L519 — 8. Exact commands used (reproducible)
  - L581 — Bottom line

## `CIC-THIRD-PARTY-ARTIFACTS.md` — 266 lines
_Third-party artifacts — what they prove, what we adopt, what we reject_

- L18 — 1. The single most important finding: there is an HMI watchdog
- L53 — 2. Two display contracts, incompatible by construction
- L72 — 3. SDL + GLES is proven on this hardware, and is a real asset
- L94 — 4. `/dev/ipc/ioc/ch4` is confirmed as the input channel — twice
  - L103 — Message framing (from the author's sample output)
  - L116 — Soft buttons 1–8 carry three states each
- L136 — 5. `cicinput.c` — adopt with corrections
- L162 — 6. What changes in our plan
- L176 — 6. `miDrive v06.5` — an external CAN device for F-series (Arduino + Tellymate)
  - L186 — 6.1 What it establishes about the buses (PROVEN-STATIC — read the code)
  - L204 — 6.2 Decoders it uses (leads to verify, not truth)
  - L221 — 6.3 Steering-wheel buttons — a signal we have never captured
  - L233 — 6.4 Independent corroboration of the knob direction
  - L250 — 6.5 What this does NOT give us
  - L261 — 6.6 Open

## `CIC-VEHICLE-NETWORK-REVIEW.md` — 1390 lines
_CIC (BMW L6) — Vehicle-Network / Inter-ECU Layer_

- L9 — 0. Clarification — "connected via enet, same as OBD2?" (analyst note, not subagent output)
- L46 — A. Transport-driver inventory
  - L48 — A.1 Method
  - L63 — A.2 The bus / vehicle / transport drivers — full `<Process>` entries
  - L206 — A.3 What is NOT there
  - L230 — A.4 Presence / liveness matrix (the "started vs not started" distinction)
- L258 — B. MOST
  - L260 — B.1 Is `dev-mlb` present, started, and with what arguments?
  - L277 — B.2 Timing master or follower?
  - L296 — B.3 `lib/dll/devn-mlb.so` — the exported-symbol and string evidence
  - L379 — B.4 Is the MOST ring visible as an IP interface? — **Yes: `en6`**
  - L405 — B.5 MOST configuration data / FBlock-FktID tables
  - L446 — B.6 "MOST over IP" — resolving the leaked build path
- L509 — C. CAN — the highest-value unknown
  - L511 — C.1 Answer in one line
  - L515 — C.2 The absence, exhaustively
  - L535 — C.3 The priority target: **`lib/dll/libbmwqkcp.so.1` is NOT a CAN library**
  - L590 — C.4 `libsss_config`, `libpal_core`, `libdspipc`
  - L596 — C.5 What actually *is* the CAN path — with quotes
  - L678 — C.6 The IOC link — which `/dev` node carries CAN bytes
  - L729 — C.7 The CAN *data model* on the HMI side — `CPxyCANDevices*`
  - L754 — C.8 **C. verdict**
- L767 — D. The IO-Controller / FPGA bridge
  - L769 — D.1 The register map, from `/etc/sysregs-l6-7534.cfg` (151,142 B, 909 `<device>` rows, 16 distinct addresses)
  - L806 — D.2 `/dev` nodes actually exposed by each FPGA sub-block
  - L838 — D.3 Could the cluster or HUD hang off one of these? — analysis
- L853 — E. The interface graph
- L922 — F. Strings evidence in the binaries
  - L931 — F.1 Hit counts (raw, before interpretation)
  - L954 — F.2 `HUD` — the HUD hangs off the KOMBI (grouped)
  - L979 — F.3 `Kombi` — the cluster data contract (grouped)
  - L1043 — F.4 `CPxyVehicle` — 271 distinct signals, HMI-only
  - L1087 — F.5 `Cluster` — a false friend worth stating explicitly
  - L1106 — F.6 CAN / gateway / MCGW — see §C.5 and §C.7 for full quotes
  - L1115 — F.7 The 80 FBlock proxies in `HmiMain` — the complete vehicle-data surface
  - L1143 — F.8 The HMI's server-side surface (47 registered stub controllers)
  - L1166 — F.9 `libCoreFramework.A.so` — the HMI's message bus is **socket-based**
- L1183 — G. Vehicle configuration / coding layer
  - L1185 — G.1 The eeprom tree the app reads and writes (verbatim `/dev/eeprom/...` literals from the app)
  - L1204 — G.2 The write path, and why it is the same path as CAN
  - L1218 — G.3 `codingtool` — the parameter namespace, measured
  - L1241 — G.4 `/opt/bin/config` — the sanctioned feature-flag switch (a ksh script, not a binary)
- L1266 — H. Verdict
  - L1268 — H.1 Which physical transports actually carry cluster and HUD data
  - L1283 — H.2 Could the user's own code observe or inject this traffic without modifying BMW binaries?
  - L1303 — H.3 What is impossible from this dump, and what artefact would settle it
  - L1318 — H.4 One-line answer to the user's question
- L1324 — I. Outside knowledge, not verified here
- L1341 — J. Commands used (non-obvious ones only)

## `CICROOT-LIVE.md` — 278 lines
_CICROOT-LIVE — what the live `/proc/14/as` dumps of `CicHighEceUsaRoot` prove_

- L10 — 0. Bottom line
- L23 — 1. Dump geometry and the address arithmetic
- L64 — 2. What `0x084F92FC` actually is — the registry object, not allocator metadata
- L105 — 3. What the count 1983 means for the funcId problem
- L125 — 3a. The answer: the three absolute funcIds, decoded from live `.bss`
- L177 — 4. Names recovered from live memory
- L198 — 5. The MoCCA hypothesis, tested
- L234 — 6. If the transport is not MoCCA — candidates and what confirms each
- L252 — 7. What is missing, and the dumps that settle it
- L269 — 8. Evidence index

## `CICROOT-MOCCA.md` — 238 lines
_CICROOT-MOCCA — the component host: endpoint, dispatch, registry, video handlers_

- L11 — 0. Bottom line
- L25 — 1. Carve check (read-only re-derivation)
- L37 — 2. The resmgr path — it is a runtime parameter, not a literal (TASK 1)
- L62 — 3. The dispatch loop and how a method NAME becomes an id (TASK 2)
  - L64 — 3.1 Two transports exist; only one carries component requests
  - L78 — 3.2 The live component path: doorbell + shared "transfer area"
  - L91 — 3.3 Name → id: dense sequence numbers, assigned at registration
- L114 — 4. The registry: can a client enumerate or query bindings by name? (TASK 3)
- L142 — 5. The video handlers (TASK 4)
  - L144 — 5.1 What the taste declares (this is the wire contract)
  - L163 — 5.2 The bodies, and their real argument types
- L201 — 6. What a minimal client must send (TASK 5)
- L223 — 7. Corrections / additions to `CICROOT-TRANSPORT.md`
- L233 — 8. Evidence index

## `CICROOT-TRANSPORT.md` — 218 lines
_CICROOT-TRANSPORT — the video-sink service in `CicHighEceUsaRoot`: endpoint, ids, payload_

- L13 — 0. Bottom line
- L29 — 1. Carve (TASK 1)
- L51 — 2. The endpoint (TASK 2) — **not recoverable, and it is not a TCP socket**
  - L53 — 2.1 Negative proof for TCP (counts are real `mov.l` loads of the PLT stub, from the full 2.27 M-line disassembly)
  - L68 — 2.2 What the process actually publishes (PROVEN call sites, UNKNOWN path)
  - L92 — 2.3 The one component table that *is* recoverable (PROVEN)
- L111 — 3. The dispatch table and the three operations (TASK 3)
  - L113 — 3.1 How a method is addressed — by **name**, ids assigned at runtime
  - L145 — 3.2 The registry walk named in the brief
- L161 — 4. Parcel field order (TASK 4)
- L180 — 5. What a minimal client would have to send
- L197 — 6. What is still missing, and the cheapest way to settle each
- L212 — 7. Evidence index (scratch)

## `CONVENTIONS.md` — 156 lines
_Documentation conventions_

- L14 — R1 — One fact, one owner
- L28 — R2 — Every document opens with its own contract
- L47 — R3 — Every claim carries one of four labels
- L66 — R4 — Size discipline
- L78 — R5 — Naming
- L87 — R6 — Where each kind of file goes
- L101 — R7 — The index is part of the change
- L106 — R8 — Ledger discipline
- L113 — R9 — Reproducibility over prose
- L123 — R10 — Tools read data, never prose
- L146 — Anti-patterns, observed and banned

## `DECOMPILATION-CAMPAIGN.md` — 86 lines
_DECOMPILATION CAMPAIGN — remove the unknowns, in dependency order_

- L17 — Targets, in dependency order
- L36 — Outstanding car observations (read-only, cheap)
- L47 — What "done" means for the campaign
- L56 — Known corrections to older docs (found while carving — do not re-derive)

## `DISPLAY-PERFORMANCE.md` — 173 lines
_Display & graphics performance on the CIC — measured reference (2026-12-17)_

- L23 — 1. Platform facts that drive the numbers
- L35 — 2. Measured cost of every operation (PROVEN-HW)
- L58 — 3. How the cost is composed — and the ceilings
- L89 — 4. What does not help (all measured or proven; do not redo)
- L111 — 5. What this means for future work
- L132 — 6. The Doom stress test — record
- L155 — 7. Known issues and open items
- L165 — 8. Related documents

## `DOOM-PERF-HANDOFF.md` — 230 lines
_HANDOFF — Doom performance on the CIC (2026-12-16)_

- L9 — 1. Where the project stands
  - L26 — Already ruled out (do not redo)
- L32 — 2. THE MEASURED RESULT (this is the important part)
  - L46 — Conclusions (PROVEN on hardware)
- L62 — 3. The decision that is now open
- L89 — 4. Exact next steps
- L103 — 5. Operating rules you must follow (non-negotiable)
- L123 — 6. Files that matter
- L138 — 7. What "done" looks like
- L149 — CORRECTION 2026-12-17 — §2's conclusion is not supported by the bench that produced it
- L179 — RESULTS 2026-12-17 — p_bench v2/v3/v4 on the unit (PROVEN-HW)
- L208 — Doom on the fast path — 2026-12-17 (PROVEN-HW unless marked)
- L226 — CLOSED 2026-12-17 — doom-v5 result and stop decision (PROVEN-HW)

## `DOOM-PORT.md` — 248 lines
_Doom port for the BMW CIC head unit — design, mapping and risk_

- L22 — 1. Why not the stock `BMWDoom_0.2`
- L34 — 2. Layout
- L51 — 3. `DG_*` mapping
  - L63 — Colour and geometry
- L80 — 4. Screen path and cost
- L109 — 5. Input mapping
  - L129 — Decoder verification (PROVEN, on this Mac)
  - L141 — Engine-level verification (PROVEN, on this Mac)
- L153 — 6. Safety
- L168 — 7. Build
- L188 — 8. Running on the unit (NOT DONE HERE — procedure only)
- L208 — 9. Risks
- L240 — 10. What was and was not done

## `DOOM-V5-REPORT.md` — 110 lines
_Doom v5 — present thread, re-assert, hard keys, BACK quit, scaler unroll (2026-12-17, OFFLINE)_

- L5 — Files changed
- L28 — Tests
- L51 — Design notes
- L69 — Proposed car command (parent, user present)
- L76 — What to watch in doom.out
- L85 — How the stats show whether the overlap helps (the main unknown)
- L96 — Risks not eliminable offline

## `DSP-PATCH-ANALYSIS.md` — 194 lines
_DSP Patch Analysis — what the three `dvd_dm642.bin` word patches actually buy_

- L17 — 1. The three patches, verbatim
- L29 — 2. Verification against the image
- L44 — 3. What each site is: code, data or descriptor
  - L46 — 3.1 Byte order and alignment (settles "is the file word the instruction")
  - L50 — 3.2 The three sites in context
- L89 — 4. What actually changes, bit by bit (PROVEN-STATIC)
- L99 — 5. The verdict: codec, framing, or something else
- L108 — 6. Cross-check against what the host declares
- L117 — 7. Codec capability as the image itself states it (PROVEN-STATIC)
- L136 — 8. Decision consequence
  - L144 — The one test that settles the remainder (no DSP reset)
- L154 — 9. Reproduction
- L189 — 10. Correction and limits record

## `DSP-WRITER-PLAN.md` — 601 lines
_DSP-WRITER-PLAN — feeding our own H.264 clip to the DM642 without `dspload`_

- L37 — 0. The one-paragraph version
- L61 — 1. Why this can work at all without `dspload`
- L78 — 2. The exact call sequence, line by line
- L137 — 3. The message grammar
  - L150 — 3.1 Command channel — `dspipc_sendmessage(ch, size, block)`
  - L185 — 3.2 The opcodes the writer uses (all from `cicaalive.c`, `:240-258`)
  - L202 — 3.3 Stream channel — the packet and the descriptor
  - L223 — 3.4 The "MPEG" packet — sender side (PROVEN, `cicaalive.c:275-327`)
  - L246 — 3.5 Callbacks: what the DSP sends back
  - L270 — 3.6 Flow control
- L280 — 4. Video setup: the two packets that make the DSP decode
  - L282 — 4.1 Stream header (`cicaalive.c:366-385`)
  - L299 — 4.2 The 92-byte template (`cicaalive.c:370-372`)
  - L315 — 4.3 Per-frame packet (`live.inc:279-285`)
  - L335 — 4.4 The 1 MiB ES-ring wrap (PROVEN-HW, `cicaalive.c:329-364`)
  - L349 — 4.5 Audio: what actually starts the DSP clock
- L376 — 5. Shared memory: what the `0x840c` bytes are for
- L411 — 6. Can we use the same `/dev/dspipc/dm642.0/` channel the HMI's AA plugin uses, with stock firmware and no AA session?
- L468 — 7. Evidence table
- L492 — 8. What we built
- L527 — 9. B24 — the clip plan
- L570 — 10. First car probe

## `EMULATION-AND-DEV-LOOP.md` — 258 lines
_Emulation and the dev loop — what we can test without the car_

- L23 — 1. Can we run QNX locally? Yes, under QEMU — see §1a
- L48 — 1a. The QEMU emulator (`emu/`), status 2026-12-17
  - L53 — What runs (PROVEN-STATIC: reproduced on the Mac, logs in `emu/run/`)
  - L70 — Rebuild and run (R9)
  - L81 — QEMU bugs we found and fixed (PROVEN-STATIC; each one is a patch)
  - L95 — M2: our own binaries and a fake `ch4` (PROVEN-STATIC, 2026-12-17)
  - L118 — Gaps (each has a LEDGER ID)
- L134 — 2. Harness A — client-API fake (highest value)
- L167 — 3. Harness B — protocol transport fake (already 90% built for us)
- L194 — 4. Harness C — pixel preview at native resolution
- L205 — 5. The car-free probe we had not thought of: declaration cross-validation
- L228 — 6. Concrete dev loop this enables
- L247 — 7. What remains genuinely blocked on hardware

## `F13-PROFILE.md` — 143 lines
_F13 profile — would the Android Auto plugin's client code run on this build?_

- L17 — 1. Answer
- L24 — 2. The carve is the binary `kXlatF30` was generated from — PROVEN
- L42 — 3. The 47 fingerprints against the carve — PROVEN, none fail
- L77 — 4. The six IBA calls, translated for this build — PROVEN
- L102 — 5. Is `fs0p2` a fallback variant? — **No. Settled: same code, moved.**
- L120 — 6. Corroboration that does not use any shift table — PROVEN
- L136 — 7. What could still stop it (so the answer is "plausibly", not "certainly")

## `FINDINGS.md` — 774 lines
_BMW CIC Project — Findings & Status_

- L12 — 0. STATUS — both primary goals achieved ✅
- L25 — 0.1 MILESTONE — we build and run our own code on the CIC ✅ (2026-12-15)
  - L37 — Toolchain (working)
  - L45 — Two build defects found and fixed (both would recur silently)
  - L51 — Transfer to the unit (solved)
  - L61 — New assets
  - L66 — Still true / still unknown
- L73 — 0.2 DISPLAY LAYER — exclusive overlay, proven + its failure mode (2026-12-15)
  - L86 — Semantics, learned the hard way
  - L91 — Failure mode and recovery — the important part
  - L97 — Rules for ANY display-touching program (non-negotiable)
  - L105 — Input (knob) — DECODED and proven end-to-end
  - L123 — Four-way pad, tap vs hold, and dedupe (probed 2026-12-15)
  - L138 — `t_knob2` — two-axis, coalesced rendering (probed)
- L150 — 0.3 ACCESS UPGRADE — SSH works on the unit (2026-12-16) ✅
  - L164 — What it took
  - L178 — Not persistent, by design
  - L183 — Operationally important: our own uploader wedged the telnet path
- L199 — 0.4 VIDEO CAPTURE — `gf_vcap` works on this unit (2026-12-16) ✅
  - L245 — 0.4.1 The video plane is real: CID 28 (PROVEN-HW, 2026-12-16)
- L278 — 0.5 INPUT VIA `/dev/ipc/ioc/ch4` — confirmed, and it is the *same* data (2026-12-16) ✅
  - L297 — Why it looked absent: our framing model was over-fitted
  - L311 — Consequence
  - L321 — Concurrency and reliability, settled by measurement (2026-12-16)
  - L345 — 0.4.2 CAMERA ON OUR PLANE — the video path works, the HMI reclaims it (2026-12-16)
  - L365 — 0.4.3 `ch4` carries HMI-BOUND traffic only (2026-12-16)
  - L384 — 0.4.4 VIDEO ON OUR PLANE, HELD — PROVEN (2026-12-16) ✅
  - L405 — 0.4.5 DEFECT FOUND — our exit leaves the HMI's camera view black (2026-12-16)
  - L428 — 0.4.6 THE GUARD IS A REAL WATCHDOG (A8, 2026-12-16) ✅
  - L459 — 0.4.7 `0xC30` IS NOT AN INPUT FRAME (corrected 2026-12-16)
  - L482 — 0.4.8 RAW FRAMES — `L = plen + 11` CONFIRMED BYTE-EXACT (A1b, 2026-12-16) ✅
  - L511 — 0.4.9 HARD KEYS — all seven codes proven by deliberate presses (2026-12-16) ✅
  - L535 — 0.4.10 WHEEL CONTROLS — a different family, partially mapped (2026-12-16)
  - L557 — 0.4.11 INSTRUMENT DEFECTS FOUND WHILE DOING THIS (fixed)
  - L575 — 0.4.12 THE DSP DECODES OUR OWN H.264 — but the output is not routed (2026-12-17) ✅/⚠
- L607 — 1. Live access — how to connect (CONFIRMED)
- L639 — 2. What we captured (all local, verified)
- L656 — 3. Firmware identity & flash partition map (verified)
- L675 — 4. Architecture & build model (from the forensic review)
- L697 — 5. Capabilities proven on the live unit
- L706 — 6. Known gaps
- L714 — 7. Next steps (all car-free)
- L730 — Appendix A — Firmware source investigation (dead ends, for reference)
- L742 — Appendix B — UDS/HSFZ diagnostics & SVK (reference)
- L749 — Appendix C — USB code-exec kit (`cic-usb/`) & AA reference
- L756 — Appendix D — Environments
  - L763 — CORRECTION 2026-12-17 — the VFB pixel encoding is `0xRRGGBBAA`, not BGRA8888 (§0.2)

## `FRAMEWORK-LIB-ROLES.md` — 124 lines
_FRAMEWORK-LIB-ROLES — which shipped library carries the plugin machinery, and is it a linkable client?_

- L7 — 0. Bottom line
- L18 — 1. Inventory
- L39 — 2. What each one actually is
- L48 — 3. Who links what
- L54 — 4. Where the client machinery really lives — the injection point
- L99 — 5. Minimum call sequence *if* we linked it
- L111 — 6. Verdict
- L118 — 7. Corrections to older documents (their text is not edited here)

## `GF-API-PROTOTYPES.md` — 1082 lines
_libgf.so.1 — `gf_vcap_*` / `gf_layer_*` recovered prototypes_

- L31 — 0. Method, ABI notes, and confidence legend
- L60 — 1. `gf_vcap_*` family
  - L85 — What `gf_vcap_update` actually does with `&vcap[8]`
- L97 — 2. `gf_layer_*` family
  - L125 — `gf_layer_choose_format`'s helper (not exported)
- L135 — 3. Layer order (display family)
- L147 — 4. Object layouts (INFERRED from the offsets above)
  - L151 — `gf_vcap_t` — 104 (0x68) bytes, allocated by `gf_vcap_attach`
  - L185 — `gf_layer_t` — 144 (0x90) bytes, allocated by `gf_layer_attach`
  - L220 — The `disp`/`dev` handle chain (MEDIUM confidence)
  - L235 — The driver state frame (124 bytes, `gf_layer_query_state` / `gf_layer_update`)
- L250 — 5. Hazards for hand-written declarations
  - L252 — 5.1 `gf_layer_update_multi` — stack smash, highest risk
  - L260 — 5.2 Out-parameters that get written (declare them as pointers, never as ints)
  - L275 — 5.3 Pointer chases / unbounded reads (crash or over-read if the arg is not what we think)
  - L294 — 5.4 Two setter families that *look* uniform but are not
- L309 — 6. PROVEN vs INFERRED
- L336 — Blacklist verification — bodies, not summaries
  - L395 — 1. `gf_layer_update_multi` — verdict: **CONFIRMED** (nuance: `pr` dies first)
  - L487 — 2. `gf_layer_choose_format` — verdict: **CONFIRMED** (caller obligation, not a bug)
  - L550 — 3. `gf_layer_set_blending` — verdict: **CONFIRMED**, and the "pointer" is a `gf_surface_t*`
  - L612 — 4. `gf_vcap_bind_to_layer` — verdict: **CONFIRMED**, and unbind is unreachable
  - L666 — 5. Corrections to earlier sections of this document
  - L700 — 6. Verdict summary
- L717 — Live declarations verified against the binaries
  - L793 — Caller-side corroboration (independent of the frame arithmetic)
  - L809 — Corrections we must make, ordered by danger
- L847 — Call-site defects found while verifying (static, PROVEN)
  - L854 — 1. `gf_surface_get_info` returns its out-pointer, and we branch on it as a status
  - L878 — 2. `gf_dev_attach`'s second argument — unresolved, but moot for us
  - L888 — 3. The one stack-argument case we could have got wrong, and didn't
- L898 — `lmgrSetOpacity` — recovered prototype (layermanager client)
  - L919 — Method
  - L933 — The body, in full
  - L971 — Argument 1 is a displayable cid, not a layer index
  - L989 — Caller-side corroboration: the shipped HMI uses all three arguments
  - L1010 — The one thing this pass could NOT establish
  - L1020 — Declarations and tooling
- L1031 — Addendum 2026-12-17 — `gf_surface_create`, `gf_draw_blitscaled`, `gf_draw_finish`
- L1063 — Addendum 2026-12-17 (b) — six more layermanager client prototypes, from the client and server code

## `HMIMAIN-CLIENT-IDIOM.md` — 187 lines
_HMIMAIN-CLIENT-IDIOM — how code inside `HmiMain` reaches a component provider_

- L14 — 0. Carve check (PROVEN)
- L33 — 1. The generic machinery
  - L43 — 1.1 The send/reply chain, step by step
  - L61 — 1.2 The "name → callable" step — answered honestly
- L79 — 2. The plumbing underneath — what the TCP server is for
  - L100 — 2.1 Resolving the `PXY-VIDEO-SERVICE.md` §3 contradiction
- L123 — 3. Is the machinery reusable from outside?
- L147 — 4. Worked example — the static TerminalUI plugin (inside the A4A unit)
- L176 — 5. Corrections to existing documents (do not edit theirs)

## `HMIMAIN-VIDEO-PATH.md` — 347 lines
_HmiMain — carve, build identity, and the real video/layer control path_

- L11 — 1. Carve result
  - L13 — 1.1 HmiMain
  - L35 — 1.2 DT_NEEDED cross-check (`probes/elf_exports.py --needed`)
  - L56 — 1.3 CicHighEceUsaSecond (bonus carve)
  - L65 — 1.4 Build fingerprint
  - L80 — 1.5 FINDING — the blueprint's `HmiMain` addresses do **not** land on functions in this carve
- L105 — 2. Method (so the numbers can be audited)
- L131 — 3. Answers
  - L133 — Q1 — Does HmiMain call the `lmgr*` client functions, or bypass them with `devctl()`?
  - L189 — Q2 — Does HmiMain import or call `gf_vcap_*`?
  - L202 — Q3 — What actually selects the video source and composites the video layer?
  - L288 — Q4 — Audio connection ids `0xC4` / `0x31` (brief)
- L304 — 4. The distinction that matters: is our `gf_vcap_set_input_source` the same mechanism as HmiMain's?
- L337 — 5. Evidence index (scratch)

## `INDEX.md` — 119 lines
_Documentation index — read this first_

- L18 — LIVE — changes every session
- L25 — PROVEN ON HARDWARE — the authoritative record
- L35 — REVERSE-ENGINEERING REFERENCE — the unit's own code and data
- L58 — EXTERNAL SYSTEMS — other people's code, assessed by us
- L67 — TOOLING AND PROCEDURE
- L75 — META
- L85 — Where a fact lives — the ownership table
- L112 — Machine-readable data (deliberately not in `docs/`)

## `INPUT-OWNERSHIP.md` — 209 lines
_INPUT-OWNERSHIP — can a non-HMI process own or suppress HMI input?_

- L26 — 1. Carve result (PROVEN)
- L51 — 2. `dev-ipc` channel semantics (PROVEN unless marked)
- L105 — 3. The complete devctl family (PROVEN — every comparison in the handler)
- L148 — 4. The HMI side — where input is received
- L165 — 5. Answer
  - L191 — Correction — the client-count devctl was measured and is NOT a client count (2026-12-17)

## `IPC-PROTOCOL.md` — 209 lines
_IPC-PROTOCOL — `CHBIpcProtocol` / `CGIpcProtocol`, and the channel a client would actually use_

- L9 — 0. Bottom line
- L20 — 1. The class, located
- L35 — 2. `init` — the device, the fd, the two threads
- L57 — 3. The frame on the wire
- L85 — 4. What it actually carries — and why that rules it out
- L116 — 5. The channel that does exist: MoCCA V2, and how a peer really joins it
- L142 — 6. And HmiMain? — it is not a MoCCA peer
- L168 — 7. What a native client must do — or why it cannot
- L188 — 8. The one car-side observation that would settle the rest
- L202 — 9. Evidence index

## `LEDGER.md` — 184 lines
_LEDGER — open items, one line each_

- L16 — A. Blocked on the car — probes already designed
- L49 — B. Car-free investigations
- L94 — C. Defects confirmed in our own code
- L105 — D. Resolved this session (kept so the trail is not lost)
- L142 — E. Deferred design decisions
- L153 — F. Unresolved claims (small, deliberately not acted on)
- L167 — Next three actions
  - L173 — Correction 2026-12-17 — F5 and "no layermanager server in the dumps"
  - L180 — Update 2026-12-17 — B27 CLOSED; Doom work stopped (user decision)

## `LIBRARY-INVENTORY.md` — 138 lines
_Library inventory — what the unit already provides vs. what we compile_

- L16 — QUESTION A — What the unit already provides
  - L18 — A.1 By function
  - L40 — A.2 The ten libraries asked about — direct answers
  - L55 — A.3 Names that lie (confirmed by exports)
- L76 — QUESTION B — What is worth compiling ourselves
- L100 — QUESTION C — Header availability in the SDK
  - L130 — Biggest single gap

## `LMGR-SERVER-FINDINGS.md` — 100 lines
_FINDINGS-LMGR — lmgrLockDisplay / Unlock, viewports, Resize, GetDimension_

- L6 — Sources
- L19 — 1. Prototypes
- L40 — 2. Semantics
  - L42 — Lock / Unlock — answer to (a): **it cannot keep the HMI off the screen**
  - L59 — Viewports — answer to (b): **no hardware scaling expected**
- L69 — 3. Probe: out/gfx/p_lock_main.c
- L76 — 4. Proposed car commands (parent, user present; NOT run)
- L89 — 5. Risks

## `MOCCA-CLIENT-PROTOCOL.md` — 219 lines
_MOCCA-CLIENT-PROTOCOL — slot claiming, the envelope, the reply, the serializers_

- L10 — 0. Bottom line
- L22 — 1. TASK 1 — slot claiming
  - L24 — 1.1 The object is shared — proof is in the fd
  - L38 — 1.2 Where a slot lives in the file
  - L48 — 1.3 The record, and who writes it
  - L65 — 1.4 Decisive: the receive path never looks at a record
  - L83 — 1.5 What a newcomer must write (**PROVEN** mechanically; the mmap note is **INFERRED**)
  - L94 — 2.1 The doorbell (12 B, **PROVEN**)
  - L105 — 2.2 Nothing follows it on the wire — the length is a separate message
  - L112 — 2.3 The stream object, and why the first read blocks
  - L131 — 2.4 What those bytes are (input to §4)
- L142 — 3. TASK 3 — the reply
- L156 — 4. TASK 4 — the serializers
- L173 — 5. TASK 5 — the verdict
  - L175 — 5.1 What is provable today (transport)
  - L189 — 5.2 What is missing, precisely
  - L197 — 5.3 Routes, cheapest first
- L207 — 6. Corrections to earlier documents
- L216 — 7. Evidence index

## `MOCCA-ENCODER.md` — 199 lines
_MOCCA-ENCODER — inverting the provider's decode path into a client's byte order_

- L10 — 0. Bottom line
- L24 — 1. Carve
- L28 — 2. The serialization primitives (TASK 1)
  - L30 — 2.1 There is exactly one I/O primitive
  - L51 — 2.2 The two request classes transfer the 16-byte header and nothing else
  - L60 — 2.3 The field primitives, and their widths
  - L73 — 2.4 Field order on the wire = call order in the class function
  - L81 — 2.5 The "tagged 16-byte variants" are an in-memory argument container, not a wire record
- L93 — 3. One decode end-to-end (TASK 2)
  - L115 — 3.1 `startVideoGrabbing(ESink)` — what is actually on the wire
  - L128 — 3.2 `requestStartVideoSource(byte* source)`
  - L134 — 3.3 `buildVideoConnection(source:u8, sink:u8, sessionHandle:u64)`
- L147 — 4. The pointer and the u64 (TASK 4 — the inversion itself is §2.3–2.4 and §5)
- L155 — 5. Verdict per op, and exactly what is missing
- L177 — 6. Corrections to earlier documents (found while inverting)
- L188 — 7. Single most useful next step
- L195 — 8. Evidence index

## `MOCCA-FUNCID.md` — 157 lines
_MOCCA-FUNCID — how `buildVideoConnection` / `startVideoGrabbing` / `requestStartVideoSource`_

- L10 — 0. Bottom line
- L24 — 1. Carve and entry points
- L30 — 2. The registration loop that assigns the number
- L56 — 3. Table 1 — `CPVideoSinkDevImpl` collect, entry `0x81b7b18`
- L81 — 4. Table 2 — `CPVideoConnectionMasterDevImpl` collect, entry `0x81bfa80`
- L106 — 5. The arithmetic chain, and where it stops
- L134 — 6. Literal funcIds in the binary: none usable
- L145 — 7. The one observation that settles it — and the evidence index

## `MOCCA-TRANSFER.md` — 212 lines
_MOCCA-TRANSFER — the shared-memory transfer area and how a foreign process could enter it_

- L8 — 0. Bottom line
- L23 — 1. Carve check (read-only re-derivation)
- L31 — 2. TASK 1 — the transfer area
  - L33 — 2.1 The name (PROVEN)
  - L46 — 2.2 Size and layout (PROVEN, every field anchored)
  - L79 — 2.3 Create vs open, and the protection scheme (PROVEN)
  - L93 — 2.4 Topology — the one thing the dump does not settle
- L101 — 3. TASK 2 — the deserializer table (and a correction)
- L132 — 4. TASK 3 — the client's minimum job
- L158 — 5. TASK 4 — the transport trigger (there is no pulse)
- L171 — 6. What a minimal native client must do
- L204 — 7. Evidence index

## `MODEL-NAMESPACE.md` — 492 lines
_`raDataRequestModel` name namespace — BMW CIC (Harman "BMW L6", QNX 6.3.2, SH-4)_

- L21 — 1. Method and corpora
- L51 — 2. The mechanism
  - L53 — 2.1 `raDataRequestModel` (id + name, plugin-declared)
  - L86 — 2.2 CDS — the second, richer name API
  - L110 — 2.3 Name → id / type table (evidence)
- L126 — 3. Namespace A — `raDataRequestModel` (14 names, plugin-visible)
- L173 — 4. Namespace B — CDS (94 names, exported `libAppFramework` API)
- L298 — 5. What a model entry *is* (type/shape)
- L318 — 6. Other dotted literals — NOT data models (do not mistake these)
- L342 — 7. Decisive question: Kombi and HUD
- L377 — 8. Version / build / coding gating
- L396 — 9. Exact call shape a plugin uses
  - L398 — A. Today's proven path (`raDataRequestModel`)
  - L432 — B. The richer, unproven path (CDS by name)
- L455 — 10. Evidence index
- L480 — 11. Reading the answer for the project

## `NATIVE-API-RECOVERY.md` — 1031 lines
_Native API recovery — what the CIC exposes without HmiMain_

- L25 — 1. Why this matters
- L40 — 2. The recovered surface
  - L42 — 2.1 Display plane control — `libgf.so.1` (336 exports)
  - L64 — 2.2 Video input selection — `gf_vcap_*` (the decisive find)
  - L107 — 2.2a Hand-declaration hazards — **verified against the bodies**
  - L154 — 2.3 Layer manager — `libproject_qnxapp_collect_srvlayermanager_client.so` (75 exports)
  - L182 — 2.4 Audio routing — `libaudiomatrixservice.so` — **REFUTED as the routing layer** (77 exports)
  - L211 — 2.5 DSP — `libdspipc.so` + `dspipc-dm642.so`
  - L217 — 2.6 GL / GLES — resolve in our favour, with a caveat
- L240 — 3. Corrections to earlier documents
- L257 — 4. What is still unproven
- L283 — 5. Next probes, ordered by cost
  - L285 — Car-free (can run now)
  - L298 — Hardware (needs the unit powered)
- L316 — 6. What this changes
- L336 — Audio matrix reachability
  - L348 — 7.1 What `AudioMatrix_Init` actually does (PROVEN)
  - L390 — 7.2 The framework boundary is a layer *above* the plain API (PROVEN)
  - L426 — 7.3 What a "channel" and a "matrix node" are (PROVEN)
  - L469 — 7.4 The library does no audio I/O whatsoever (PROVEN)
  - L478 — 7.5 Consequence for the Android Auto work (INFERRED)
  - L494 — 7.6 Safest first hardware probe (read-only in effect)
  - L516 — 7.7 Risk
  - L531 — 7.8 What I could not establish
- L554 — Media engine (mme/mmedia) as the connection layer
  - L569 — 8.1 What each library actually is (PROVEN)
  - L603 — 8.2 `mme_connect` — what the connection is (PROVEN)
  - L651 — 8.3 The message frame, and what an MME "channel" is (PROVEN)
  - L726 — 8.4 `libmmedia` — `MmAcquireChannel` is a filter pad (PROVEN)
  - L747 — 8.5 The service side is present and running (PROVEN)
  - L775 — 8.6 Consequence for 0xC4 / 0x31
  - L792 — 8.7 Alternative path — ALSA is the transport, but not the switch (PROVEN + INFERRED)
  - L857 — 8.8 Risk — would a second user fight the running service?
  - L885 — 8.9 What is still undetermined, and the smallest probe that settles it
- L933 — Audio, part 3 — the mode that makes the whole question moot
  - L958 — What that means for the standalone architecture
  - L965 — The one hard constraint that remains
  - L991 — Defect found in our own tooling
  - L999 — Why this is correct but not universal — the Combox dependency

## `PLAN-VISION.md` — 171 lines
_BMW CIC Head Unit — Custom Software_

- L7 — Targets — a programmable head unit
- L17 — The target
- L30 — How Android Auto works
- L44 — Getting in and pushing code
- L60 — CIC filesystem map
- L77 — State of the art — what works, where it stalled
- L96 — The toolchain problem
- L106 — Gap analysis — work remaining by layer
- L125 — The HUD and instrument cluster
- L145 — Resources

## `PLUGINAPP-CONNECTOR.md` — 320 lines
_`bmw::IPluginAppConnector` — vtable reconstruction, semantics, and usability verdict_

- L14 — 1. Symbol inventory
  - L21 — 1.1 `PluginAppConnector` — 8 symbols, complete set
  - L37 — 1.2 `PluginConnector` — **0 symbols**
  - L39 — 1.3 Other `Connector` symbols (43) — all unrelated multimedia classes
  - L45 — 1.4 Framework-side exports
- L65 — 2. Vtable reconstruction at `0x9236d28`
  - L85 — 2.1 `CLocalPluginAppConnector` vtable (`0x9236c84`) and per-slot purpose
- L127 — 3. Manifest handling: what `pluginAppConnector` accepts, and what `id 0` means
  - L129 — 3.1 The loader's vocabulary (HmiMain `.rodata` @ `0x9151e08` … `0x9152260`)
  - L159 — 3.2 What the values actually are — from the *live filesystem*
- L195 — 4. Direction and shape
- L246 — 5. Usability: could a third-party plugin obtain it from inside `create()`?
  - L267 — Verdict
- L277 — 6. The route that *does* exist (bonus, and more useful than the connector)
- L302 — Appendix — reproduction notes

## `PROBE-BINARIES.md` — 1073 lines
_PROBE-BINARIES — the CIC probe binaries built 2026-12-16_

- L26 — 0. Build and the stub-symbol change
  - L66 — Build proof (host side, no unit)
- L108 — 1. `p_layers` — read-only layer inventory
- L176 — 2. `p_vcap` — source scan without plane ownership
- L251 — 3. `p_ch4` — input reader on `/dev/ipc/ioc/ch4`
- L355 — 4. Offline validation already done (not hardware)
- L378 — 5. What could not be implemented, and why
- L405 — 6. `p_plane` — video-plane takeover, and `p_guard --state`
  - L419 — 6.1 Invocation
  - L459 — 6.2 State file (the contract with the guard)
  - L475 — 6.3 Call order (and why it is this order)
  - L501 — 6.4 What it refuses to do (PROVEN by the import table, not by promise)
  - L557 — 6.5 Pass/fail criteria (all UNTESTED)
  - L584 — 6.6 `p_guard --state` — what changed
  - L604 — 6.7 Corrections while adding this probe
  - L630 — 6.8 Known limits
- L648 — 7. `p_plane` no-bind mode — the displayable experiments (added 2026-12-16)
  - L653 — 7.1 Why the mode exists
  - L674 — 7.2 Flags
  - L704 — 7.3 Why `--opacity` still refuses without `--orig-opacity`
  - L719 — 7.4 State file and the owner file (crash recovery)
  - L754 — 7.5 Safety, unchanged in spirit and stricter in one place
  - L770 — 7.6 Offline verification (done, 2026-12-16)
  - L799 — 7.7 The three experiments, in order
  - L900 — 7.8 Known limits of the no-bind mode
- L918 — 8. `p_plane` vcap mode — a source and the plane in the same run (added 2026-12-16)
  - L923 — 8.1 Why the mode exists
  - L937 — 8.2 Flags — what changed
  - L954 — 8.3 Call order in vcap mode
  - L986 — 8.4 The decisive experiment
  - L1016 — 8.5 What each outcome means
  - L1030 — 8.6 Risks this run carries that the current guard does not cover
  - L1057 — 8.7 Import-table note (the one criterion this change cannot meet)

## `PXY-VIDEO-SERVICE.md` — 197 lines
_PXY-VIDEO-SERVICE — who serves `CPxyVideoSink`, and what a native client needs_

- L14 — 1. Bottom line
- L25 — 2. Client side — what `HmiMain` actually contains
  - L29 — 2.1 Complete IPC census (PROVEN)
  - L47 — 2.2 The three proxy classes (PROVEN anchors)
  - L70 — 2.3 What the property setter does (PROVEN, local-only)
- L78 — 3. The transport library that *is* in the dump
- L95 — 4. Provider side — who owns the service
  - L97 — 4.1 Owning process (PROVEN)
  - L104 — 4.2 Service-name strings — static binding table (PROVEN)
  - L125 — 4.3 Address scheme (PROVEN)
  - L133 — 4.4 Message shape — **not recovered**
- L150 — 5. Correction to an existing doc
- L160 — 6. Process map (from `private/dumps/CICDUMP-20261215-1321/info/pidin.txt`)
- L174 — 7. What a native client would need
- L188 — 8. Evidence index

## `REVIEW-PACKET.md` — 155 lines
_Review packet — 2026-12-15 car-free investigation_

- L24 — 1. How to review this
- L53 — 2. Claim ledger
- L90 — 3. Corrections issued today
- L109 — 4. Open questions — hardware only
- L128 — 5. Documents written today
- L147 — 6. What is NOT claimed

## `SCREENSHOT-FEASIBILITY.md` — 403 lines
_SCREENSHOT-FEASIBILITY — does `lmgrScreenshot` capture the composited screen, or only the graphics plane?_

- L33 — 1. Verdict
- L59 — 2. Method — every call resolved, not guessed
- L81 — 3. `lmgrScreenshot` @ 0x2790 — annotated, 188 bytes (PROVEN-STATIC)
- L164 — 4. The request on the wire
- L200 — 5. Same device, same family — the layermanager command map (PROVEN-STATIC)
- L229 — 6. Where the output goes
- L241 — 7. Why this cannot be the video plane
- L266 — 8. The sibling that *might* have been the answer — `gf_display_snapshot` (libgf 0x8580)
- L294 — 9. Reachability, risk, cost
- L313 — 10. Prototype
- L331 — 11. The one cheap test that would settle the INFERRED half
- L347 — 12. Confidence
- L365 — 13. Reproduce

## `SDL-INTO-LAYERMANAGER.md` — 391 lines
_Can SDL render into our layermanager VFB?_

- L17 — 0. Verdict
- L54 — 1. What this library actually is (and is not)
  - L71 — Recovered source structure (PROVEN — strings + DWARF CU names)
- L108 — 2. `SDL_VideoInit` → `qnxgf_videoinit`, instruction by instruction
- L157 — 3. The pivot: where `gf_surface_attach_by_sid` is called, and with what SID
- L206 — 4. Injection-point audit — all negative
- L221 — 5. GLES
- L283 — 6. Concrete options for us, ranked by risk
  - L285 — A. SDL as a library only — no video driver, no display ownership. **Lowest risk.**
  - L304 — B. GLES in the cooperative path, using libgf's EGL directly — **medium risk, highest payoff.**
  - L321 — C. Interpose SDL's GF calls so its video driver uses our SID — **high risk, needs N caveats.**
  - L334 — D. Copy the Doom contract (`slay -h HmiMain` + watchdog flag). **Rejected.**
  - L346 — E. Fork/patch the driver's two constants and rebuild. **Not available.**
- L352 — 7. What has to be tested on the car
- L370 — 8. Evidence index (addresses are file/link vaddrs in `libSDL_g.so.1`)

## `SSH-ON-CIC.md` — 954 lines
_SSH on the CIC — can we run `sshd` from the AA port instead of telnet?_

- L17 — 1. Verdict
- L23 — 2. What we actually hold
- L35 — 3. Can it build against our SDK?
  - L37 — 3.1 What `build.sh` expects
  - L56 — 3.2 Where the build must run
  - L64 — 3.3 The gate that makes this low-risk
- L87 — 4. What ships
- L109 — 5. Entropy
- L127 — 6. Config and keys — no writes to the read-only IFS
  - L129 — 6.1 Root cause of "you must give `sshd` a home", and why we skip it
  - L138 — 6.2 Minimal working `sshd_config`
  - L179 — 6.3 Keys: generate on the Mac, not on the unit
- L191 — 7. The privilege-separation account — the one real design decision
- L214 — 8. Shortest path: build → upload → run
  - L216 — 8.1 Build (host, no unit contact)
  - L244 — 8.2 Upload (telnet/FTP, write mode)
  - L290 — 8.3 Run (foreground of a backgrounded subshell)
  - L308 — 8.4 What is most likely to fail first
- L312 — 9. Risks and mitigations
- L327 — 10. Rollback — commands, and what "telnet only" looks like
- L355 — 11. What only the unit can settle
- L367 — 12. Tracking
- L380 — Build result (2026-12-16)
  - L390 — What actually ran
  - L417 — The configure line — variant B, exactly as run
  - L448 — The four artifacts
  - L469 — The gate against their hardware-proven table (§3.3)
  - L487 — Link check against the unit's own libraries
  - L507 — What deviates from this document's earlier assumptions
  - L518 — What is still only the unit's to settle
- L535 — Deployment runbook (2026-12-16)
  - L545 — R0.1 The bundle
  - L578 — R0.2 Corrections to the sections above — read before typing
  - L591 — Phase 0 — pre-flight (read-only, ~2 min)
  - L640 — Phase 1 — upload and verify
  - L753 — Phase 2 — run
  - L826 — Phase 3 — validate (key-only, from the Mac)
  - L874 — Phase 4 — rollback
  - L917 — R0.3 Failure modes, most likely first
  - L941 — R0.4 What this runbook still does not know

## `SYMBOL-USAGE-AUDIT.md` — 120 lines
_Symbol-usage audit — which APIs BMW's own binaries actually call_

- L17 — Headline — the decision-relevant answers
- L44 — The matrix
- L84 — Detail on the four questions that changed or confirmed a belief
- L105 — Limitations (read before quoting a verdict)

## `VCAP-STRUCT-VALIDATION.md` — 603 lines
_VCAP-STRUCT-VALIDATION_

- L21 — 1. Method
- L36 — 2. Part A — `disp_vcap_channel_*` layouts (two independent computations)
  - L38 — 2.1 Hand computation from the header — PROVEN (arithmetic)
  - L103 — 2.2 Compiler computation, SH4 little-endian — PROVEN (compiled)
- L134 — 3. Part B — what `gf_vcap_t` actually is (PROVEN offsets)
  - L139 — 3.1 Allocation — PROVEN
  - L157 — 3.2 Every field write, recovered — PROVEN (instruction quoted)
- L201 — 4. Part C — the base-offset test: is a `props` struct embedded in the object?
- L235 — 5. Part D — `gf_vcap_update` → `iod_vcap_update`: what actually crosses the driver boundary
  - L239 — 5.1 `gf_vcap_update` @ `0x16de0` — PROVEN
  - L265 — 5.2 What `iod_vcap_update` @ `0xe720` does with it — PROVEN
  - L286 — 5.3 How many bytes does `__movstr_i4_even(dst, src, 10)` copy? — PROVEN by emulation
  - L304 — 5.4 The message that reaches the driver — PROVEN layout
- L345 — 6. Verdict
- L365 — 7. What our declarations must say
- L398 — 8. Confidence
- L415 — 9. Reproduce
- L451 — 6. DISPUTED — the copy length in `iod_vcap_update`
  - L471 — Evidence for 104 − 16 = 88
  - L482 — Evidence for the ~10-byte reading
  - L487 — What I could establish myself
  - L498 — Consequence
- L512 — 6.1 RESOLVED — the callee is `__movstr_i4_even`, not `memcpy`
  - L518 — Step 1 — the copy target, resolved through the relocation tables (PROVEN)
  - L551 — Step 2 — what `N` means to that mover (PROVEN at instruction level)
  - L569 — Step 3 — what that means for the message
  - L589 — Corrected claim

