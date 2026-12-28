# CIC coding write-mode research — how coding is written, and whether a bad state is recoverable

Desk research of 2026-12-26, corrected 2026-12-27 from the disassembly of `codingtool` and `vdev-eeprom` and a run of the car's own
`codingtool` in the emulator (§2). No car action, nothing written to `private/dumps/`.
Labels per CLAUDE.md §8: **proven** (read from a file / real command output / logged test), **inferred**, **untested**.
The EWESB clone at `scratchpad/ewesb` is an **untrusted** third-party reference; its claims are hypotheses, never evidence.
No VIN / password / key / signature / certificate bytes are reproduced; files are named by path only.

---

## 0. One-paragraph answer

On this CIC, coding is **configuration, not firmware, and it is not in any flash partition**. The six `Cod_Master`
files (plus `CAF_ID`, `CPS`, `Signature`, `Cod_Backup`) live in the unit's **EEPROM**, served by `vdev-eeprom` as a
resource manager at `/dev/eeprom`, reached over the **IOC tunnel** (`/dev/tunnelipc/e2p_ctrl` → `/dev/ipc/ioc/ch6`,
the same MCU link as CAN). **HmiMain reads the six `Cod_Master` files read-only at boot and interprets the bytes with
its own table; it never reads `CPS` or `Signature`.** So the HMI's boot behaviour is a pure function of the `Cod_Master`
bytes, and the signature is irrelevant to whether the HMI boots. **The car's `codingtool` cannot write: `set` is switched off in this
build. The EEPROM server `vdev-eeprom` takes a plain `write()` of `Cod_Master` bytes, checks no signature, and sends the bytes to the
EEPROM within that call; there is no flush.** The `0xc0050504` that EWESB sends is "Invalidate Cache" (all of this: §2, proven by
disassembly). So a writer of our own is needed and is possible. What it has to get right: one `write()` per file, never past the file's
end, and the read-back after an invalidate. Bad values degrade the HMI in the emulator, they do not stop it. Whether anything outside the
HMI objects to a stale signature is untested.

---

## 1. Q1 — persistence & integrity: where the bytes live and what guards them

### 1.1 Physical location (proven)
- Coding is **behind the IOC, in EEPROM**, not in flash. `vdev-eeprom` (boot IFS, build Apr 17 2012) mounts `/dev/eeprom`
  with default channel `/dev/tunnelipc/e2p_ctrl`; `starter.cfg` starts it with no arguments; `/mnt/logistics/e2pimg`
  (its optional mirror file) **does not exist** on this car. So the store is the IOC-side EEPROM with a RAM cache in
  `vdev-eeprom`.
  Source: `docs/research/CIC-VEHICLE-NETWORK-REVIEW.md` §G.2, coding-review §2. **proven**; the cache by disassembly (§2.2).
- A full scan of **all eight flash partitions** + HDD `EFS_RO` + `hbpersistence` + `hbdata` + runtime + captures found
  **no `Cod_Master` bytes and no `e2pimg`** (coding-review §2, XOR-distance scan at 1397/1536). `fs0p1` is EQ presets,
  `fs0p5`/HBpersistence is FSC certs + persistency, `fs0p6` is SVK. **proven (by search).**
- **CLAUDE.md correction needed (proven):** CLAUDE.md H3 and §4 say HBpersistence / `fs0p5` holds *coding*. It does not —
  it holds FSC certs and persistency only. Coding is not in any flash partition. (coding-review §2 already flags this;
  LEDGER correction suggested.) Consequence: a coding write touches **no flash partition**, so H1/H3 (flash) are not the
  relevant control; the relevant control is `/dev/eeprom` itself (see §1.4, §6).

