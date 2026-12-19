# `raDataRequestModel` name namespace — BMW CIC (Harman "BMW L6", QNX 6.3.2, SH-4)

**Verdict.** There *is* a name-based data API, and it is two-tiered:

1. **`<raDataRequestModel id="N" modelType="NAME"/>`** — the plugin-declared model. **14 names**
   total in this firmware (`vehicle.*`, `mmi.*`, `office.*`, plus bare `DateTime`). This is
   plugin-reachable today and already used by the working Android-Auto plugin.
2. **CDS (`bmw::PluginApp::cdsGetPropertyAsync`)** — a **94-entry** string namespace
   (`driving.*`, `controls.*`, `sensors.*`, `navigation.*`, `climate.*`, `engine.*`, `vehicle.*`,
   `hmi.*`, `entertainment.*`, `communication.*`) exported from `libAppFramework.A.so`, i.e. the
   same library the plugin already `dlsym`s. Richer, async, subscribe-capable, **but no plugin on
   this car uses it yet** — unproven, not proven-absent.

Cluster (Kombi) and HUD coverage is **thin**: one Kombi-sourced model (`DateTime`) and no HUD
model at all. Details in §7.

All work was read-only; scratch under `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/cic3`.

---

## 1. Method and corpora

`fs0p2.img` carved by ELF header scan (`\x7fELF`, class 1, data 1, `e_machine==42`), giving two
`ET_EXEC` SH-4 binaries. For both, **`vaddr = fileoffset + 0x8040000`** for the whole file
(verified against both `PT_LOAD` segments: `off 0x0 → vaddr 0x8040000`, `off 0x1139924 →
vaddr 0x917a924`; identical delta). Neither binary nor the three `.so`s carry section headers, so
symbols come from `PT_DYNAMIC → DT_HASH/DT_SYMTAB/DT_STRTAB`.

| artifact | carve | size | symbols |
|---|---|---|---|
| `HmiMain` | `fs0p2.img` @ `0x2989000` | 19,611,648 B | 20,133 hash chains / 20,128 named |
| `CicHighEceUsaSecond` | `fs0p2.img` @ `0x56D000` | 34,553,856 B | (nav app; not a model server) |
| `libCoreFramework.A.so` | `private/dumps/lib-…/lib/dll/` | 122,880 B | 731 |
| `libAppFramework.A.so` | same | 69,632 B | 421 |
| `libhmibidi.so` | same | 77,824 B | 63 (= FriBidi; irrelevant) |

Reusable corpora (built once) in `/private/var/folders/q5/zpjslcs961g5h9s4h9xw1cyw0000gn/T/opencode/cic3/`:

- `str_HmiMain.elf.n5.txt` (115,952 lines), `str_CicHighEceUsaSecond.elf.n5.txt` (238,562),
  `str_lib*` — `strings -a -n 5`
- `dyn_*.txt` — my `dyn.py` dynsym dumper (`<vaddr> <size> <type> <mangled name>`)
- carved ships: `HmiMain.elf`, `CicHighEceUsaSecond.elf`
- helpers: `dyn.py`, `group.py` (dotted-literal → owning TU), `tbl.py` (literal → pointer refs),
  `cds.py`, `otf.py`, `xref.py`

**`libhmibidi.so` is not the HMI bridge** — it is FriBidi (bidi text). The HMI ↔ vehicle bridge is
inside `HmiMain`.

---

## 2. The mechanism

### 2.1 `raDataRequestModel` (id + name, plugin-declared)

```
AAPlugin.xml:  <raDataRequestModel id="230" modelType="vehicle.location" />
               <raDataRequestModel id="231" modelType="mmi.language" />
```

`HmiMain` (the RHMI host) parses the plugin XML with `CHmiDescription` / `CRemoteAppDataRequestModel`
(its own factory registers the tag; error paths `Factory of %s was not found.` /
`Mapping was not found for %s.`). The `id` is **plugin-local and arbitrary** — PIM uses
`21/109/133/137/247/428`, the AA plugin uses `230/231` for the same kind of object. **The name is
the only portable key.**

Runtime path, plugin → CIC → plugin:

1. `bmw::PluginApp::addDataUpdateHandler(id, Delegate<bool(bmw::Parcel const&)>)` — handler keyed by
   the plugin-local id (export `0x0000b4cc`).
2. `bmw::PluginApp::activateDataUpdate(id, true)` (export `0x0000b04c`) → message to `HmiMain`.
3. `HmiMain` side, `CHmiCommunicator`: `"App id: %d. Activating data update of model %d."`,
   `"App id: %d. Getting data of model %d."`, `"App id: %d. Deactivating data update of model %d."`
   → resolves id → `CRemoteAppDataRequestModel` → its **`modelType` string** → provider lookup in
   `CCarDataServerRegistry`, which owns a **`THmiMap<THmiString<char>, ICarDataProvider*>`**
   (vtable `0x09249020`, singleton `m_pInstance` `0x0924900c`).
