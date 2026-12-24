# The Car app: live values and faults

`car/apps/car` shows what the car's control units say, read over the CIC's own diagnosis service (127.0.0.1:10200, "MOIP"): no OBD adapter, no
flash write. It is an app of the platform like any other ([native-apps.md](native-apps.md)): `cic car install car`.

## Pages

| Page | What |
|---|---|
| Live | the ticked values, each as a tile, a dial or a graph; engine speed also with shift lights. Press one: its last five minutes, highest and lowest, *Show on HUD*, *Shown as* |
| Faults | the fault memories of all control units that answer. Reading starts only when you ask for it; there is no clearing |
| Values | tick what Live shows, at most 16 |
| Record | the ticked values as CSV, `rec-01.csv` to `rec-12.csv` in the app's folder; the oldest is replaced |

**Max rpm** (page of the engine speed) is yours to set and only for drawing: red and all shift lights from there on. The engine does not tell it.
**On the head-up display** (with the `hud` app, [hud.md](hud.md)): engine speed as a bar or as a bent band with the gear, any other value as a bar; a second one in the
line above. Which source is shown is the user's order on the hud app's dashboard.

The connection stays open on every page and for 30 s after the last need. A fault reading takes it for itself. With the engine off and nobody
looking for ten minutes nothing is asked any more, so that the car can go to sleep.

## Only reading

`prepare.sh` changes the transport of [cic-bmw-diagnostics](https://github.com/josemalm32/cic-bmw-diagnostics) so that it lets through five services, whoever
asks: `1A`, `22`, `17`, `18`, `19`. One exception, allowed by the owner on 2026-12-23: the engine (address 12) keeps a temporary list of values in its RAM
(`2C`, lists F302 and F303), which makes one answer of up to eight values. `tests/test_car.py` tries every service byte.

## Engines

Live values: MSD85 of the N63 (index `0F1090`) only; `values.h`, one line per value, from BMW's own table of that control unit. Another engine is
recognised and left alone; its faults are still read.

On a 2012 F13 650i, engine idling and revved without load (2026-12-23, from an emulated CIC over the OBD cable, see below): boost, oil, coolant, rpm, intake air, load, fuel,
battery (586A; 460A is always 0 there), alternator load and temperature give plausible numbers; about 40 ms per answer, 12 rounds of eight values a second.
The other values, the fault reading and the app on the CIC itself: **untested**.

## Gear

The engine's own calculated gear (`5881`), so a manual gearbox has it too, in the same answer as the engine speed. **Untested on a car**: what it says in neutral
(taken as 0) and in reverse is not known; a number above 9 is not drawn.

## Build

`sh car/apps/car/build.sh` needs `third_party/cic-bmw-diagnostics` (v0.3.3). With `third_party/cic-komplett/catalog` beside it the fault texts of more control
units are built in; those are not for passing on.

## At the desk

`cic run --shadow car --enable-apps` runs the same app in the emulator on the real engine over the OBD cable, read only, and records it beside the session;
`--shadow SESSION.mirror` plays both back without the car ([emulator.md](emulator.md)). `cic test car` uses a stand-in.
