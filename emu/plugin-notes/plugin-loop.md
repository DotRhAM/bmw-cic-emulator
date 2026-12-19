# HMI plugin dev loop in the emulator (LEDGER B42 / review R1) — 2026-12-18

Emulator and static analysis only. No car access. Labels: **proven** = from disassembly of
`firmware/local/f13-us/carfs/hmi/HmiMain` or from a logged emulator run named here; **inferred**; **untested**.

## 0. Result

- A no-op plugin we built (`NopPlugin`) is found, allowed, dlopen'ed, created and integrated by the
  car's unmodified HmiMain in QEMU, and the main menu is pixel-identical to the no-plugin baseline
  (**proven**, 2 runs).
- "Allowed" for any plugin not named `PIM` is the **coding predicate `REMOTE_HMI != nicht_aktiv`**
  (HMI coding block, byte 19, mask 0x38). Not a signature, not FSC (**proven**, §1.3).
- Negative control: same image with `REMOTE_HMI = nicht_aktiv` gives `Error: Plugin is not allowed`
  / `Loading of plugin failed: NopPlugin` and `create()` is never called (**proven**).
- A plugin that faults in `create()` kills HmiMain before the first frame: black screen at 45 s and
  80 s (**proven** in the emulator, which has no watchdog). On the car that is the boot-loop case (§4).

## 1. How HmiMain loads plugins (static, HmiMain = firmware/local/f13-us/carfs/hmi/HmiMain, GOT base 0x9260d94)

String references in this TU are GOT-relative literals (`mov.l @(disp,pc)` → `add r12`), which is why
`docs/PLUGINAPP-CONNECTOR.md` §3.1 found "zero static xrefs" to the loader strings: it searched for
absolute words. Searching `string − GOT` finds every one (e.g. `Plugin is not allowed` 0x9151ec0 →
literal 0xffef112c at 0x8e5949c, used at 0x8e592d6). **Correction to that doc's "consuming code is not
present": it is present, at 0x8e57660–0x8e59964** (proven).

### 1.1 Discovery (proven)
- `CHmiGenMain` (0x828a2e4) constructs `CAppManager(m_pSpecialAppsHelper, …)` (ctor 0x8e57660) and
  points it at `<ro>/Plugins` = `/usr/Hmi/data/ro/Plugins` (`/usr/Hmi/data/ro` → `/mnt/EFS_RO/Hmi/data/ro`).
- Scanner 0x8e57f20: `opendir`/`readdir` the Plugins dir, `stat` each entry, for each **directory**
  log `Searching in subDir…` and look for files ending in **`.manifest`** (0x8e581d8). Each manifest →
  `new ManagedPluginApp` (0x94 bytes, ctor 0x8e58dcc) → parse (0x8e590ec) → `Found plugin: <name>`
  or `Loading of plugin failed: <name>`.
- Observed, not explained (untested why): `A4AApp/` (has a `.manifest`) is never logged as searched;
  `PIM/` and our `NOP/` are. `TerminalUIApp` (`.terminalui`, no `.manifest`) is handled by another path.

