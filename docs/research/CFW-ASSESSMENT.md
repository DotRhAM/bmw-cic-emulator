# CFW (cic-plugin-framework v0.8.6) vs. our verified reverse-engineering

**Scope.** Reconcile the third-party framework at `third_party/cic-plugin-framework/` against our own
evidence (`MODEL-NAMESPACE.md`, `PLUGINAPP-CONNECTOR.md`, `AA-INTEGRATION-BLUEPRINT.md`,
`CIC-VEHICLE-NETWORK-REVIEW.md`, `CIC-DUMP-FORENSIC-REVIEW.md`, `FINDINGS.md`), and derive a staged
first-app plan. Read-only on `private/dumps/`; no certificate/key read; nothing executed on the car.
Host-side tooling was run (see §6/§7). Scratch: `/private/var/folders/…/opencode/cic3/`.

**Bottom line up front.**

| Question | Answer |
|---|---|
| Does CFW wrap vehicle data? | **Partially.** It declares the *exact* 14 `raDataRequestModel` names we independently recovered and routes their `Parcel`s to a module — but it **never calls `activateDataUpdate`** and exposes **no `Parcel` decoder**, so no data can actually reach an app as shipped. |
| Kombi? | **No.** Zero `kombi.*` names, no `<services>`, no `KombiInterface` request. |
| HUD? | **No.** Zero `hud`/`hud.*` literals in code or XML. |
| Flash footprint | **11 718 B** (3 files) in `/mnt/EFS_RO/Hmi/data/ro/Plugins/CFW/`, plus optional **~12 KiB × up to 4** app entry dirs `R00..R03`. All writes need an `rw` remount of **fs0p3**. |
| Recovery | USB-side `CFWBACKUP/<n>/` before the change + `CFW/uninstall` marker restores the previous flash. **No joint automatic flash+HDD rollback**; the rollback gate is self-declared *"not started"*. |
| Safest first execution | **Zero-flash**: our `.so` on HDD, manifest in the alternate-HmiMain `-ro` tree, `autoStart=false`, so nothing runs at boot. |
| Decompilation still needed | **None** for the 14-name vehicle-data path (CFW + our exports close it). Still needed for **Kombi/HUD only**. |

---

## 1. What CFW actually provides

### 1.1 The public surface is four headers (2 855 lines of docs, 324 lines of API)

| Header | Contract | Who uses it |
|---|---|---|
| `include/cicfw/module.h:139-147` | `CicFwModuleV1 {abi_major, struct_size, init, shutdown, rows, select, event}` + entry symbol `cicfw_module_query` (`:27`) | The **app**. Type `native` only. |
| `include/cicfw/module.h:92-123` | `CicFwHostV1` services: `refresh`, `enter_fullscreen`, `leave_fullscreen`, `set_message`, `log`, `parcel_bytes`, `dir`, `native_app`, `capabilities`, `gfx_library`, `request_leave_fullscreen`, `data_dir`, `spawn_logged`, `hmi_page` | Runtime → app |
| `include/cicfw/module.h:81-90` | `CicFwHmiPageV1` — a **fixed** BMW page: `title,label,button,radio,tooltip[3],checked` | Runtime → app |
| `include/cicfw/runtime.h:50-58` | `CicFwRuntimeV1 {attach, open, shutdown, dispatch}` | **Internal** bootstrap↔runtime; apps never see this |
| `include/cicfw/gfx.h:14-31` | `CicFwGfxV1 {open, present, close, restore, present_rect}` — BGRA8888 frames into an exclusive overlay | Renderer **process** only (`gfx.h:2,13`) |
| `include/cicfw/ui.h:21-42` | `cicfw_ui_*`: screen/content, menu, tabs, card, gauge, confirm, key | Renderer only; needs LVGL |
| `include/cicfw/lvgl.h:12-15` | contract string + `/mnt/hbdebug/cicfw/libcicfw-lvgl8.so.1` | Renderer only |

### 1.2 What it abstracts away

- **Layermanager / GF / VFB**: `gfx.h` + `src/gfx/lmgr.c`, `pixels.c`, `qnx_backend.c`; overlay
  ownership with a receipt and dead-PID recovery (`gfx.h:17-24`, `src/gfx/sdk.c:80`).
- **Input normalization**: key codes `CICFW_KEY_*` (`module.h:47-54`), `CicFwKeyEventV1`
  (`module.h:55-60`), extracted from the private `Map`/`Variant` ABI (`src/bootstrap/input_map.c`,
  `src/bootstrap/bootstrap.cpp:159-196`).
- **The whole XML/HMI plumbing**: `CFW.xml` (`packaging/flash/CFW.xml`) reserves states 10/20/30,
  actions 101/110-117, models 102/103/150-160, events 23/24/32, and 14 data models; the bootstrap
  registers **all** handlers in the factory (`bootstrap.cpp:203-227`), so "the runtime never calls
  `addHandler`" (`README.md:164`).
- **Plugin catalog / install / update / uninstall**: `plugin.ini` schema (`docs/plugins.md:22-35`),
  `apps/<id>/<version>/active`, `pkg.sh`, `pkg.lock`, `pkg.status` (`docs/deployment.md:108-124`).