4. Provider (14 classes, §3) obtains a `CSvcFunctionProxy*` (`getCallback`) from the internal CIC
   service and watches it. On change → `CRemoteAppDataRequestModel::dataChanged(const
   CRemoteAppDataModelContent&)` (`0x08f2c1a0`) → `"App id: %d. Update data model %d."` →
   `PluginApp::invokeDataUpdate(id, parcel)` (`0x0000b34c`) → the plugin handler.
5. Handler decodes the `bmw::Parcel` with `Parcel::readWString / readUInt32 / readUInt16 / readBool /
   readInt16 / readWChar / readDateTime` (all exported).

Unknown `modelType` fails **silently** — no error string anywhere in `HmiMain` for a bad model type,
and `CCarDataServerRegistry` lookup just misses, so `dataChanged` never fires.

### 2.2 CDS — the second, richer name API

`libAppFramework.A.so` (the plugin library) exports, alongside `addDataUpdateHandler`:

| export vaddr | mangled symbol | meaning |
|---|---|---|
| `0x0000b788` | `_ZN3bmw9PluginApp19cdsGetPropertyAsyncERNS_11BasicStringIcEERKNS_8DelegateIbRKNS1_ItEEvvvEE` | one-shot async read **by name** |
| `0x0000b7e0` | `_ZN3bmw9PluginApp33cdsAddPropertyChangedEventHandlerERNS_11BasicStringIcEEjRKNS_8DelegateIbRKNS1_ItEEvvvEE` | subscribe **by name** + event mask |
| `0x0000b83c` | `_ZN3bmw9PluginApp36cdsRemovePropertyChangedEventHandlerERNS_11BasicStringIcEE` | unsubscribe |
| `0x0000b8b0` | `_ZN3bmw9PluginApp15invokeCDSUpdateERNS_11BasicStringIcEERNS1_ItEE` | dispatch (framework→plugin) |

Note the type: **name is `BasicString<char>`, value is `BasicString<ushort>` (wide string)** for both
read and subscription. The server side is `cds/CCarDataProperty.cpp` in `HmiMain`
(`getValueAsync`, `A4A_CDS_Property` group tag, `IPropertyCreator`), fronted by
`cds/CCarDataMainProvider.cpp` (`CCarDataProvider2`, `CCarDataServerRegistry`).

Every CDS property is a typed singleton template
`TPC<id, CCdsPropertyX>::getInstance(const THmiString<char>& name)`: the **numeric id (1…94) and a
concrete C++ class both encode the value's shape**, and the name is the registry key. Instantiation
objects live at `0x092efe04 … 0x092f06dc`.

**This is the architecture prize**: ~94 stable dotted strings, async, change-subscribable, in the
library the plugin already links.

### 2.3 Name → id / type table (evidence)

The resolver table is a contiguous literal block plus a matching mangled type-name block in
`cds/CCarDataProperty.cpp`:

- names: `0x1103c44 … 0x11044bc` (`vaddr 0x9143c44 …`), 94 null-terminated literals, **declaration
  order = property id 1…94**
- typed classes: `0x11044c0 …` — `3TPCILi<id>E<len><CCdsPropertyX>E` in the identical order
- nearby: `A4A_CDS_Property` `0x1103c1c`, `16IPropertyCreator` `0x1103c30`, `getValueAsync`
  `0x1103ad4`, and the coding log `"enabled & coded - id: %d - class: %s"` `0x1103b14`

`tp`-id ↔ class correspondence is independently confirmed by the dynsym instantiations (§4), which
is what lets me pair name[i] with id i with confidence.

---

## 3. Namespace A — `raDataRequestModel` (14 names, plugin-visible)

Literal block `0xfb2b60 … 0xfb2c64` in TU `CHmiGenMain.cpp` (which also holds
`HmiApp_HmigenMain_registerDataController`). Provider classes are the 14 `ICarDataProvider`
subclasses at `0xfb305c … 0xfb3310` (`providers/CKombiDateTimeProvider.cpp`,
`providers/CTTSStateProvider.cpp`, `providers/CParkingBrakeProvider.cpp`). Pairing is by
declaration order (same TU, same order) + name semantics + PIM.xml ground truth.

