# Third-party artifacts — what they prove, what we adopt, what we reject

**Date:** 2026-12-16
**Source:** SpoolStreet thread artifacts, supplied by the user: `third_party/cicinput/`
(input library), `third_party/BMWDoom_0.2/` (Doom port), and the author's `ipc-test`
notes. Author did this in 2017; unknown to us personally.

**Provenance labels.** These findings are **PROVEN-STATIC-FROM-ARTIFACT** —
derived from the shipped binaries and the author's own description. They are
**not** measured on our car. The author states his build was validated on an
**F30** (same 1280x480 panel), not an F13.

**Do not distribute.** `doom2.wad` is id Software's copyrighted game data. It
stays local; it is never committed, shared, or bundled.

---

## 1. The single most important finding: there is an HMI watchdog

From `BMWDoom_0.2/run.sh`, verbatim:

```sh
touch /HBpersistence/NO_HMI_WATCHDOG
export LD_LIBRARY_PATH=$LD_LIBRARY_PATH:/fs/usb0
slay -h HmiMain
./bmw_doom
slay -u HmiMain
```

The author's note: *"otherwise CIC reboots in about 30 sec after the script
suspends HmiMain"*.

Consequences, and they are architectural:

1. **`slay -h HmiMain` (suspend) triggers a watchdog reboot in ~30 s** unless the
   flag file exists. The unit enforces HMI liveness.
2. **`NO_HMI_WATCHDOG` is persistent** — it lives in HBpersistence, so it survives
   reboots and quietly disables a safety net for every future boot.
3. **Our design never suspends HmiMain**, so we never need that file. We take the
   screen through a layermanager displayable while HmiMain keeps running.
4. **We must not create `NO_HMI_WATCHDOG`.** If it is already present on the unit
   from a previous owner, that is worth knowing — a disabled watchdog masks
   hangs, including ours.
5. If our own code ever blocks or suspends HmiMain, the car reboots itself. That
   is a second, independent reason the supervisor must never touch HmiMain.

This is also the **explanation for the black-screen incident's cost**: we were
recovering with `slay HmiMain`, which is exactly the operation the watchdog
exists to catch.

### Correction (2026-12-18) — what is proven about this watchdog, and what is not