- **Logging** (`/mnt/hbdebug/cicfw/logs/<id>/plugin.log`, `host->log` + `spawn_logged`) and **child
  capture**.
- **A prebuilt LVGL 8.3.11** so apps compile only against the header (`README.md:181-188`).

### 1.3 What the app must still do itself

1. **Live inside HmiMain** (`type=native`) or ship an `exec` process — there is no third option
   (`docs/plugins.md:55-66`). A `native` module is never unloaded (`module.h` doc, `docs/plugins.md:81-83`).
2. **Decode the `Parcel` itself.** The only data accessor is `parcel_bytes(ctx, parcel, buf, cap)`
   (`module.h:73-75,101`), implemented as `Parcel::size()` + `Parcel::operator[]` byte copies
   (`src/runtime/cic_hmi.c:231-239`). There is **no** `readWString`/`readUInt32` anywhere in CFW.
3. **Own its concurrency discipline**: all callbacks on the HMI thread, never concurrent
   (`module.h:126-128`), blocking work off-thread (`docs/plugins.md:76-79`).
4. **Build the SH4 ELF** with the QNX 6.3 toolchain and keep BMW symbols resolved by `dlsym` at run
   time (§5).
5. **Draw**: either the fixed 7-text page, the reserved `terminalUI 20` full screen, or a renderer
   process with its own LVGL (`docs/hmi-native.md:9-14`). There is **no** general widget API inside
   HmiMain — `docs/plugins.md:206-210` states no public control constructor was found.

---

## 2. Does it wrap vehicle data / Kombi / HUD? — **the decisive question**

### 2.1 What CFW declares: our exact 14 names

`packaging/flash/CFW.xml:21-34` declares fourteen `raDataRequestModel`s:

```
230 vehicle.location    234 vehicle.acceleration  238 mmi.language   242 office.messagescount
231 vehicle.speed       235 vehicle.mileage_in_km  239 mmi.units      243 office.tts
232 vehicle.parkingbrake 236 vehicle.tankrange     240 mmi.timezone
233 vehicle.speedlock    237 vehicle.vin           241 DateTime
```