| # | `modelType` | provider | literal off | ground truth |
|---|---|---|---|---|
| 1 | `vehicle.speedlock` | `CSpeedLockProvider` | `0xfb2b7c` | PIM.xml id 247 |
| 2 | `vehicle.speed` | `CSpeedProvider` | `0xfb2b90` | — |
| 3 | `vehicle.mileage_in_km` | `CMileageProvider` | `0xfb2ba0` | — |
| 4 | `vehicle.tankrange` | `CTankRangeProvider` | `0xfb2bb8` | — |
| 5 | `vehicle.location` | `CLocationProvider` | `0xfb2bcc` | AA plugin id 230 (not used by PIM) |
| 6 | `office.messagescount` | `CMessagesCountProvider` | `0xfb2be0` | PIM.xml id 21 |
| 7 | `vehicle.acceleration` | `CAccelProvider` | `0xfb2bf8` | — |
| 8 | `mmi.units` | `CUnitProvider` | `0xfb2c10` | PIM.xml id 137 |
| 9 | `mmi.timezone` | `CTimeZoneProvider` | `0xfb2c1c` | — |
| 10 | `mmi.language` | `CLanguageProvider` | `0xfb2c2c` | AA plugin id 231 |
| 11 | `vehicle.vin` | `CVINProvider` | `0xfb2c3c` | — |
| 12 | `office.tts` | `CTTSStateProvider` | `0xfb2c48` | PIM.xml id 109 |
| 13 | `vehicle.parkingbrake` | `CParkingBrakeProvider` | `0xfb2c54` | PIM.xml id 428 |
| 14 | `DateTime` | `CKombiDateTimeProvider` | `0xfb2b60` | PIM.xml id 133 |

Root prefixes: `vehicle.` ×8, `mmi.` ×3, `office.` ×2, and one **bare, rootless** name `DateTime`.

Completeness argument: there are exactly **14** `ICarDataProvider` subclasses and exactly **14**
names — a 1:1 registry. Caveat: the `DateTime` literal (`0xfb2b60`) sits in the *template-model*
literal group (`Phonenumber`, `Address`, `DateTime`, `URL`, `Richtext`), i.e. it is a shared,
deduplicated literal also used as an HMI text-model type. That it is nonetheless a valid
`raDataRequestModel` name is proven by `PIM.xml` line 226, not by adjacency alone.

**Ground truth from BMW's own plugin** — `private/dumps/live-ftp-…/mnt/EFS_RO/Hmi/data/ro/Plugins/PIM/PIM.xml`
(the only shipped plugin XML that uses `raDataRequestModel`):

```
line  31: <raDataRequestModel id="21"  modelType="office.messagescount" />
line 213: <raDataRequestModel id="109" modelType="office.tts" />
line 226: <raDataRequestModel id="133" modelType="DateTime" />
line 228: <raDataRequestModel id="137" modelType="mmi.units" />
line 234: <raDataRequestModel id="428" modelType="vehicle.parkingbrake" />
line 451: <raDataRequestModel id="247" modelType="vehicle.speedlock" />
```

So the shape used by BMW itself is exactly the AA plugin's shape.

## 4. Namespace B — CDS (94 names, exported `libAppFramework` API)

Literal block `0x1103c44 … 0x11044bc`, `cds/CCarDataProperty.cpp`. Index = property id.

Root counts:

| root | count |
|---|---|
| `driving.` | 19 |
| `controls.` | 16 |
| `sensors.` | 14 |
| `navigation.` | 12 |
| `climate.` | 9 |
| `engine.` | 8 |
| `vehicle.` | 8 |
| `hmi.` | 3 |
| `entertainment.` | 3 |
| `communication.` | 2 |