- **The ~30 s figure is third-party and untested on this unit.** It is the
  BMWDoom author's note quoted above. No one has timed it on this car, and the
  timeout is not attributable from code (`docs/BOOT-CHAIN.md` §4: "Timeout
  value: UNKNOWN"). Consequence 1 above should read "per the third-party
  author, ~30 s".
- **The mechanism is now proven from code** (`docs/BOOT-CHAIN.md` §4, T14):
  `CicHighEceUsaRoot` holds the only reader of `NO_HMI_WATCHDOG` (one `stat()`
  at `0x82f06f0`/`0x82f0744`). Flag present ⇒ the watchdog error is logged and
  ignored; flag absent ⇒ a component reset request + core dump. It is not a
  direct `reboot()`. That this escalates to a system reset is **inferred**.
- **`slay HmiMain` (terminate) is not a safe recovery either.** `starter.cfg`
  gives `HmiMain` `OnTerminate=IGNORE_ALL`, and the starter logs "should
  'ignore all': not restarted". A killed HMI is not restarted by the starter;
  what follows is **untested** and plausibly the same system-reset path.
- **The flag cannot rescue an HMI that never starts.** That case is the
  `HMIReady` timeout, which does not consult `NO_HMI_WATCHDOG` (inferred,
  BOOT-CHAIN §4 "Suspended ≠ absent").

---

## 2. Two display contracts, incompatible by construction

| | our path | Doom/SDL path |
|---|---|---|
| entry | `lmgrRegisterDisplayable(301)` | `SDL_Init` → QNXGF driver |
| talks to | `/dev/layermanager` (client lib) **and** `/dev/io-display` for `gf_dev` | `/dev/io-display` **directly** |
| layermanager coupling in the driver | yes (we call it) | **none** — `libSDL_g.so.1` exports 0 `lmgr*` symbols |
| needs HmiMain suspended | no | **yes** (`slay -h`) |
| needs watchdog disabled | no | **yes** if HmiMain is suspended |
| crash while owning | displayable left registered (recoverable) | HmiMain left suspended → reboot |

`bmw_doom` also opens `/dev/io-display` and `/dev/io-display/%s` directly, and
`libSDL_g.so.1` NEEDs `libGLES_CM.so.1`, `libhiddi.so.1`, `libsocket.so.2`.

**So: do not copy `run.sh`.** It works, but it does so by owning the display
device and suspending the HMI — the two things our design exists to avoid.

---

## 3. SDL + GLES is proven on this hardware, and is a real asset

- `libSDL_g.so.1` (2.4 MB, **not stripped, with debug info**) is the QNX
  **gf** SDL video backend: `qnxgf_sdl_to_gf_pixelformat`,
  `qnxgf_gf_to_sdl_pixelformat`, `gf_renderdriver`, `gf_surface_attach_by_sid`,
  `gf_dev_attach`, `gf_createcursor`, `gf_addinputdevices`.
- `bmw_doom` (2.6 MB, **not stripped**) NEEDs `libGLES_CM.so.1` + `libSDL_g.so.1`
  and ran full-screen on a CIC, controlled by the iDrive controller.

That is an existence proof for GLES rendering on this silicon, and an unstripped
reference to learn the exercised API subset from — the thing `SYMBOL-USAGE-AUDIT.md`
could not give us from BMW's own binaries (which import EGL but not SDL).

**Open, and worth a targeted look:** the driver can attach a surface *by SID*
(`gf_surface_attach_by_sid`), which is exactly how we obtain the layermanager
VFB. If SDL can be made to render into *our* displayable's surface instead of
creating its own, we get SDL/GLES **inside** the cooperative path and neither
`slay` nor the watchdog flag is needed. Unproven; the Doom package gives us the
unstripped code to answer it.

---

## 4. `/dev/ipc/ioc/ch4` is confirmed as the input channel — twice

Independent of the trace port:

- `cicinput.c` opens `/dev/ipc/ioc/ch4` and pattern-matches 14 event types.
- `bmw_doom` contains the literal string `/dev/ipc/ioc/ch4` — a working,
  full-screen third-party app reads its input there.
- The author's `ipc-test` method uses the same channel (`ipc-test read4.ipc`).

### Message framing (from the author's sample output)

```
CE 01 0F 00 00 15 02 04 01 0C 00 04 00 FF 00 00 00 01 FA DE
^  .......................... ^  ^ payload ......... ^  ^ end
seq                             |  FF marks payload   FA DE
```

- first byte = message sequence number, wraps `00`→`FF`
- `FA DE` terminates every message
- `FF` separates the header from the payload
- payload length is carried in the header (e.g. `0C 00` = 12)

### Soft buttons 1–8 carry three states each

Author's pattern for the 1..8 buttons, `... 0C 0C 02 0C 00 08 00 FF` then
**8 status bytes**, one per button:

| value | meaning |
|---|---|
| `00` | released |
| `01` | **touch sensor active** — touched but not pressed |
| `02` | pressed |

That is new to us: our captures only ever contained the rotary/pad/knob frame
family. Touch-sensor state means hover/highlight is available before a press —
useful for menus, and impossible to discover from our existing logs.

The author notes steering-wheel media buttons are probably on the bus too, and
that cruise-control buttons are likely not.

---

## 5. `cicinput.c` — adopt with corrections

Adopt: the channel, the direction bitmask (`01` up, `02` right, `04` down,
`08` left in payload byte 4), the `1D`/`1E` family marker, and the hard-key codes
in payload byte 6 (`01` MENU, `02` BACK, `04` OPTION, `08` RADIO, `10` MEDIA,
`20` NAV, `40` TEL).

Verified against our captures (see the chat record): the assumed shape
`01 1D ?? ?? MASK 1D 01` holds across **287 frames** of `E5:01 0xC20`.

Reject / correct:

1. **`CIC_CENTER` is the pattern `{… 00, 1D, 01}`, which matches every pad
   *release*.** Any consumer treating CENTER as a press fires it on every release.
   Either it means "returned to centre" (rename) or it is a defect.
2. **No de-duplication.** Our captures show each physical event ~3× within ~2 ms.
   Their matcher reports every match.
3. **No tap/hold timing.** We have measured tap 0.15–0.66 s vs hold 1.57–2.02 s,
   with nothing in between; their library discards the duration entirely.
4. `fread` **one byte at a time**, and `static cic_input_data_t data` is shared
   across all 14 matchers.
5. The fixed header bytes are **build-specific** — they must be re-verified against
   our unit's stream before anything depends on them.

---

## 6. What changes in our plan

- **Input**: a device read on `ch4` replaces (or precedes) the trace-port reader.
  The two-reader contention question becomes moot — the supervisor can own `ch4`.
  Probe: open `ch4`, read, and compare against our trace text.
- **UI/3D**: SDL + GLES are real on this unit. Worth one investigation: can the
  QNXGF driver render into a layermanager-provided surface? If yes, we get
  SDL/GLES *inside* the cooperative display path.
- **Safety**: never `slay HmiMain`; never create `NO_HMI_WATCHDOG`. If the flag
  exists on the unit, note it and leave the watchdog enabled from our side.
- **Copyright**: `doom2.wad` never leaves this machine.

---

## 6. `miDrive v06.5` — an external CAN device for F-series (Arduino + Tellymate)

**Provenance.** `third_party/miDrive v06.5.txt` — an Arduino sketch (`miDrive.ino` essentially)
by the same 2012-era SpoolStreet author. It is **not** CIC software: it is a separate
device wired **directly to the car's CAN buses**, driving a Tellymate character-video
overlay. Version string says `0.6.4` while the filename says `06.5`; the 06.5 notes
describe float conversion and a passenger-door backrest action.

Read it as **field notes about the buses**, not as documentation about the CIC.

### 6.1 What it establishes about the buses (PROVEN-STATIC — read the code)

Two buses, both used simultaneously:

| bus | bit rate | carries |
|---|---|---|
| `k_can` | **100 kbit/s** | iDrive turning, iDrive press, steering-wheel buttons, passenger door |
| `pt_can` | **500 kbit/s** | engine RPM, engine temperature, brakes, vehicle speed, voltage, OBD (`0x7E8`/`0x7E9`), transmission sport button, seat backrest |

Twelve message identifiers are named in the sketch — `iDrive_turning_id`,
`iDrive_pressed_id`, `steering_wheel_btns_id`, `passenger_door`, `ENGINE_RPMc`,
`ENGINE_TEMPc`, `BRAKES`, `VOLTAGE`, `VEHICLE_SPEEDc`, `sport_btn_id`,
`backrest_driver_id`, `backrest_passenger_id`.

**The numeric IDs are NOT in this file.** They live in the absent header
`miDrive_CAN.h`. The only hex literals present are filter masks (`0x3FF`) and the
OBD request/response range (`0x7E8`, `0x7E9`) — do not mistake them for IDs.

### 6.2 Decoders it uses (leads to verify, not truth)

| signal | formula in the sketch |
|---|---|
| RPM | `((d[5] * 256) + d[4]) / 4` |
| oil / water temp | `1.8 * (d[1] - 48) + 32` and `1.8 * (d[0] - 48) + 32` (degrees F) |
| speed | `(((d[1] - 208) * 256) + d[0]) / 16` |
| voltage | `(((d[1] - 240) * 256) + d[0]) / 68` |
| brakes | `d[8] > 20` |
| passenger door open | `d[3] == 0xFD` |

Two of these are worth distrusting on sight, which is why this section says *leads*:
`d[8]` on an 8-byte CAN frame is out of range (either the library exposes a larger
buffer or it is a bug), and `CAN_TxMsg.data[5]` is written three times in a row in
the transmission-sport TX helper — a copy-paste artefact. A hobbyist sketch is
evidence of *what the author saw work*, not of what the bus guarantees.

### 6.3 Steering-wheel buttons — a signal we have never captured

```c
if (id == steering_wheel_btns_id && d[0] == 0xC0 && d[1] == 0x40)   // pressed
else if (id == steering_wheel_btns_id && d[0] == 0xC0 && d[1] == 0x00) // released
```

The author dates this from 2012 and used it for a "diamond" (favourite) button. Our
own captures contain **no** steering-wheel button family — we only ever exercised
the iDrive controller. If we want wheel buttons, this is where to start looking, and
it is a different FBlock from anything we have decoded.

### 6.4 Independent corroboration of the knob direction

The sketch comment:

> *"Byte F5 (data byte 3) increasing = right, decreasing = left … it is initialized
> to zero so we know it needs to be set to whatever byte value currently represents
> the knob starting position"*

That is a **third independent source** agreeing with our decode (increase = right,
decrease = left), after our own capture and the AA plugin's keymap.

**One honest difference:** he reads a **single byte** (`data[3]`) because he only
needs the sign; our FBlock payload carries a **16-bit** position
(`01 1D <cnt> <posHi> <posLo> 1E 00`, e.g. `80 00` → `7F FF` → `7F FE` while turning
left). Same signal semantics, different width per transport. Use ours for magnitude,
his note for the sign convention.

### 6.5 What this does NOT give us

The CIC has **no CAN controller** — CAN reaches it as byte streams over the
FPGA↔IOC link and is republished as MOST FBlocks (`CIC-VEHICLE-NETWORK-REVIEW.md`).
This sketch therefore describes capability we **cannot copy**: it earns its
knowledge by being physically wired to the buses, which the CIC is not.

Its value to us is narrow and real: message semantics and decode formulas for
signals that eventually surface to the CIC as FBlocks, plus proof that the
steering wheel and the passenger door are readable on the bus.

### 6.6 Open

- **Numeric CAN IDs** (`miDrive_CAN.h`) — would let us map his names onto the
  frames we see in/IOC captures. Blocked on the original source.
- **Steering-wheel buttons** — never captured by us; needs a car session with a
  wheel button press while a full stream is recorded.