Cross-reference: `MODEL-NAMESPACE.md:134-149` independently recovered **the same 14 names, 1:1**
(`vehicle.`×8, `mmi.`×3, `office.`×2, bare `DateTime`). The id assignment differs (CFW uses a
contiguous 230-243 block, BMW's own PIM uses 21/109/133/137/247/428) — which is fine and expected:
`MODEL-NAMESPACE.md:62-64` established that **the id is plugin-local and the `modelType` string is the
only portable key**. `src/bootstrap/reserved.h:29-46` documents the table, and `tools/build.py:92-94`
*enforces* XML↔header agreement, so the declaration cannot silently drift.

So: **CFW uses `raDataRequestModel` by name, not CDS, not hardcoded addresses.** No CDS string
(`cdsGetPropertyAsync`, `sensors.*`, `driving.*`) appears anywhere in CFW.

### 2.2 What it actually wires — and where it stops

`src/bootstrap/bootstrap.cpp:198-227`:

```cpp
/* addDataUpdateHandler no existe en todos los perfiles: opcional vía dlsym. */
static const char kAddDataUpdate[] =
  "_ZN3bmw9PluginApp20addDataUpdateHandlerEjRKNS_8DelegateIbRKNS_6ParcelEvvvEE";
...
for (i = 0; i < CF_DATA_COUNT; ++i) { ... add(app, CF_DATA_FIRST + i, h); }
```

Every update then becomes `CICFW_EV_DATA_UPDATE` (`runtime.h:33`, `module.h:40`) and is handed to the
module as an **opaque** pointer plus `parcel_bytes`. Three concrete gaps against our verified chain:

| Step in `MODEL-NAMESPACE.md:66-84` | CFW | Consequence |
|---|---|---|
| (1) `addDataUpdateHandler(id, delegate)` @ `0xb4cc` | ✅ done, `bootstrap.cpp:225`; symlink-verified at `0xb4cc` in `libAppFramework.A.so` | ok |
| (2) **`activateDataUpdate(id, true)`** @ `0xb04c` | ❌ **absent — zero occurrences in `src/`, `include/`, `examples/`, `sdk/`** | **No provider is ever activated → `dataChanged` never fires → no data.** |
| (3) `HmiMain` resolves name → `CCarDataProvider` | ✅ (XML is correct) | ok |
| (4) `invokeDataUpdate` → handler | ✅ (trampoline exists) | unreachable without (2) |
| (5) decode with `Parcel::readWString/readUInt32/...` | ❌ not exposed; raw bytes only | app must decode provider-specific payloads blind |

The framework's own docs concede the semantic: **`docs/hmi-native.md:16` — "The presence of reserved
data models does not prove that the car delivers data."** And `README.md:51` marks the trampolines
`"compiles; no car test"`, `docs/validation.md:25` marks data updates `"sensors and car pending"`.

This is not a subtle bug: it is the difference between "declared" and "flowing". Our own AA evidence
shows the AA plugin calls `activate` **on Connect only** (`AA-INTEGRATION-BLUEPRINT.md:832`,
`MODEL-NAMESPACE.md:70`). CFW has the handler-registration half and is missing the activation half.

### 2.3 Kombi and HUD

- **No `kombi`/`Kombi` token** in `include/`, `src/` or `packaging/`. No `kombi.*` modelType.
- **No `hud` token.** No HUD model, no HUD write.
- **No `<services>` section.** `packaging/flash/CFW.manifest:8-13` has only
  `<pluginAppConnector><type>MOST</type><id>0</id>`. Per `PLUGINAPP-CONNECTOR.md:277-298`, the
  *supported* cluster/HUD route is precisely `<services><service><name>KombiInterface</name>…`,
  which the loader vocabulary knows (`PLUGINAPP-CONNECTOR.md:144`, `"KombiInterface OK"`) and which
  puts a `CPxyKombiInterface*`/`CPxyHUD_Terminal*` in the `dependencies` Bundle. CFW neither requests
  it nor mentions it — `docs/abi/hmi-plugin-resources.md:43-52` discusses the connector id but never
  the services path.

**Verdict: vehicle data = partial (declared, not activated, not decoded). Kombi = no. HUD = no.**
This matches our `MODEL-NAMESPACE.md:342-373` verdict exactly; CFW adds nothing for Kombi/HUD and
removes nothing from the decompilation requirement there.

### 2.4 Therefore: how much does CFW close?

It closes the **XML/model-name** half of the data path for free (a correct, verified 14-model
description with a trampoline per id) and it is **build-enforced** consistent. It does not close the
activation or the decode. Both of those are already solved on our side with **exported symbols we
have address-verified** (§7.3) — so this costs 2-3 `dlsym`s, **not** decompilation.

---

## 3. Deployment reality — flash vs. HDD, every write, and recovery

### 3.1 The split

**Flash (`/mnt/EFS_RO` = `/dev/fs0p3`, `FINDINGS.md:78`; 32 MB F3S):**

| Path | Files | Size |
|---|---|---|
| `/mnt/EFS_RO/Hmi/data/ro/Plugins/CFW/` | `CFW.so`, `CFW.xml`, `CFW.manifest` | **11 718 B** total, 0.8.6 (`docs/deployment.md:26-29`); 0.8.5 receipt **11 796 / 16 384 B**, margin 4 588 (`docs/hmi-validation.md:37-44`) |
| `/mnt/EFS_RO/Hmi/data/ro/Plugins/R00..R03/` | `Rnn.so`, `Rnn.xml`, `Rnn.manifest` per app entry | **≈12 KiB each, max 4** → up to ~48 KiB (`docs/deployment.md:31-34`, `docs/plugins.md:167`) |
| `/mnt/hbuser/*/ro/Plugins/CFW/` (alt HmiMain tree, if it exists) | `.xml`, `.manifest` | small (`docs/deployment.md:74-76`) |

**HDD (`/mnt/hbdebug` = writable, `FINDINGS.md:104,111`; never flashed):**

```
/mnt/hbdebug/cicfw/  runtime.so  libcicfw-gfx.so  libcicfw-lvgl8.so.1  libcicfw-ui.so.1
                     LVGL-LICENCE.txt  pkg.sh  routes.ini  pkg.status  pkg.lock  autostart.fail
                     apps/<id>/active   apps/<id>/<version>/plugin.ini + .so
                     data/<id>/   logs/framework.log   logs/<id>/plugin.log
```
(`docs/deployment.md:108-124`.) Everything the app *is* (module `.so`, its `plugin.ini`, its data,
its logs) lives on the HDD; **flash holds only the bootstrap + the description XML**.

### 3.2 Every flash write, in order (`packaging/installer/copie_scr.plain.sh`)

1. `df -k "$EFS"` space pre-check — **≥64 KiB free**, else `EFS_FULL` (`:140`, `docs/deployment.md:75-76`).
2. **Backup before any change**: copy the current `CFW.*` from flash to `CFWBACKUP/<n>/` on the USB and
   `verify` each file; reuse an identical existing backup instead of duplicating (`:151-169`,
   `docs/deployment.md:76-77`). `BACKUP_FAILED_NO_CHANGE` aborts with **zero** writes (`:181, :247`).
3. `mount -uw /mnt/EFS_RO || mount -u -w /dev/fs0p3 /mnt/EFS_RO` — else `REMOUNT_RW_FAIL_NO_CHANGE`,
   exit 85 (`:134`).
4. Write `CFW.so`, `CFW.xml`, `CFW.manifest` as `.new` → verify → `mv -f` → re-verify; any failure
   → `PLUGIN_WRITE_FAILED (ver CFWBACKUP)` exit 86 (`:247-264`).
5. Write/update up to 4 `Plugins/R00..R03` (`SLOT`, `SLOT_LIMIT`, `EFS_FULL_NO_SLOTS`) (`:275-323`).
6. **Remove stale slot dirs**: `rm -f "$PLUG/*" && rmdir` → `SLOT_REMOVED` (`:187-190`).
7. `flush; mount -ur /mnt/EFS_RO || mount -u -r /dev/fs0p3 /mnt/EFS_RO; flush` (`:135`) — also on
   every failure path; the installer "refuses to leave the flash rw" (`AA-INTEGRATION-BLUEPRINT.md:792-793`).
8. Reboot **only if something changed** (`INSTALLED_REBOOTING` vs `UP_TO_DATE_NO_REBOOT`,
   `docs/hmi-validation.md:50-51`).

Same partition and same remount idiom as the AA installer (`AA-INTEGRATION-BLUEPRINT.md:781-793`), so
the privilege model is already proven on this unit — the *content* differs, not the mechanism.

### 3.3 Recovery and rollback — quoted

> "With `PLUGIN_WRITE_FAILED` check the three files as a set. To return to a known version use its
> verified complete package and keep the applications and their data. **There is no joint automatic
> rollback of flash and HDD.**" — `docs/hmi-validation.md:86-88`

> "To remove CFW, the marker `CFW/uninstall` requests a copy of the previous flash and removal of the
> flash (`CFW` and the `R00`..`R03` entries), the alternate copies, the runtime and `routes.ini`. By
> default it keeps apps, data and logs. **Also adding `CFW/uninstall_apps` deletes the whole directory
> `/mnt/hbdebug/cicfw/`** … The flash copy does not recover them." — `docs/deployment.md:90-95`

> "If an update fails, keep the report and the flash copy. Verify HDD, flash and alternate copy
> separately. The installer may have updated the **HDD before the flash failure**." —
> `docs/deployment.md:133-136`

And the framework's own gate table:

> `Rollback | activate previous version and restart without changing flash | durability under power
> loss | **not started**` — `docs/validation.md:24`

So the recovery story is: **USB-side verified backup of the 3 flash files, reversible by re-flashing
that backup or by `CFW/uninstall`.** It is *not* automatic, it does **not** cover the HDD runtime, and
it can be defeated by pulling the key mid-write. The residual risk is entirely on fs0p3.

### 3.4 Space reality check (the one number CFW cannot give us)

`docs/validation.md:39-42` cites a historical capture: EFS_RO `total 65024, used 63973, free 1050`
KiB → **≈99% full, ~1 MB free**, i.e. 64× the 16 KiB budget but only ~85× the 11.7 KiB install. CFW
flags this honestly ("It is historical evidence, not current free capacity"). **We must measure
`df -k /mnt/EFS_RO` ourselves before writing** — a near-full F3S is exactly where a partial write
corrupts a file.

---

## 4. Load mechanism — agreement and divergences

| Element | Ours (`AA-INTEGRATION-BLUEPRINT.md`) | CFW | Match |
|---|---|---|---|
| Discovery | `/Plugins/*` glob, `ManagedPluginApp` wildcards, `%s/%s.so`, `.manifest` (`:70-76,112-114`) | `Plugins/CFW`, `Plugins/R00..R03` (`docs/deployment.md:26-34`) | ✅ |
| Manifest shape | `<plugin><name><type>App</type><file><config><autoStart><dependencies><parameters><DescFile>` (`:43-60`) | byte-for-byte the same shape (`packaging/flash/CFW.manifest:1-18`) | ✅ |
| `<file>` | stock uses `{staticLibrary}`/`{pluginDir}`; **AA hardcodes an absolute path** (`:70-80`) | hardcodes `/usr/Hmi/data/ro/Plugins/CFW/CFW.so` | ✅ same as AAP |
| `<DescFile>` | read at HmiMain start; must be in flash (`:88-90`, `docs/abi/cic-sh4.md:65-66`) | flash-resident generic XML, deliberately (`README.md:161-163`) | ✅ |
| Exported ABI | 20-byte `CicPluginAppInfo {opaque[3]; create@12; destroy@16}` (`:122-136`) | identical struct + **compile-time asserts** `sizeof==20`, `create@+12`, `destroy@+16` (`src/cic/cic_plugin_abi.h:49-59`, `bootstrap.cpp:276-278`); `build.py`/`check_elf.py` re-verify the relocations | ✅ |
| `bmw::Delegate` | `{object, stub}`, 8 bytes, `stub(obj, parcel)` (`:219-242`) | `cic_plugin_abi.h:24-29`, assert `sizeof==8` (`:58`) | ✅ |
| `autoStart` | stock `true`; create runs each boot; defer risky work out of `create` (`:81-84`) | **`<autoStart>true</autoStart>`** (`CFW.manifest:7`) and it registers everything in the factory | ✅ mechanism / ⚠ risk (see below) |
| Teardown | native deleting destructor via `vtable[1]` (`:160-162`) | `bootstrap.cpp:266-274` — same, `vt[1](app)` | ✅ |
| Data models | `<raDataRequestModel id modelType>` (`MODEL-NAMESPACE.md:53-64`) | same tag, same 14 names (`CFW.xml:21-34`) | ✅ |

**Divergences to log as risks:**

1. **`<pluginAppConnector><type>MOST</type><id>0</id>`.** `PLUGINAPP-CONNECTOR.md:165-177` says
   stock plugins use `5`/`124`/`140` and that `id` is a `RemoteApplication` **InstID**, with `0` being
   the unassigned instance. CFW's own reading (`docs/abi/hmi-plugin-resources.md:43-52`) is that `0`
   "requests automatic local assignment" by `CSpecialAppsHelper`, and that "MOST in the manifest does
   not identify a remote transport on this path". Both readings agree on the important part (**there is
   no `CMOSTPluginAppConnector`; the connector is not a bus pipe**). The disagreement is only about
   whether `0` is safe. Empirical tiebreak: **our car runs AAP with `MOST id 0` and it loads**
   (`AA-INTEGRATION-BLUEPRINT.md:86-87`). → **low risk, no action.**