| id | name | typed class / variant | literal off |
|---|---|---|---|
| 1 | `driving.speedActual` | `CCdsPropertyCarSpeed`, `CCdsPropertyCarSpeed_L3` | `0x1103c44` |
| 2 | `driving.keyPosition` | `CCdsPropertyClampStatus` | `0x1103c58` |
| 3 | `driving.acceleration` | `CCdsPropertyAcceleration` | `0x1103c6c` |
| 4 | `driving.steeringWheel` | `CCdsPropertySteeringWheelAngle`, `CCdsPropertySteeringWheelAngle_L3` | `0x1103c84` |
| 5 | `driving.gear` | `CCdsPropertyGear` | `0x1103c9c` |
| 6 | `engine.status` | `CCdsPropertyEngineStatus` | `0x1103cac` |
| 7 | `engine.temperature` | `CCdsPropertyEngineTemperature` | `0x1103cbc` |
| 8 | `sensors.fuel` | `CCdsPropertyFuelStatus` | `0x1103cd0` |
| 9 | `vehicle.VIN` | `CCdsPropertyVIN` | `0x1103ce0` |
| 10 | `controls.cruiseControl` | `CCdsPropertyCruiseControl` | `0x1103cec` |
| 11 | `controls.convertibleTop` | `CCdsPropertyConvertibleTop` | `0x1103d04` |
| 12 | `climate.seatHeatDriver` | `CCdsPropertySeatHeatDriver` | `0x1103d1c` |
| 13 | `climate.seatHeatPassenger` | `CCdsPropertySeatHeatPassenger` | `0x1103d34` |
| 14 | `sensors.crash` | `CCdsPropertyCrashStatus` | `0x1103d50` |
| 15 | `driving.odometer` | `CCdsPropertyOdometer` | `0x1103d60` |
| 16 | `vehicle.time` | `CCdsPropertyTime` | `0x1103d74` |
| 17 | `vehicle.type` | `CCdsPropertyVehicleType` | `0x1103d84` |
| 18 | `controls.windshieldWiper` | `CCdsPropertyWindshieldWiper` | `0x1103d94` |
| 19 | `sensors.PDCStatus` | `CCdsPropertyPDCStatus`, `CCdsPropertyPDCStatus_Function` | `0x1103db0` |
| 20 | `climate.driverSettings` | `CCdsPropertyClimateDriverSettings` | `0x1103dc4` |
| 21 | `climate.passengerSettings` | `CCdsPropertyClimatePassengerSettings` | `0x1103ddc` |
| 22 | `climate.ACCompressor` | `CCdsPropertyACCompressor`, `CCdsPropertyACCompressor_ACFond` | `0x1103df8` |
| 23 | `climate.ACMode` | `CCdsPropertyACMode` | `0x1103e10` |
| 24 | `sensors.tirePressureWarning` | `CCdsPropertyTirePressure`, `CCdsPropertyTirePressure_L3` | `0x1103e20` |
| 25 | `vehicle.units` | `CCdsPropertyVehicleUnits` | `0x1103e3c` |
| 26 | `controls.lights` | `CCdsPropertyLightStatus` | `0x1103e4c` |
| 27 | `driving.shiftIndicator` | `CCdsPropertyShiftIndicator` | `0x1103e5c` |
| 28 | `driving.acceleratorPedal` | `CCdsPropertyAcceleratorPedal` | `0x1103e74` |
| 29 | `driving.brakePressure` | `CCdsPropertyBrakePressure` | `0x1103e90` |
| 30 | `engine.RPMSpeed` | `CCdsPropertyEngineRPMSpeed` | `0x1103ea8` |
| 31 | `driving.DSCActive` | `CCdsPropertyDSCStatus`, `CCdsPropertyDSCStatus_L3` | `0x1103eb8` |
| 32 | `engine.consumption` | `CCdsPropertyFuelConsumption` | `0x1103ecc` |
| 33 | `driving.clutchPedal` | `CCdsPropertyClutchPedal` | `0x1103ee0` |
| 34 | `driving.speedDisplayed` | `CCdsPropertyDisplayedSpeed` | `0x1103ef4` |
| 35 | `driving.parkingBrake` | `CCdsPropertyParkingBrake`, `CCdsPropertyParkingBrake_L3` | `0x1103f0c` |
| 36 | `driving.mode` | `CCdsPropertyDrivingMode`, `CCdsPropertyDrivingMode_L3` | `0x1103f24` |
| 37 | `navigation.GPSPosition` | `CCdsPropertyGPSPosition` | `0x1103f34` |
| 38 | `engine.info` | `CCdsPropertyEngineInfo` | `0x1103f4c` |
| 39 | `engine.torque` | `CCdsPropertyEngineTorque` | `0x1103f58` |
| 40 | `engine.maxTorque` | `CCdsPropertyEngineMaxTorque` | `0x1103f68` |
| 41 | `engine.powerclass` | `CCdsPropertyEnginePowerclass` | `0x1103f7c` |
| 42 | `navigation.GPSExtendedInfo` | `CCdsPropertyGPSExtendedInfo` | `0x1103f90` |
| 43 | `vehicle.country` | `CCdsPropertyCountry` | `0x1103fac` |
| 44 | `vehicle.unitSpeed` | `CCdsPropertyUnitSpeed`, `CCdsPropertyUnitSpeed_BC` | `0x1103fbc` |
| 45 | `vehicle.systemTime` | `CCdsPropertySystemTime` | `0x1103fd0` |
| 46 | `climate.ACSystemTemperatures` | `CCdsPropertyACSystemTemperatures` | `0x1103fe4` |
| 47 | `sensors.seatbelt` | `CCdsPropertySeatbelt` | `0x1104004` |
| 48 | `sensors.temperatureExterior` | `CCdsPropertyTempExtKombi`, `CCdsPropertyTemperatureExterior` | `0x1104018` |
| 49 | `sensors.temperatureInterior` | `CCdsPropertyTemperatureInterior` | `0x1104034` |
| 50 | `sensors.rain` | `CCdsPropertyRain` | `0x1104050` |
| 51 | `sensors.doors` | `CCdsPropertyDoors`, `CCdsPropertyDoors_L3` | `0x1104060` |
| 52 | `sensors.trunk` | `CCdsPropertyTrunk`, `CCdsPropertyTrunk_L3` | `0x1104070` |
| 53 | `sensors.battery` | `CCdsPropertyBatteryChargeStatus` | `0x1104080` |
| 54 | `controls.startStopStatus` | `CCdsPropertyStartStopStatus`, `CCdsPropertyStartStopStatus_L3` | `0x1104090` |
| 55 | `controls.startStopLEDs` | `CCdsPropertyStartStopLEDs`, `CCdsPropertyStartStopLEDs_L3` | `0x11040ac` |
| 56 | `controls.windowDriverFront` | `CCdsPropertyWindowDriverFront` | `0x11040c4` |
| 57 | `controls.windowPassengerFront` | `CCdsPropertyWindowPassengerFront` | `0x11040e0` |
| 58 | `controls.windowDriverRear` | `CCdsPropertyWindowDriverRear` | `0x1104100` |
| 59 | `controls.windowPassengerRear` | `CCdsPropertyWindowPassengerRear` | `0x110411c` |
| 60 | `controls.sunroof` | `CCdsPropertySunroof` | `0x110413c` |
| 61 | `controls.turnSignal` | `CCdsPropertyTurnSignal` | `0x1104150` |
| 62 | `controls.defrostRear` | `CCdsPropertyDefrostRear` | `0x1104164` |
| 63 | `controls.defrostFront` | `CCdsPropertyDefrostFront` | `0x110417c` |
| 64 | `climate.residualHeat` | `CCdsPropertyResidualHeat` | `0x1104194` |
| 65 | `driving.keyNumber` | `CCdsPropertyKeyNumber` | `0x11041ac` |
| 66 | `climate.ACHeatFlux` | `CCdsPropertyACHeatFlux (static id -99: not coded in this build)` | `0x11041c0` |
| 67 | `driving.brakeContact` | `CCdsPropertyBrakeContact` | `0x11041d4` |
| 68 | `controls.headlights` | `CCdsPropertyHeadlights` | `0x11041ec` |
| 69 | `sensors.seatOccupiedPassenger` | `CCdsPropertyOccupyingSeatPS`, `CCdsPropertySeatOccupiedPassenger` | `0x1104200` |
| 70 | `hmi.tts` | `CCarDataPropertyTTSState` | `0x1104220` |
| 71 | `entertainment.multimedia` | `CCdsPropertyMultimedia` | `0x1104228` |
| 72 | `entertainment.radioStation` | `CCdsPropertyRadioStation` | `0x1104244` |
| 73 | `entertainment.radioFrequency` | `CCdsPropertyRadioFrequency` | `0x1104260` |
| 74 | `communication.currentCallInfo` | `CCdsPropertyCallInfoCurrent` | `0x1104280` |
| 75 | `communication.lastCallInfo` | `CCdsPropertyCallInfoLast` | `0x11042a0` |
| 76 | `navigation.nextDestinationDetailedInfo` | `CCdsPropertyGPSNextDestDetailedInfo` | `0x11042bc` |
| 77 | `navigation.currentPositionDetailedInfo` | `CCdsPropertyGPSPositionDetailedInfo` | `0x11042e4` |
| 78 | `navigation.finalDestinationDetailedInfo` | `CCdsPropertyGPSFinalDestDetailedInfo` | `0x110430c` |
| 79 | `navigation.nextDestination` | `CCdsPropertyGPSNextDestination` | `0x1104334` |
| 80 | `navigation.finalDestination` | `CCdsPropertyGPSFinalDestination` | `0x1104350` |
| 81 | `navigation.guidanceStatus` | `CCdsPropertyGPSGuidanceStatus` | `0x110436c` |
| 82 | `navigation.units` | `CCdsPropertyGPSUnits` | `0x1104388` |
| 83 | `navigation.routeElapsedInfo` | `CCdsPropertyGPSRouteElapsedInfo` | `0x110439c` |
| 84 | `navigation.infoToNextDestination` | `CCdsPropertyGPSNextDestInfo` | `0x11043b8` |
| 85 | `navigation.infoToFinalDestination` | `CCdsPropertyGPSFinalDestInfo` | `0x11043dc` |
| 86 | `controls.interiorLights` | `CCdsPropertyColorSwitch` | `0x1104400` |
| 87 | `hmi.speedlock` | `CCarDataPropertySpeedlock` | `0x1104418` |
| 88 | `hmi.videolock` | `CCarDataPropertyVideolock` | `0x1104428` |
| 89 | `vehicle.language` | `CCdsPropertyVehicleLanguage` | `0x1104438` |
| 90 | `driving.ecoTip` | `CCdsPropertyEcoTip` | `0x110444c` |
| 91 | `sensors.PDCRangeFront` | `CCdsPropertyPDCRangeFront` | `0x110445c` |
| 92 | `sensors.PDCRangeRear` | `CCdsPropertyPDCRangeRear` | `0x1104474` |
| 93 | `driving.averageConsumption` | `CCdsPropertyConsumptionAvg` | `0x110448c` |
| 94 | `driving.averageSpeed` | `CCdsPropertySpeedAvg` | `0x11044a8` |