### 1.2 The store layout (proven, from `private/captures/syspage-20261217/dev-ls.txt`)
```
/dev/eeprom/Coding/.raw        3072 B   = CPS 7 + Signature 132 + Cod_Master 1397 + Cod_Backup 1536
/dev/eeprom/Coding/CPS            7 B
/dev/eeprom/Coding/Signature    132 B
/dev/eeprom/Coding/Cod_Master/  .raw 1397 = named 648 + resv_Cod_Master 749
    HMI 120  Audio_System 120  ExBox 120  Telefon_Telematik_Online 80
    System_Adjustment 100  APIX 100  CAF_ID 8                        → 648 B named total
/dev/eeprom/Coding/Cod_Backup/  .raw 1536 = same seven + resv 888
```
All coding files are mode `rw-rw-rw-`, owner root. **proven.**
Note the signed region: **648 B** of named `Cod_Master`. The untrusted EWESB `diag_probe` computes `md5(new648)` and
signs it — `648` is corroborated **by our own `dev-ls` sizes**, which is a genuine cross-check of the *scope* of the
signature (not of the scheme). **proven (scope)** / scheme **untrusted**.

### 1.3 Who validates, and when
- **HmiMain does NOT validate anything. (proven)** The emulator `fake-eeprom` open log (hmimain-boot.md item 7) shows
  HmiMain at boot opens exactly `Cod_Master/{HMI,ExBox,Audio_System,Telefon_Telematik_Online,System_Adjustment,APIX_CID}`,
  whole-file, once each; it **never** opens `CAF_ID`, `CPS`, or `Signature`. HmiMain then evaluates features by the rule
  `value=(byte&mask)>>ctz(mask)` (coding-review §1.2, proven by disassembly). → The Signature/CPS have **no effect on the
  HMI boot**. A stale or wrong signature is invisible to HmiMain.
- **Neither `codingtool` nor `vdev-eeprom` validates coding (proven, §2).** The code that checks a signature is in `CicHighEceUsaRoot`
  (`CHBSignatureIf::checkSignatureAndCRC`, "signature from Tester"), which also names `Coding/CPS` and `Coding/Signature`. **proven (strings)** /
  that it runs only in a tester's session is **inferred**.
- `CPS` (7 B) is best read as a **Coding Protection Status** block (inferred from the name); its
  encoding is not recovered.

---

## 2. Q2 — who can write coding on the unit

Sources: `EFS_RO/opt/bin/codingtool`; `vdev-eeprom`, which **is** in our dumps, in the LZO-compressed boot IFS of `fs0p2` (ELF at `0x420ef8`
of the decompressed image, so a search of the raw flash image does not find it). Both disassembled with the SDK's SH4 `objdump`
(docker image `bmw-cic-sh4-sdk:qnx632`). Addresses are virtual addresses.

### 2.1 `codingtool` reads, and cannot write (proven: disassembly and emulator)

- **`set` is switched off in this build.** Both forms (a value of one byte, a longer one) call the functions at `0x804443c` and `0x804445c`.
  Each prints `Writing of Coding Values not allowed` and returns 0, without any condition: no CPS state, mode or option changes it.
- Emulator, the unit's own file: `set gSYSTEM_EINSTELLUNGEN fCOUNTRY vECE` and `... 0x0a` print that line and "not written", exit code 3; no
  write reaches `/dev/eeprom`, the file is unchanged.
- **It has no flush.** `devctl` is in its symbol table but has no relocation, so nothing calls it. The BMW write code left in it (class
  `CCodingReaderWriter`, `0x8049d00`, never reached from `set`) opens the file `O_WRONLY`, writes it whole and closes it.
- The strings about `TunerBlock` (`world_area`, `country_code`, `hdID`) belong to a step after a successful `set` in the Audio_System
  block; as `set` never succeeds, it never runs. BMW's own way of coding may therefore also write these tuner values (inferred).
- Syntax: `list [gGROUP [fFUNCTION]]`, `get [gGROUP [fFUNCTION [vVALUE]]]`, `set gGROUP fFUNCTION vVALUE|0xNN`, one setting per run. `get` prints
  lines in the form of a `set` command. Exit codes seen: 0 done; `get` with a value: 1 it is set, 0 it is not; 2 not found; 3 not written;
  4 usage.