2. **Absolute `<file>` path.** Because the path is absolute into flash, the alternate HmiMain
   (`-ro=/mnt/hbuser/…`) still pulls the `.so` **from flash** (`AA-INTEGRATION-BLUEPRINT.md:180-183`).
   For CFW this is intended. **For our first app this is the one thing we should deliberately change**
   (§8) — a HDD-absolute `<file>` is what makes a zero-flash test possible.
3. **`autoStart=true` on a 3-file flash plugin.** Correct per the loader, but it means the bootstrap
   runs on *every* boot with no recovery path other than a USB install. Our first app must use
   `autoStart=false`.
4. **No `<services>`.** Confirms CFW cannot see Kombi/HUD; also means we should not copy its manifest
   verbatim if we ever do (§9).

---

## 5. Toolchain expectations

- **Required:** QNX 6.3 SH4 `ntosh-gcc/g++/as/ld/strip` **3.3.5**, with `QNX_HOST`/`QNX_TARGET`
  (`tools/build.py:47-57`). Hard-coded extras: `$QNX_TARGET/shle/lib/libc.so.2` and
  `$QNX_HOST/usr/lib/gcc-lib/sh-unknown-nto-qnx6.3.0/3.3.5/pic/libgcc.a` (`:55-56`). Flags
  `-m4 -ml -fPIC -Os -fno-exceptions -fno-rtti -fcheck-new`, link `ntosh-ld -EL -shared -z defs`
  (`:43-44,80-81`; matches `docs/abi/cic-sh4.md:74-89`). Windows/Cygwin defaults with a fork-retry
  loop (`:60-67`) — harmless with env vars, but **never exercised on macOS**.