Notes: `<X>_L3` classes are the "Level 3" (newer vehicle generation) implementation of the same id;
`_Function`, `_BC`, `_ACFond`, `OccupyingSeatPS`, `TempExtKombi` are alternate/legacy
implementations. Id **66** `climate.ACHeatFlux` exists as a class but is only instantiated as
`TPC<-99, …>` — statically coded off in this build. `TPC<-99>` is also used as the "not coded"
fallback for a dozen others (cruise control, rain, seatbelt, climate passenger settings, …), so a
name can exist in the namespace yet return nothing on a given car.

---

## 5. What a model entry *is* (type/shape)

- **Not** a generic Variant on the plugin boundary. A model is **name → typed provider → a
  provider-specific `Parcel` payload**.
- `raDataRequestModel` encodings are per-provider and hand-decodable:
  - `vehicle.location` → wide string `"lat,lon"` with 2^32 = 360° (see `CAccelProvider`-style
    `%d,%d`, `CLocationProvider`, format `%d,%d`)
  - `vehicle.speed/…/acceleration` → packed digit strings `%d,%d`, `%d,%d,%d`
  - `mmi.language` → `UInt32` (but a numeric wide string is accepted too)
  - `office.messagescount` → `%d,%d,%d,%d,%d,%d,%d,%d` (counts per message type)
  - `office.tts` → `%d,%d,%d,%d,%s` (state, curBlk, nbBlk, langAvail, text)