- **Its table is our model:** all 628 features of our six blocks are in it, each at the same byte and mask. Groups: `gHMI` = HMI, `gEXBOX` = ExBox,
  `gAUDIO_TUNER_TRAFFIC` = Audio_System, `gTELEFON_TELEMATIK_ONLINE` = Telefon_Telematik_Online, `gSYSTEM_EINSTELLUNGEN` = System_Adjustment,
  `gAPIX_CID` = APIX. Function = `f` + our name in capitals. It has 39 more names, among them `UNBELEGT` (unused).
- **Values:** of our model's 1983 named values the tool names 1970 at the same number, and 1561 with the same name (capitals, other characters
  as `_`). Where our model has only `-` the tool often has the name (e.g. `HDC_CIC` 1 = `AKTIV`): its table can fill our gaps.
- **14 features are longer than one byte** in its table (texts, curves). Our `coding.encode` sets only the first byte of a feature.
- "Reading Coding Data for the first time" is a trace line of the first read, kept in memory; no side effect.

### 2.2 `vdev-eeprom` accepts any coding bytes (proven: disassembly)

- **No check.** `write_function` (`0x8042a90` ff.) reads the client's bytes and hands them to `eeprom_write` (`0x804263c`). Neither looks at the name,
  the content, `CPS` or `Signature`, and the program links no hash or crypto function.
- **Written at once.** `eeprom_write` copies the bytes to its cache and sends them to the IOC in pieces of at most 50 bytes, waiting for the
  answer to each, before `write()` returns; an error comes back to the caller. The car's log shows it for BMW's own small writes
  ("Write request name=... length=7", then "12 bytes written", `runtime-20261217/sloginfo.txt`).
- **The devctls:** `0xc0050504` = Invalidate Cache (clears the RAM cache, writes nothing), `0xc0050501` = write the data that comes with it.
  Anything else: `ENOSYS`. There is no flush and none is needed.

Four traps for a writer, all from the same code:

1. **One `write()` per file.** The server does not advance the file position after a write. A file sent in two pieces ends with the second
   piece at the start of the file. FTP `STOR` does not control the splitting, so it must not be used on the car.
2. **Never seek past the end of a file and write:** the server stops itself (`offset <= data->length`), and the starter does not restart it
   (`IGNORE_ALL`, 0 restarts). A write that is too long is cut off, not refused.
3. **Read-back proves nothing without an invalidate.** The cache takes the new bytes before the EEPROM does, so after a failed write a read
   can still show the new value. Order: write, check the return value, `0xc0050504`, read.
4. More than 50 bytes go out in pieces; power lost between them leaves the file half new. Writing only the changed byte (`lseek`, then a
   `write()` of 1 byte) is a single piece.

### 2.3 The same software on the emulator and the car (user, 2026-12-27)

`codingtool` can be that software for reading only. The writer is `car/coding/codewrite.c`, one binary for both sides: `cic car coding` uploads
it to RAM (`/dev/shmem`), runs it over telnet and removes it. It changes single bytes, only where the old byte is still what was read, and
reads the whole file back after clearing the cache. On the car it runs under gate G3 (CLAUDE.md §1a). Every coding command needs `--target car` or `--target emu:NAME`; nothing else, `CIC_TARGET` included, stands in for it.

---

## 3. Q3 — what do routines 0x31 62 / 0x31 63 do?

- These are **UDS RoutineControl (service 0x31)** routines, IDs `0x62xx`/`0x63xx`, named by EWESB
  `STEUERN_CODIERUNG_MASTER_BEREICH` (control coding master area) and `STEUERN_CODIERUNG_REFERENZ_CRC` (coding reference
  CRC). In EWESB's **untrusted** f-series flow they run over 6801 (HSFZ to an on-car diagnostic server) **after** the
  file write + `devctl` flush: `MASTER_BEREICH` = make/validate the master area authoritative (and mirror to
  `Cod_Backup`); `REFERENZ_CRC` = recompute+store the reference CRC so the diagnostic layer considers coding consistent.
  **inferred from names** / **untrusted** (EWESB only).