- **Ships:** sources, headers, XML, scripts, tests. **No prebuilt ELF, no SDK zip, no BMW headers, no
  stub objects** — `out/` was empty in the checkout until my host run created `out/host/`.
- **Does not need our extracted `lib/`**: it *generates* link stubs from a symbol list
  (`build.py:20-33,70-76`) and refuses to package them (`README.md:132-133`). This is actually a
  strength: we only need the **names**, which is exactly what `MODEL-NAMESPACE.md` and
  `PLUGINAPP-CONNECTOR.md` give us.
- **Blocker for us:** there is **no `ntosh-*` toolchain on this machine**
  (`find / -maxdepth 4 -name 'ntosh-gcc*'` → empty; `env | grep -i qnx` → empty).
  `third_party/openqnx` is an **openQNX source kit requiring Momentics 6.4**, not a SH4 cross-compiler
  (`third_party/openqnx/README:1-20`). Therefore **`python tools/build.py` cannot run here** and every SH4
  artifact (CFW.so, our module, the labs) is currently unbuildable.

**Consequence for the plan:** the plan's gate is *"obtain a QNX 6.3.2 SH4 3.3.5 SDK"*, or substitute a
prebuilt-ELF route (someone else's build) — which I would not accept for a first car write.

`tools/check_elf.py` is pure Python and needs **no** toolchain (`check_elf.py:1-3`), so ELF structure,
`pluginAppInfo` relocations, dependency allow-list and the 16 384 B flash budget
(`check_elf.py:8`) can all be verified QNX-free.

---

## 6. Host / IDEmu testing — what can be proven before the car

### 6.1 What I actually ran (`python3 tools/run_host_tests.py`, then per-suite)

| Suite | Cold result here |
|---|---|
| `test_loader`, `test_routes` (`-DCF_ROUTES`), `test_plugins`, `test_modules`, `test_input`, `test_requests`, `test_input_map` | **PASS** (compiled with host clang, C89 `-pedantic -Werror`) |
| `test_gfx_sdk`, `test_gfx_pixels`, `test_gfx_lmgr`, `test_gfx_qnx`, `test_ui*`, `test_input_map`, `test_agent_sdk*` | **need the pre-build steps** (`build_ui.py --host`, `build_lvgl.py --host`, `export_sdk.py`); they fail today on missing `out/sdk/lib/linux/libcicfw-{ui,lvgl8}.so.1` |
| `test_sdk_docs` | FAIL `"Build/export the complete SDK first"` (`tests/host/test_sdk_docs.py:12`) — build-order, not a defect |
| `test_installer.py`, `test_gfx_tools.py`, `test_gfx_launcher.py`, `test_hmi_lab.py`, `test_lvgl_sdk.py`, `test_agent_sdk*` (python) | PASS / skipped-as-designed |

So **7 of 11 C suites pass on a clean host**; the rest are gated on the UI/LVGL/SDK pre-builds, which
themselves need only host gcc. That is a genuinely usable host regression net.

### 6.2 What the host actually validates

- The **loader state machine** (`EMPTY/REJECTED/ATTACHED/SHUTDOWN`, retry, no `dlclose`) —
  `tests/host/test_loader.c`, `docs/sdk/contracts.md:40-50`.
- **Catalog/`plugin.ini`** parsing, installed/USB scanning, menu rows, routes and the `Rnn=<id>`
  mapping — `test_routes.c`, `test_plugins.c`; `log`/`pkg.status`.
- **Module lifecycle** against a *simulated* host: `init/rows/select/event`, capability negotiation,
  `hmi_page` publication, keys/visibility, back-navigation — `test_modules.c` +`examples/native-demo`.
  (This is the most valuable one for us: it is a testable mock of `CicFwHostV1`.)
- Key mapping and the leave queue (`test_input.c`, `test_input_map.c`, `test_requests.c`).
- The **installer script** against fake paths/mount/`df`/splash (`test_installer.py`,
  `docs/validation.md:23`).

### 6.3 What it cannot validate

- **Any real `dlsym` onto the BMW classes** — the host stubs resolve to nothing; the BMW adapter is
  not emulated (`tests/host`, `docs/history.md:48-53`).
- **The HmiMain XML parser / `CHmiDescription`** — "The XML can pass the build and fail when
  integrated in the car" (`docs/hmi-validation.md:15`).
- **Focus/key order, terminalUI return, visual result** — `docs/hmi-native.md:22-25`,
  `docs/validation.md:21-22`.
- **Real HDD mount and fs0p3 rw remount** — `docs/history.md:48`, `docs/validation.md:23`.
- **IDEmu itself is not in the repo.** `docs/hmi-lab.md:1-24` describes the *author's* guest
  (`userfiles/Hmi/data/ro/Plugins/`, `rootfs/…`), and `tools/build_hmi_lab.py`,
  `build_routes_lab.py`, `build_player_lab.py` import `Tool` from `build.py` → they **need the QNX
  toolchain** as well. We have no IDEmu. **The emulator stage is therefore unavailable to us unless we
  source both the toolchain and the author's emulator image.**

---

## 7. Evidence quality — strict triage

### 7.1 Backed by artifacts in the repo (verifiable here)

| Claim | Artifact |
|---|---|
| 20-byte `pluginAppInfo`, `create@+12`, `destroy@+16`, no `.ctors`, only libc + BMW libs, flash ≤16 384 B | `src/cic/cic_plugin_abi.h:49-59`; `tools/check_elf.py:8,20-40`; enforced by `tools/build.py:343-346` (and `README.md:128-133` lists exactly these failure conditions) |
| XML ↔ `reserved.h` cannot drift | `tools/build.py:92-94` |
| SH4/ELF32/LE/ET_DYN checks | `check_elf.py` (pure Python — runs without the toolchain) |
| Host behaviour (loader, catalog, modules, keys, installer) | `tests/host/`, 7 suites passing cold here |
| Flash **mechanism** (remount idiom, backup-then-write, ro-on-failure) | `packaging/installer/copie_scr.plain.sh:134-135,151-169,247-264`; corroborated independently by `AA-INTEGRATION-BLUEPRINT.md:781-793` |
| **The ABI address claims** | ✅ **I re-verified them against our own `dynsym` dump.** CFW cites `PluginApp::addHandler(unsigned,unsigned)` @ `0xb568`, `updateModel(DataTableBase)` @ `0xae92`, `post(Runnable,unsigned)` @ `0xb0fc`, `Bundle::operator[]` @ `0x10070`, `Variant::as<IPluginAppConnector*>` @ `0xc654` (`docs/abi/cic-sh4.md:107,124`; `docs/abi/hmi-plugin-resources.md:22-25`). All present at **exactly** those offsets in `libAppFramework.A.so` / `libCoreFramework.A.so` — and they match `PLUGINAPP-CONNECTOR.md:56-57` independently. `addDataUpdateHandler` @ `0xb4cc` and `activateDataUpdate` @ `0xb04c` likewise. **CFW's ABI layer is accurate for this firmware.** |

### 7.2 Self-marked untested ("pending", "not yet tested", "IDEmu")

| Claim | CFW's own words |
|---|---|
| Anything in the car | `README.md:61` "Car test **pending**"; `README.md:64` "still pending a vehicle test" |
| Data trampolines 230-243 | `README.md:51` "compiles; no car test"; `docs/validation.md:25` "sensors and car pending" |
| That data actually arrives | `docs/hmi-native.md:16` "does not prove that the car delivers data" |
| `R00..R03` normal-package entries | `README.md:27,43` "Not yet tested in IDEmu or the car"; `docs/validation.md:90` "does not prove the creation of new BMW entries on the fly" |
| Idle/HDD-absent path | `docs/validation.md:17` "car pending"; `docs/deployment.md:43-48` "does not validate an HDD or its persistence" |
| Graphics/overlay | `README.md:56,59` "car pending"/"emulator/car pending" |
| Splash | `docs/deployment.md:102-104` "Tested only on host" |
| Autostart `post` | `docs/plugins.md:107-108` "Pending emulator/car" |
| **Rollback** | `docs/validation.md:24` "**not started**" |
| Coding gate (`REMOTE_HMI`) | `docs/deployment.md:18-22` "does not demonstrate valid writing, signing, persistence or recovery of coding in a car" |

### 7.3 Unverifiable from here

- **Every SH4 artifact**: no toolchain ⇒ no reproduction of the 7 984 B `CFW.so`, the receipts, or the
  `ELF`-level guarantees. The receipts (`docs/hmi-validation.md:37-44`) are *claims* to us.
- **Every IDEmu result**: no emulator. Includes the two-instance coexistence
  (`docs/hmi-lab.md:5`), the single-`attach`/repeated-`open` (`docs/deployment.md:43-45`), and the
  "SH4 binary executed" demo (`docs/validation.md:89`).
- **`CSpecialAppsHelper` disassembly** used for the connector-id argument
  (`docs/abi/hmi-plugin-resources.md:45-52`) — cites files that are *outside* the repo
  ("`local_plugin_execution_vs_most.disasm.txt`, `PLUGIN_SYSTEM_RECONSTRUCTION.md`"). We cannot
  audit it; we can only note it agrees with our own conclusion that the connector is not a bus path.
- Historical free-space number (1 050 KiB) — dated 2026-11-03, explicitly not current.

**Net assessment:** the framework is unusually honest — the ABI/loader/XML layer is solid and
address-accurate; the *vehicle* layer is documented-but-never-executed. Treat CFW as a **loading and
UI framework with a correctly-shaped, untested vehicle-data pipe**, not as a vehicle-data product.

---

## 8. First-app plan — minimal smoke test

### 8.1 The assertion to prove, and the smallest artifact that proves it

> *"HmiMain's `ManagedPluginApp` accepts our SH4 ELF, our `.manifest` and our `.xml`, calls
> `pluginAppInfo.create`, and paints our one label."*

That assertion needs exactly **one plugin, three files, one state, one label, one action** — and
**nothing** from CFW. Building it CFW-first would conflate three unknowns (our ELF ⟂ CFW bootstrap ⟂
CFW runtime) into one flash write. So the first app is a **standalone 3-file plugin**, AA-shaped
(`AA-INTEGRATION-BLUEPRINT.md:43-60`), and CFW is deferred to app #2.

```
SMK.so         SH4 LE ET_DYN, exports pluginAppInfo{ {0,0,0}, &create, &destroy }
               create: new PluginApp(...); addHandler(101,&onOpen); return app;
               onOpen: updateModel(102, "CFW-SMOKE OK");   // only after focus/action, never in create
SMK.xml        hmiState 10 { label 12 model 102 }; raDataModel 102; raAction 101
SMK.manifest   <name>SMK</name><type>App</type>
               <file>/mnt/hbdebug/smk/SMK.so</file>     <-- HDD path, the deliberate divergence
               <autoStart>false</autoStart>             <-- nothing executes at boot
               <DescFile>/mnt/hbuser/f30/ro/Plugins/SMK/SMK.xml</DescFile>
```

Design rules, each traceable to evidence: no static constructors (`docs/abi/cic-sh4.md:68-69`,
rejected by `check_elf`), no `updateModel` inside `create` (`:47`; `AA-INTEGRATION-BLUEPRINT.md:171-173`),
no `dlclose`, no STL/exceptions at the boundary (`README.md:176-177`), and every BMW symbol resolved by
`dlsym` so a missing export degrades instead of failing to load.

### 8.2 Staged gates

| Stage | Where | What is proven | Gate to pass |
|---|---|---|---|
| **0. Static (now)** | this Mac, no toolchain | ELF shape, `pluginAppInfo` relocation, dependency allow-list, flash budget | `python tools/check_elf.py out/SMK.so` + `tools/build.py` XML/`reserved.h` check; `df -k /mnt/EFS_RO` > 64 KiB measured read-only over telnet |
| **1. Host** | this Mac, gcc | loader accepts our descriptor; state machine; rows/select/event logic | build SMK's logic into a `test_modules.c`-style harness (`tests/host/`) — reuse `CicFwHostV1` mock |
| **2. IDEmu** | **author's emulator only** | HmiMain parses our XML, create runs, label paints | **BLOCKED**: no emulator and no QNX toolchain here (§5, §6.3). Do not pretend this gate passed. |
| **3. Car, HDD-only (zero flash)** | car | loader accepts our plugin from a *real* HmiMain, no flash write | insert no USB; `ls /mnt/hbuser`; place `SMK.so` in `/mnt/hbdebug/smk/`, `.xml`+`.manifest` in `/mnt/hbuser/<variant>/ro/Plugins/SMK/`; start that HmiMain with `-ro=/mnt/hbuser/<variant>/ro` (`AA-INTEGRATION-BLUEPRINT.md:180-183`); read `pidin` + the label |
| **4. Car, CFW on HDD only** | car | CFW runtime loads our module and its menu works | requires CFW **in flash** first (§8.3) — so this stage *is* a flash write; only after stage 3 |
| **5. Car, flash** | car | the real deployment shape | **only if 3 and 4 are insufficient** |

### 8.3 The safest first execution step — stated plainly

> **Stage 3.** Put the `.so` on the **HDD** and the `.xml`/`.manifest` in the **alternate-HmiMain
> `-ro` tree**, with `<file>` pointing at the HDD and `<autoStart>false</autoStart>`, and let that
> instance parse them. **Flash is neither read-modified nor written; `fs0p3` is never remounted; and
> because `autoStart=false`, a broken plugin cannot enter the boot path at all** — the worst case is a
> process that fails to start and an ordinary reboot.

Fallback if `/mnt/hbuser` has no second HmiMain tree: **Stage 5 with a single 3-file plugin and
`autoStart=false`** — 12 KiB into a 32 MB partition, preceded by a byte-verified `SMKBACKUP/` copy and
followed by `cfwtool verify` read-back and an `ro` remount, with the USB stick retained and the
rollback recipe (re-copy the verified backup) written down before insertion.

### 8.4 What must NOT be done

1. **No flash write for iteration.** Never `mount -uw /mnt/EFS_RO` "just to look"; no `dd`, no
   partition image writes, no `fs0p3`-level tooling. Flash is for the *final* artifact only.
2. **Never `autoStart=true` on the first install.** A plugin that throws in `create` on every boot is a
   boot loop with no shell-free recovery (`docs/plugins.md:99-108` lists the only counter-measures, and
   they are CFW-specific and themselves untested on car).
3. **Don't touch other partitions or other plugins**: `/mnt/equalizing` (fs0p1, the coding/EEPROM
   mirror), `/mnt/logistics` (fs0p6), the BIOSCTRL block (fs0p7) (`FINDINGS.md:75-82`), and never write
   into `Plugins/PIM`, `A4AApp`, `TerminalUIApp` or `AAP`.