- CDS properties are **typed C++ classes with a fixed numeric id** (the `TPC<id, Class>` template
  argument is the "size/type descriptor"), surfaced to a plugin as a **wide string** via
  `cdsGetPropertyAsync` / `changed`-events. `CCarDataProperty` also carries the change-notification
  machinery (`CCarDataPropertyChangedHandler`, `THmiStack<…>`, `CCdsEvent` event pool).
- A third, *id-only* accessor exists internally (`THmiMap<int, CCarDataProvider2*>`) for HMI-internal
  use; plugins cannot reach it.

---

## 6. Other dotted literals — NOT data models (do not mistake these)

The 587 distinct dotted literals in `HmiMain` are mostly *not* data. Verified owners
(`group.py` walks back to the nearest source-file literal):

| owner TU | count | what they are |
|---|---|---|
| `(literal pool, no .cpp)` | 626 | mixed: speech ids, OpenSSL `.c` filenames, font blobs |
| `CSpeechRuleIDMap.cpp` | 119 | **speech rule ids** (`radio.menu_1`, `settings.menu_2_1`, `vehicle.main_1`, `option.splitscreen_*`) — HMI voice-command ids, **not** data |
| `CSpeechActivationFilter.cpp` | 87 | same family, activation filters |
| `cds/CCarDataProperty.cpp` | 30 | see §4 (the 94-name block) |
| `CHmiGenMain.cpp` | 13 | §3 |
| `rhmi/CRHMIApplication.cpp` | 12 | `rhmi.image`, `rhmi.tts`, `rhmi.popup`, `rhmi.speech.*` — RHMI message/gesture types |
| `CHmiFreeTypeFont2.cpp` | 8 | `japan.dat`, `korea.bp3`, … font files |
| `CRestrictedStream.cpp`, `CA4ADataProxyDispatch.cpp`, `src/Reminder.cpp` | 1–5 | `com.bmw.a4a`, `office.messagescount`, TinyXML/filenames |

`vehicle.main_1..10`, `settings.menu_*`, `basic.main_*`, `services.online_*` are **speech/menu ids**,
not data. `hmi.speedlock` / `hmi.videolock` / `hmi.tts` exist in **both** worlds (CDS ids 87/88/70).

`CicHighEceUsaSecond` (the nav app) contains **zero** `raDataRequestModel` / `modelType` strings —
the model namespace lives only in `HmiMain`.

---

## 7. Decisive question: Kombi and HUD

**Kombi (cluster): partially, and not under a `kombi.*` root.**

- **There is no `kombi.*` dotted literal anywhere** in `HmiMain` or `CicHighEceUsaSecond`
  (`kombi` appears only in C++ class/RTTI names and Kombi-proxy service paths).