- **Not found in any of our own binaries' strings** (`codingtool`, the `CicHighEceUsaSecond`/`Root` cores). So their
  behaviour **on this unit is untested.** They are not needed to get bytes into the EEPROM (§2.2).

---

## 4. Q4 — recoverability (the load-bearing question)

### 4.1 What bad coding does to the HMI (proven, emulator)
From `docs/research/emulator/m4-notes/coding-experiments.md`:
- **Garbage `Cod_Master` byte does NOT crash HmiMain.** `BAUREIHE=0xdf` (no matching alias): log fills with
  `ResDB debug: fatal, could not read database header`, `PeerDatabase.h:201 !"could not initialize"`, failed bitmap
  loads — **and the menu still renders** (byte is non-zero → variant check passes, the F13 DB is simply never opened).
- **Zero coding** (`run zero`): the HMI still boots and shows a main menu (the CD/Multimedia top row is present).
- **Unsupported languages:** `(1U < uNumLanguages)` assertion is **logged**, HmiMain falls back to German and keeps
  running (`Language 3 not available, will use 1 instead`).
→ Within everything we have exercised, bad `Cod_Master` bytes **degrade** the HMI; they do not make HmiMain exit.

### 4.2 What that means for the boot-loop class (inferred, strong)
- A stale/wrong `Signature` or `CPS` is **invisible at boot** (HmiMain never reads them — §1.3, proven). So it cannot
  cause a bad boot.
- The dangerous boot-loop path (BOOT-CHAIN §4a/§6: HMI fails to reach `HMIReady` → `HMI_DIED`/watchdog →
  `CGOnOffDevCtrl::requestReset(2)` → IOC resets the unit → same failure again) is driven by the HMI **not registering /
  not reaching HMIReady**. Bad coding we've tested does **not** stop `HMIReady` (the menu renders). So coding is, from
  the boot standpoint, one of the **safer** things to change. **inferred** (emulator behaviour + boot-chain model).
- **Telnet recovery stays available:** telnet/ftp has no HMI edge in the plan graph and comes up around/after `HMIReady`
  (BOOT-CHAIN §5/§6, inferred). Since bad coding doesn't stop `HMIReady`, telnet stays reachable → a wrong byte is
  correctable by writing the old bytes back over telnet. The only channel **proven** independent of HMI state is the
  serial console inside the unit.

### 4.3 The real risk (inferred)
Not "HMI won't boot" — it is **corrupting the EEPROM store itself**: power loss between the pieces of a write, a file sent in
two writes, or a write past the end that stops the server (§2.2). The EEPROM sits behind the IOC MCU;
a structurally corrupt coding store is **not** repaired by a flash reflash (coding is not in flash), and if `CPS`/
`Signature` consistency is enforced by a path we have not mapped, full recovery could require BMW tooling.

### 4.4 Failure modes, classified
| failure | boot effect | recoverable how | label |
|---|---|---|---|
| wrong feature byte (value in range) | HMI shows wrong option set; boots | write old byte back over telnet | **proven** degrade / recovery **inferred** |
| `Cod_Master` byte with no alias (e.g. `BAUREIHE=0xdf`) | DB/bitmap errors logged, HMI still renders | same | **proven** (emulator) |
| stale/wrong `Signature`/`CPS` | none at boot (HmiMain ignores) | n/a for boot; re-sign only matters to diagnostics | **proven** ignore / diag effect **untested** |
| a byte that drives HmiMain to a hard exit | would risk HMI_DIED → reset loop | telnet if it still comes up; else serial | **untested** (not observed; not all 630 features swept) |
| half-written coding file (power loss, split write) | depends; store itself damaged | write the backed-up files again (nothing checks them, §2.2); possibly BMW tool | **inferred**, the true persistent risk |

---

## 5. Q5 — minimal safe write primitive, and the integrity we must reproduce

**Smallest safe write:** the **changed byte** of **one** `Cod_Master` file with `lseek` and one `write()`, then invalidate the cache and read
back (§2.2). Integrity:

- **For HMI behaviour at next boot: reproduce nothing.** HmiMain ignores `Signature`/`CPS` (proven). Writing the one
  byte is sufficient for the HMI to behave per our bytes.
- **For diagnostic/coding-subsystem consistency:** reproduce (a) `REFERENZ_CRC` — a **CRC**, computable by us once its
  coverage/polynomial is known, and (b) the `Signature` — RSA over MD5 of the 648 B (per EWESB; e=3). The signature needs
  the **private key** unless the scheme is genuinely forgeable; **we will not use EWESB's embedded key material** (§6,
  CLAUDE.md §6/§7). 

**Verdict:** write `Cod_Master` bytes only and leave `Signature`/`CPS`/`Cod_Backup` alone. `vdev-eeprom` accepts that (§2.2, proven) and the HMI
does not look at the signature (proven, emulator), nor does the main process (proven, §8). Coding is then inconsistent for a diagnostic tester;
what BMW's tools make of it is **untested**. We do not sign and do not use EWESB's keys. Rehearse every
change in the emulator first.

---

## 6. Q6 — how the emulator rehearses `read → set → write → (reboot) → read`

**Built, 2026-12-27** (`cic test coding-set`, 25 of 25; `cic test coding-ui`, 22 of 22):

- `fake-eeprom` behaves as §2.2 describes the car's server: a write is stored when it returns, the position does not move, too much is cut
  off, an offset past the end ends the server, `0xc0050504` clears the cache. Not modelled: `0xc0050501`, `CPS`, `Signature`, the IOC and its
  timing, a power loss during a write.
- An emulated unit keeps its store on its HDD, `/mnt/hbuser/coding` (`emulator/guest/boot/cic.sh`). It is filled from the image's coding
  at the first boot, and again when the image's coding is no longer what it was filled from (`.seed`), so a changed profile wins.
- `cic car coding` (interactive) and `cic car coding set FEATURE=VALUE` write with `codewrite`; the car's own `codingtool get` reads the same after it.

The fake follows a disassembly; that the car's server behaves so is **untested** until the first write on the car.

---

## 7. Writing on the car

`cic car coding --target car` (interactive) or `cic car coding set FEATURE=VALUE --target car`, under gate G3 (CLAUDE.md §1a). It backs the six
files up to `private/coding-backups/`, shows the changes, asks, runs `codewrite` and notes the change in `CIC-CHANGES.md`. Way back: the old
values, the same way. **Untested on the car.** `connect.py` still refuses every other write to `/dev/eeprom`.

---

## 8. Open questions and the evidence that closes each

1. ~~Does `vdev-eeprom` check a signature on a write?~~ **No (proven, §2.2).** ~~Does the main process look at it at a start?~~ **No (proven,
   disassembly):** `CicHighEceUsaRoot` and `...Second` are one program (ELF at `0x4caef8` of the decompressed boot IFS). It reaches the coding files
   through one object (`0x8168ea4`), with the file's number as a constant at all 86 places; 7, `Coding/Signature`, is at none, and nothing refers to
   the path of `CPS`. It writes coding at one place, a byte of `Audio_System` (`0x82d5e34`): that file can change without us. Still open: what BMW's
   diagnostic tools make of a stale signature.
2. ~~What triggers `Writing of Coding Values not allowed`?~~ **Nothing: always (proven, §2.1).**
3. ~~The flush command.~~ **There is none (proven, §2.2).**
4. **`REFERENZ_CRC` coverage/polynomial and `MASTER_BEREICH` semantics on this unit.** Only EWESB names them (untrusted).
   Closes by disassembling the on-car diagnostic server (`CicHighEceUsaSecond`), or a read-only :7331/6801 capture of a
   legitimate coding session (user present).
5. **Does any coding value drive HmiMain to a hard exit (boot-loop)?** Not observed; not all 630 features swept. Closes by
   a broader emulator coding sweep watching for an HMI exit / missing `HMIReady`.