4. **Don't install CFW's `R00..R03` slots** on the first attempt — that multiplies the flash write by
   up to 4× for zero additional proof (`docs/plugins.md:167`).
5. **Don't reboot programmatically** (`cfwtool sysreboot` / `sysmgr_reboot`) unless a *complete,
   verified* install needs it; a reboot with the flash `rw` is the worst state
   (`AA-INTEGRATION-BLUEPRINT.md:792-793`).
6. **Don't ship link stubs or a `{staticLibrary}` manifest** (`README.md:132-133`).
7. **Don't `dlclose`, don't unload, don't keep a borrowed `Parcel`** past the callback
   (`docs/sdk/contracts.md:50,107,120-122`).
8. **Don't mix versions** — one XML with another build's bootstrap is explicitly called out
   (`docs/deployment.md:137`).
9. **Don't paste CFW's `CFW.xml` IDs into our own XML**: id `102`/`103`/`110-117`/`150-160`/`230-243`
   are *its* reservations in *its* flash XML. Two plugins claiming the same `raAction`/model ids in
   different XMLs is fine (ids are per-plugin per `MODEL-NAMESPACE.md:62-64`), but reusing them
   *within one XML* is what the build check catches — keep SMK's XML self-consistent and minimal.

---

## 9. Remaining reverse-engineering — the shortest list