- Kombi data *does* reach the namespace in three ways:
  1. **`DateTime`** — `CKombiDateTimeProvider` (`vtable 0x09180140`, `onShowTimeDate`
     `0x0828e4ac`) is one of the 14 `ICarDataProvider`s, holds `m_pPxyKombiInterface`
     (`0x0fb305c`), and BMW's own PIM app requests it (`PIM.xml` id 133, `modelType="DateTime"`).
     **This is the one Kombi-sourced model a plugin can request by name.**
  2. CDS id **48** `sensors.temperatureExterior` has an alternate class
     `CCdsPropertyTempExtKombi` — exterior temperature taken **from the Kombi**.
  3. HMI-internal rich Kombi proxies (`CPxyKombiInterface::CBordcomputerStatus2`, `CRangeTankStatus`,
     `CShowTimeDate`, `CStandardCCMessage`, `CKombiExternalDisplay`, `CStKombiDisplayController`)
     exist but are **not** exposed by name to plugins.
- So: speed, rpm, gear, fuel, range *displayed on the cluster* are **not** reachable via
  `raDataRequestModel`. Only the clock/date is. (`vehicle.speed`, `vehicle.tankrange` exist, but
  they are the vehicle bus providers, not the Kombi feed.)

**HUD: no.**

- No `hud.*` literal exists; the 94-name CDS table has **zero** HUD entries.
- No `ICarDataProvider` for HUD. HUD appears only as a **controllable device**:
  `CPxyHUDInterface` (`CControlHUD`, `CControlHUD2KOMBI`, `CStatusHUD2`, `m_FactoryInstID_CIC`),
  `CPxyHUD_Terminal` (`CAdjustHUD`, `m_FactoryInstID_Kombi`), `CStHUDController`
  (`onAdjustHUD`, `onBtnActionActivationHeadup`, brightness/height gauges), `CStHUDActivationBookmark`.
  These are write/config paths (brightness, height, on/off, content selection), not readable HUD
  state, and none is name-addressable by a plugin.
- Practical consequence: HUD content can be *influenced* (e.g. activation bookmark) but HUD text/
  graphics cannot be *written* or *read* through either name API. Writing to the HUD needs the
  `CPxyHUD*` address path (same class of work as the ~40 `HmiMain` addresses).

---

## 8. Version / build / coding gating

- The 94 names + ids are **compile-time constants** of this `HmiMain` build; they will move if the
  firmware changes. Names are stable strings; ids and class layout are not.
- **Coding gating is explicit and pervasive**: `"enabled & coded - id: %d - class: %s"`
  (`0x1103b14`) and the `TPC<-99, …>` "not coded" instantiations. A name present in the table may
  still be dead on a given car.
- **Market/vehicle-type gating** sits outside the model layer: `HMIVariantServer` (`"Variant Server:
  vehicle type: %d"`, `"vehicle country: %d"` at `0x10f3e14`/`0x10f3eb4`), `checkVehicle: Car is an
  unknown model`, R58/RR2/RR3 hacks, `HmiGen_GenerationRules.xml|.bin` + `CRuleMaster`
  (`"Number of rules found: %d"`). Rules can enable/disable whole remote-app components; a plugin
  whose model is inside a disabled rule simply never receives updates.
- `_L3` vs base class variants mean the *implementation* behind an id differs by vehicle generation;
  the **name does not change**.
- `raDataRequestModel` itself has **no** discovered per-plugin permission gate — the only gate is
  whether `CCarDataServerRegistry` has a provider for that `modelType` in that build.

---

## 9. Exact call shape a plugin uses

### A. Today's proven path (`raDataRequestModel`)

```xml
<!-- AAPlugin.xml -->
<raDataRequestModel id="230" modelType="vehicle.location" />
<raDataRequestModel id="231" modelType="mmi.language" />
```

```c
/* 1. resolve the API off the already-loaded libAppFramework (self = dlopen(0, RTLD_NOW)) */
addDataUpdateHandler = dlsym(self,
  "_ZN3bmw9PluginApp20addDataUpdateHandlerEjRKNS_8DelegateIbRKNS_6ParcelEvvvEE");
activateDataUpdate   = dlsym(self,
  "_ZN3bmw9PluginApp18activateDataUpdateEjb");
readWString = dlsym(self, "_ZNK3bmw6Parcel11readWStringERNS_11BasicStringItEE");
readUInt32  = dlsym(self, "_ZNK3bmw6Parcel10readUInt32ERj");

/* 2. register by the XML id, fake-layout delegate {object, stub(args, P&)} */
Handler h = { app, &onLocation };
addDataUpdateHandler(app, 230, h);

/* 3. activate when the page is visible / connection comes up */
activateDataUpdate(app, 230, true);

/* 4. callback: bmw::Parcel -> provider-specific payload */
static bool onLocation(void* obj, const bmw::Parcel& p) {
    WS ws; ctor(&ws);                       /* bmw::BasicString<unsigned short> */
    const ushort* w = readWString(&p, &ws) ? c_str(&ws) : 0;
    /* "lat,lon", 2^32 == 360 deg, ~1 Hz, dead-reckoning-valid, "0,0" right after CIC start */
    dtor(&ws);
    return true;
}
```