### 1.2 Manifest parse order (0x8e590ec, proven)
`<plugin>` tag → `<name>` (required) → **allowed?** → `<type>` (`App`, else only a warning) →
service dependencies (`<services>`: MobileOffice / Navigation / KombiInterface) → `<parameters><DescFile>`
(required) → `<file>` (required) → return OK. Then start (0x8e59670): `pluginAppConnector` dependency
(required) → if `<file>` == `{staticLibrary}` no DLL (BMW's PIM/A4AApp code is inside HmiMain);
else `{pluginDir}` is substituted and `bmw::DynamicLibrary::load(file)` (dlopen) →
`findSymbol("pluginAppInfo")` must be non-NULL → `info+12` (create) and `info+16` (destroy) must be
non-NULL (`entry point is invalid` otherwise) → create(dispatcher, name, dependencies, parameters) →
`OK: <name> (<n>)`. This matches the 20-byte `pluginAppInfo` ABI used by the community AA/CFW plugins.

### 1.3 The "allowed" predicate (proven)
- `ManagedPluginApp+0x80` = `CAppManager+0x28` = `CHmiGenMain::m_pSpecialAppsHelper` (GOT reloc
  `_ZN11CHmiGenMain20m_pSpecialAppsHelperE`). Parse calls its vtable slot 2 with the plugin; 0 → not allowed.
- `CSpecialAppsHelper` vtable 0x9180060, slot 2 = **0x828c590**:
  - name == `"PIM"` → `IHmiVariantServer::getInstance()->` feature `0x274a` (via `m_VA_IVA_MAPPING`;
    this is what `MACRO_PIM` flips, consistent with the review's kM/allC logs).
  - any other name → `return !L6Coding::isValue(0x144)` (0x8915214 → 0x891cfd0, `L6Coding.cpp`).
- Coding descriptor 0x144 in HmiMain's own table (`firmware/tools/mkcoding_v.py`) = **`REMOTE_HMI = nicht_aktiv`**
  (HMI block byte 19, mask 0x38, value 0). Siblings: 0x143 `REMOTE_HMI` (aktiv, 1), 0x145 `restricted` (2).
  So allowed ⇔ REMOTE_HMI ∈ {aktiv, restricted, any non-0 value}. `restricted` passing is inferred
  from the code, untested.
- No signature, hash, certificate or FSC check anywhere on this path (proven for 0x8e590ec/0x8e59670/
  0x828c590). The only gate is that coding value. Satisfied here in the **synthetic** emulator coding.

## 2. Build and run

| Path | What |
|---|---|
| `emu/plugin/nop.cpp` | the plugin: builds `bmw::PluginApp`, registers nothing, logs to `/dev/shmem/nop-plugin.log`; `-DNOP_CRASH` = NULL write in create |
| `emu/plugin/NopPlugin.manifest`, `NopPlugin.xml` | manifest (`<file>` absolute, `DescFile` `{pluginDir}`, connector MOST id 0) and a minimal one-state UI description (`applicationType="Multimedia"`) |
| `emu/plugin/build.sh` | SH-4 build in `bmw-cic-sh4-sdk:qnx632` (SDK read-only, as `emu/m2/build.sh`); link-only stub libs for `libAppFramework.A.so`, `libCoreFramework.A.so`, `libecpp-ne.so.4` (the car's libs have no section headers, so `ld` rejects them). Output `emu/plugin/build/NopPlugin.so` (3156 B), `NopPluginCrash.so`; no `.ctors` |
| `emu/plugin/run.sh NAME nop\|crash\|none [mkcod args]` | image `cod-plug-NAME` from `us-best.args` + extra args, plugin added via `M4V_EXTRA` as `mnt/EFS_RO/Hmi/data/ro/Plugins/NOP/{NopPlugin.manifest,NopPlugin.xml,NopPlugin.so}`, one QEMU boot through `m4v-run.py` and the guarded `emu/m4/etc/m4v.sh`; results `emu/run/cod-plug-NAME.res`, `m4-consolecod-plug-NAME.log`, `m4-shotcod-plug-NAME-{45,80}.png` |

Loop: edit `nop.cpp` → `./build.sh` → `./run.sh X nop --set REMOTE_HMI=-` (≈ 2.2 min wall).
No new args file was needed: `--set REMOTE_HMI=-` is passed through `mkcod.py`; `us-best.args` unchanged.

## 3. Acceptance (emu/run/, 2026-12-18)

| Run | Coding | Plugin | OTF / plugin log | Menu md5 (45 s, 80 s) |
|---|---|---|---|---|
| `plug-rhA-nop1` | us-best + REMOTE_HMI aktiv | nop | `Searching in subDir…/NOP`, `Plugin: …/NopPlugin.manifest`, `Found plugin: NopPlugin`, `OK: NopPlugin (0)`, `Integration of application 21 (NopPlugin) took 1251 ms`; `NOP: create enter`, `NOP: PluginApp constructed` | 2d05904a…, 2d05904a… |
| `plug-rhA-nop2` | same | nop | same lines (integration 1167 ms) | 2d05904a…, 2d05904a… |
| `plug-rhA-none1` | same | none | — | 2d05904a…, 2d05904a… (baseline) |
| `plug-rhN-nop1` | us-best (REMOTE_HMI nicht_aktiv) | nop | `Error: Plugin is not allowed`, `Loading of plugin failed: NopPlugin`; no plugin log file (create never ran) | 2d05904a…, 2d05904a… |
| `plug-rhA-crash1`, `-crash2` | REMOTE_HMI aktiv | crash | `NOP: create enter`, `NOP: crash variant, writing to NULL`; OTF log ends at w1 (HmiMain's buffered OTF output is lost); `pidin -p HmiMain` = one thread left, REPLY-blocked (process tearing down) | 42a159f6… = all black |

Full md5 of the menu frame: `2d05904a16be7e76ecee4a3afa7de684` (8-entry US menu, CD/Multimedia highlighted).
In all runs PIM is `not allowed` (MACRO_PIM off in us-best); REMOTE_HMI does not change the main menu.

## 4. G2 rehearsal facts

1. **Files a real install adds:** one new directory `Plugins/<X>/` with `<X>.manifest`, `<X>.xml`,
   `<X>.so` (here 505 B + 372 B + 3156 B). No existing `EFS_RO` file is modified, and none needs to be:
   discovery is a directory scan, there is no registry or list to edit (proven, §1.1).
   Use an absolute `<file>` path under `/usr/Hmi/data/ro/Plugins/<X>/` (or `{pluginDir}`; only
   `DescFile` with `{pluginDir}` was exercised here).
2. **CODING CHANGE MAY BE REQUIRED — OUTSIDE G2 SCOPE.** The plugin loads only if this car's
   `REMOTE_HMI` coding is not `nicht_aktiv`. The car's real value is **unknown** (no real coding in any
   dump, LEDGER B39). If it is `nicht_aktiv`, a G2 install is a no-op that logs `Plugin is not allowed`,
   and making it load needs a coding write, which G2 does not cover and CLAUDE.md does not permit.
   Settle it first with a READ-ONLY car check (below). (Upside: with `nicht_aktiv` a crashing plugin
   cannot boot-loop the unit either, inferred.)
3. **Crash behaviour:** plugins are loaded and `create()`d during HmiMain start-up, before the first
   frame, on every boot (proven: crash variant → no frame ever). HmiMain has no guard around `create()`
   (proven: process dies). On the car the inferred path is HMI watchdog → reset → the same crash: a boot
   loop, recoverable only by removing the directory from a shell (G2 recovery). Not tested on the car.
4. Loader order relative to boot (emulator): plugin found at OTF record ≈100 of ≈300, immediately after
   `Remote Application … registered`; plugin create < 45 s after HmiMain launch under TCG. The car's
   power-on → plugin-load time is still to be measured (CLAUDE.md G2 asks for it).
5. What the no-op does in RAM only: writes `/dev/shmem/nop-plugin.log`. For the car version write
   nothing (or `/tmp`) and keep `create()` trivially safe.

### Recommended READ-ONLY car commands (not run; user present)
- `ls -lR /mnt/EFS_RO/Hmi/data/ro/Plugins` and `sloginfo` after boot (review C5): on this unit
  `Plugin is not allowed` for PIM only says MACRO_PIM; it says nothing about REMOTE_HMI.
- The coding read of review C1 (`mkdir /tmp/cod; cp /dev/eeprom/Coding/Cod_Master/* /tmp/cod/`, FTP GET),
  then offline: `REMOTE_HMI = (HMI[19] & 0x38) >> 3`; 0 = nicht_aktiv (not loadable), 1 aktiv, 2 restricted.

## 5. Stretch C (visible contribution) — not achieved, untested beyond one look

With `NopPlugin` loaded (`applicationType="Multimedia"`, one hmiState + button in the XML), pressing
CD/Multimedia (`m5-run.py --script`, image `cod-plug-rhA-nop1`) shows Music search / Current playback /
Top 50 / "Please wait…"; no `NOP` row (`emu/plugin/shots/plugC-multimedia*.png`). Where an RHMI
`pluginApp` of a given `applicationType` surfaces (probably a list that stays at "Please wait…" until
its data arrives, or behind ConnectedDrive / BMW Apps) is not determined. Next step: the CFW notes
(`third_party/cic-plugin-framework/docs/hmi-routes.md`) describe entries appearing under Multimedia with
`REMOTE_HMI=aktiv` in their emulator; compare their XML (`applicationWeight`, `hmiAction` targets) and
open the list long enough for "Please wait…" to resolve.

## 6. For the parent (docs/ not edited)
- `docs/PLUGINAPP-CONNECTOR.md` §3.1 "the consuming code is not present in either dumped binary" is
  wrong: the loader is in HmiMain at 0x8e57660–0x8e59964; its strings are reached through GOT-relative
  literals (§1 above). Append a correction.
- LEDGER B42: can move to done for the emulator part, with the REMOTE_HMI gate and the open car
  question (§4 item 2).