**For the 14-name vehicle path: none.** CFW's XML is correct and build-enforced; our own work already
names the two missing calls and I re-verified both exports in `dynsym`:
`activateDataUpdate` @ `0xb04c` (needed; CFW omits it) and `Parcel::readWString` / `readUInt32` /
`readUInt16` (exported from `libAppFramework.A.so` **and** `libCoreFramework.A.so`). Implementation
cost = 3 `dlsym`s + a per-provider payload decoder, whose encodings `MODEL-NAMESPACE.md:302-308`
already documents (`vehicle.location` `"lat,lon"`, 2³²=360°).

Still genuinely open, in priority order:

1. **Kombi.** The `<services><name>KombiInterface</name><id>N</id></services>` Bundle path
   (`PLUGINAPP-CONNECTOR.md:277-298`). Needs (a) a **car/IDEmu experiment** — does the loader accept
   `<services>` in *our* manifest and put a `CPxyKombiInterface*` into `dependencies` (retrievable with
   two already-exported calls, `Bundle::operator[]` @ `0x10070` and `Variant::as<T>` @ `0xc654`); and
   only then (b) **decompilation of the `CPxyKombiInterface` vtable** (`m_FactoryInstID_CIC_01`
   `0x92e8fb8`) to learn which of its ~40 slots carry range/speed/gear. This is the *only* large
   decompilation item left.