### B. The richer, unproven path (CDS by name)

```c
cdsGetPropertyAsync = dlsym(self,
  "_ZN3bmw9PluginApp19cdsGetPropertyAsyncERNS_11BasicStringIcEERKNS_8DelegateIbRKNS_11BasicStringItEEvvvEE");
cdsAddPropertyChangedEventHandler = dlsym(self,
  "_ZN3bmw9PluginApp33cdsAddPropertyChangedEventHandlerERNS_11BasicStringIcEEjRKNS_8DelegateIbRKNS1_ItEEvvvEE");

bmw::BasicString<char> name("sensors.doors");     /* one of the 94 in §4 */
Delegate<bool(BasicString<ushort> const&)> cb = { app, &onDoors };
cdsGetPropertyAsync(app, name, cb);               /* one-shot */
cdsAddPropertyChangedEventHandler(app, name, mask, cb);   /* subscribe */
/* value arrives as a wide string */
```

Two things to verify on-car before betting the architecture on B: (i) that
`cdsGetPropertyAsync` is present and callable from a *third-party* plugin in this firmware role
(it is exported from `libAppFramework.A.so`, but no shipped plugin calls it), and (ii) the value
encoding of the properties you need — the class is typed but the wire form is a wide string, likely
comma-separated, so it needs the same empirical decoding as `vehicle.location`.

---

## 10. Evidence index

| evidence | location |
|---|---|
| `vaddr = fileoff + 0x8040000` | `HmiMain.elf` `PT_LOAD[0..1]`, `PT_PHDR` |
| `raDataRequestModel` XML tag + attributes | `HmiMain` strings `0x113359`/`0x113740` (`modelType`), `CHmiDescription.cpp` |
| 14 `raDataRequestModel` name literals | `0xfb2b60 … 0xfb2c64` (`vaddr 0x8ff2b60 …`) |
| 14 `ICarDataProvider` classes + `providers/*.cpp` | `0xfb305c … 0xfb3310` |
| `THmiMap<THmiString<char>, ICarDataProvider*>` | vtable `0x09249020`, `CCarDataServerRegistry::m_pInstance` `0x0924900c` |
| `CRemoteAppDataRequestModel::dataChanged` | `0x08f2c1a0` |
| communicator logs `…data update of model %d` | `str_HmiMain` line 71569+ |
| 94 CDS names | `0x1103c44 … 0x11044bc` |
| `TPC<id,Class>` type-name block | `0x11044c0 …` |
| `TPC<…>::getInstance` singletons | `0x092efe04 … 0x092f06dc` |
| `enabled & coded - id: %d - class: %s` | `0x1103b14` |
| `CKombiDateTimeProvider` | vtable `0x09180140`, `onShowTimeDate` `0x0828e4ac` |
| `CCdsPropertyTempExtKombi` (id 48) | dynsym `0902f0454` guard var |
| `CParkingBrakeProvider::onStatusGearBox` | `0x08291888` |
| plugin API exports | `libAppFramework.A.so`: `addDataUpdateHandler` `0xb4cc`, `activateDataUpdate` `0xb04c`, `invokeDataUpdate` `0xb34c`, `invokeCDSUpdate` `0xb8b0` |
| CDS API exports | same `.so`: `cdsGetPropertyAsync` `0xb788`, `cdsAddPropertyChangedEventHandler` `0xb7e0`, `cdsRemovePropertyChangedEventHandler` `0xb83c` |
| ground truth plugin | `Plugins/PIM/PIM.xml` lines 31, 213, 226, 228, 234, 451 |
| BMW's own A4A app is a stub | `Plugins/A4AApp/A4AApp.xml` (14 lines, empty `<models/>`) |

---

## 11. Reading the answer for the project

- **Vehicle data by name: yes, today, 14 models.** Enough for location, speed, mileage, tank range,
  acceleration, VIN, parking brake, units/timezone/language, message counts, TTS state.
- **Richer vehicle data by name: yes, 94 CDS properties** in the same plugin library — driving,
  engine, sensors, climate, navigation, entertainment — **unproven from a third-party plugin on this
  car**.
- **Cluster: one name (`DateTime`); no `kombi.*`.**
- **HUD: nothing readable, nothing writable by name.**
- Therefore a name-based plugin does **not** remove the need to patch fixed `HmiMain` addresses *if*
  the feature needs HUD or cluster content. It **does** remove it for the common
  vehicle-data cases, and it removes the per-firmware address fragility entirely — the 14/94 strings
  are stable across builds where the ~40 hardcoded addresses are not.