2. **HUD.** Strictly after (1): `CPxyHUD_Terminal` (`m_FactoryInstID_Kombi` `0x92e9678`) is a Kombi
   instance, so it is the same vtable class of work. `MODEL-NAMESPACE.md:362-373` stands: no readable
   HUD state by name, ever.
3. **One small function, optional:** whether `HmiMain`'s `CRemoteAppDataRequestModel` auto-activates on
   page focus — if it does, one of our three `dlsym`s becomes unnecessary. Cheap to answer on-car by
   registering without activating and watching for updates; **no decompilation required to test it**.
4. **CDS** (94 names): not needed for this app. When wanted, it is an *empirical* decode of the wide
   string per property (`MODEL-NAMESPACE.md:447-451`), not decompilation.

**Explicitly not needed:** address-based patching of `HmiMain` (the ~40-address path). Every name-based
route above is stable across builds; the addresses are not (`MODEL-NAMESPACE.md:489-492`).

---

## 10. One-paragraph recommendation

Adopt CFW for what it provably is — a correct SH4 loader contract, a verified XML reservation scheme,
and a host-testable module ABI — and **reject it as a vehicle-data solution until the activation gap is
patched** (three `dlsym`s we already have addresses for). Do **not** adopt its flash layout, its
`autoStart=true`, or its 4-slot scheme for the first app. Prove the loader with a single 3-file
standalone plugin, HDD-first with `autoStart=false`, and only spend the fs0p3 write once something has
actually painted a pixel from a real `HmiMain`. Kombi/HUD remain our own work: one service request to
test, one vtable to decompile.
