# BMW_APPL (MoCCA / Combox) — FBlock provider interface analysis

Target: `/private/tmp/claude-501/s/398786958692/scratchpad/combox/combox-fs/fs0pB/MoCCA/BMW_APPL`

All items are **proven from the binary** unless explicitly marked inferred/untested. Dump provenance unknown: hypothesis about "a" Combox.


## ELF / addressing

- ELF32 LSB SH-4 QNX dynamic, no section headers. PT_LOAD #0: file off 0, vaddr `0x8040000`, filesz `0xc2e3e4` (R+X). PT_LOAD #1: off `0xc2e3e4`, vaddr `0x8c6f3e4`, filesz `0x6b384` (R+W).

- `.text` starts ~`0x80480c0`; `_fini` at `0x899cc00`. DT_SYMTAB has 633 imported symbols only (no internal symbol table).


## Summary of FBlocks PROVIDED

| FBlock | Component / class | FktIDs | Evidence |
|---|---|---|---|

| **0x50 Telephone** | `CNADTelephoneMostDeviceCtrl` (27), `CTelephoneMostDeviceCtrl` (31) | 27 + 31 | FktID switch in each `onCommand` |

| **0x51 GeneralPhoneBook** | `CPhonebookMostDeviceCtrl` (component `phonebook`) | 11 | FktID switch in `onCommand`; component→FBlock table at `0x8ca73ac` |

| **0x54 Bluetooth** | `CBluetoothMostDeviceCtrl` | 17 | 12-byte FktID→member-fn table `0x8c7307c`; FBlockID check `cmp #84` |

| **0xDD DUMM** | DummAdapterDevImpl-side class (ctor `0x857bb68`) | 34 | descriptor `0x8c339e0`, keys `0x8c33a74` |

| **0xDD DUMM provisioning** | `ProvDUMMDevImpl` (ctor `0x83e17f4`) | 13 | descriptor `0x8ad0670`, keys `0x8ad06b0` |

| **0xDC** | `ComMgrAdapterDevImpl` (ctor `0x83b1568`) | 20 | descriptor `0x8acfd98`, keys `0x8acfdf4`; component table byte `0xDC` |

| **0xDE Telematics** | `CTelematicAssistDeviceImpl` (ctor `0x85379b8`) | 46 | FktID→member-property switch `0x85492cc` |

| **0xED PIM** | `CPIMMostDeviceCtrl` (component `PIM_Service`/`PIM`) | 36 | descriptor `0x8a58c94`, keys `0x8a58d30` |


Also in the component→FBlock init table (out of requested scope): DiagnoseFBlock (IDs `0x06`/`0xF9`; ambiguous), MicrophoneFBlock (`0x26`?), AuxInAudioPlayer1-4 (`0x24`), SVSFBlock (`0x11`), SWUpdateFBlock (`0xD4`), TeleXDevImpl (`0xDF`).


### NOT provided (consumed / proxies)

- **0xCD NavigationInfo**: no provider entry; strings `+++++++++++++MOST FBlock 0xCD in registry ++++++++++++` in `CDataServer` check whether a provider exists (GPS source); client/proxy (provider status inferred).

- **0x52 Navigation**: no provider entry; `CPPinguin::requestInitPinguin Init FBlock 0x5200` is client/filter init for `0x52` inst `0x00`, not a server (inferred).


## Dispatch mechanisms and exact tables

### 1. Compiler member-function-pointer table (Bluetooth)

`CBluetoothMostDeviceCtrl::onCommand` at `0x811a90c`: reads FBlockID from byte `[msg+5]`, checks `cmp.eq #84` (`0x54`) at `0x811a94e`, then linearly scans 12-byte entries at `0x8c7307c` (17 entries; loop `0x811a974..0x811a9e8`). Entry: `{u16 fktid; u16 flags=0; PMF {u32 ptr; u32 adj}}`; even ptr = direct code pointer, odd = vtable offset|1.


| FktID | Name (tsv 0x54) |
|---|---|
| `0x200` | CBluetoothEnable |
| `0x201` | CBD_Address |
| `0x220` | CBTInquiry |
| `0x221` | CDeviceList |
| `0x223` | CRemoveTrustedDevice |
| `0x224` | CSetPasskey |
| `0x402` | CUserFriendlyName |
| `0x420` | CDiscoverableMode |
| `0x421` | CPairableMode |
| `0x423` | CPasskeyRequired |
| `0x443` | CMovePosition |
| `0xC0A` | CManualConnectRequired |
| `0xC0C` | CBluetoothServiceActivationSwitch |
| `0xC10` |  |
| `0xC11` |  |
| `0xC12` |  |
| `0xC13` |  |


### 2. Binary-search switch(FktID) in onCommand (Telephone, Phonebook)

- `CNADTelephoneMostDeviceCtrl::onCommand` = `0x817c574` (FBlock 0x50, NAD); pools `0x817c72e..`, `0x817c910..`, `0x817caa8..`.

- `CTelephoneMostDeviceCtrl::onCommand` = `0x819df74` (FBlock 0x50, BLUE); pools `0x819e0e0..`, `0x819e27a..`, `0x819e3f0..`, `0x819e52e..`.

- `CPhonebookMostDeviceCtrl::onCommand` = `0x80da3bc` (FBlock 0x51); pool `0x80da576..`.

- All switch on `u16 [msg+6]` (FuncID); no FBlockID check inside (broker routing). Cases jump to virtual methods of the controller.


#### 0x50 — CNADTelephoneMostDeviceCtrl (27 FktIDs)
| FktID | Name |
|---|---|
| `0x110` | CSinkInfo |
| `0x112` | CDisConnect |
| `0x120` |  |
| `0x200` | CPhoneEnableStd |
| `0x210` |  |
| `0x252` | CCurrentNumber |
| `0x254` | CCallDuration |
| `0x260` | CCallHold |
| `0x261` | CResumeCall |
| `0x420` | CNetworkOperatorSelectionStd |
| `0x422` | CHomeNetwork |
| `0x427` | CRegisterState |
| `0x446` | CFSPOnOff |
| `0x462` | CSimcardReaderInfo |
| `0x550` | CMPMultiPartyCall |
| `0x551` | CMPReleaseActiveCallAcceptHeldCall |
| `0x553` | CMPSwap |
| `0x558` | CCCConferenceCall |
| `0x55A` | CCCJoin |
| `0x700` | CPhoneConnectionStatus |
| `0x703` | CReportedPhoneInfo |
| `0x905` | CTelephoneType |
| `0xB7F` | CAvailableTransceiverList |
| `0xC10` | CRemNoOfPinEntries |
| `0xC8B` | CAcceptHeldIncomingCall |
| `0xD00` | CMicrophoneMute |
| `0xD01` | CMicrophoneMuteStatus |


#### 0x50 — CTelephoneMostDeviceCtrl (31 FktIDs)
| FktID | Name |
|---|---|
| `0x111` | CConnect |
| `0x113` | CMute |
| `0x120` |  |
| `0x200` | CPhoneEnableStd |
| `0x203` |  |
| `0x21E` | CStartUpState |
| `0x250` | CDialNumberStd |
| `0x251` | CHangupCallStd |
| `0x25A` | CCallInfo |
| `0x260` | CCallHold |
| `0x261` | CResumeCall |
| `0x423` | CSignalQuality |
| `0x425` | CLockState |
| `0x443` | CSendDTMFStd |
| `0x499` | CSMSShowDetails |
| `0x512` | CSMSAttrib |
| `0x550` | CMPMultiPartyCall |
| `0x551` | CMPReleaseActiveCallAcceptHeldCall |
| `0x558` | CCCConferenceCall |
| `0x55A` | CCCJoin |
| `0x700` | CPhoneConnectionStatus |
| `0x703` | CReportedPhoneInfo |
| `0x905` | CTelephoneType |
| `0xB7F` | CAvailableTransceiverList |
| `0xC60` | CSMSAvailability |
| `0xC70` | CMPCAvailability |
| `0xC80` | CSMSShowListExt |
| `0xC8A` | CPutIncomingCallOnHold |
| `0xC8E` | CAutomaticRejectIncomingCallsList |
| `0xD01` | CMicrophoneMuteStatus |
| `0xD02` | CTelephoneUpDownLinkOffset |


Union 0x50: 0x110, 0x111, 0x112, 0x113, 0x120, 0x200, 0x203, 0x210, 0x21E, 0x250, 0x251, 0x252, 0x254, 0x25A, 0x260, 0x261, 0x420, 0x422, 0x423, 0x425, 0x427, 0x443, 0x446, 0x462, 0x499, 0x512, 0x550, 0x551, 0x553, 0x558, 0x55A, 0x700, 0x703, 0x905, 0xB7F, 0xC10, 0xC60, 0xC70, 0xC80, 0xC8A, 0xC8B, 0xC8E, 0xD00, 0xD01, 0xD02


#### 0x51 — CPhonebookMostDeviceCtrl (11 FktIDs)
| FktID | Name |
|---|---|
| `0x093` |  |
| `0x200` |  |
| `0x404` |  |
| `0x40A` |  |
| `0x450` |  |
| `0x470` |  |
| `0x475` |  |
| `0xC00` |  |
| `0xC10` |  |
| `0xC20` |  |
| `0xC6A` |  |


Note: `0xC6A` is computed as `0xC20+74` in the switch; `0xC00/0xC10/0xC20` also appear in tsv FBlock 0xED, but the component table built by `0x8052430` into `0x8ca73ac` pairs component `phonebook` with `0x51` (same table gives `phone=0x50`, `bluetooth=0x54`, `Telematic=0xDE`, `DummAdapter=0xDD`, `TeleX=0xDF`, `SWUpdate=0xD4`, `ComMgrAdapter=0xDC`, `ProvDUMM=0xDD`).


### 3. Generated CHBFunctionProperty descriptor tables (PIM, DUMM, ComMgr)

Descriptor layout: `{u32 count; u16 *keys; fn *fns; ...}`. Generic dispatcher `0x8814816(this, &desc, event)`: special-cases `[event+20]==12/13` (calls vtable+12/+16), else scans `keys[]` for `u16 key=[event+26]`, calls `fns[i](this,event)`. Stubs branch on `[event+20]` (op/reason; values seen `0`, `0x10`, `9`, `16`) and call controller virtual methods (often passing member offsets like `[this+20]+0x3e4`) or PMF tables (`0x8a58d78..`, `0x8a58ee0`, `0x8a58ef8`). Call sites: `0x82c70e0`, `0x8406fd4`, `0x840b43c`, `0x88d2708`.


#### 0xED PIM — CPIMMostDeviceCtrl (36)
- Ctor `0x82b30f0`; member `+92` built by `0x82c7030` (vtable `0x8a58b6c`); dispatcher `0x82c70e0` uses desc `0x8a58c94` (`count=0x24`, keys `0x8a58d30`, fns `0x8a58ca0`). Class vtable `0x8a537e0` strings: `CPIMMostDeviceCtrl`, `onContactQuery...`, `onCalendarQuery...`, `onMessagesQuery...`, `onReminder...`, `onTask...`, `onNote...`, `onPictureSizeSetup`, `onMAPDownloadConcept`.
- FBlock 0xED inferred from D00/D01/C03 matching tsv CPxyPIM; caveat: table record for `PIM_Service` at `0x8ca746c` stores byte `0x51` (unresolved table-field semantics / possible shared 0x51).


| FktID | Name (tsv 0xED) |
|---|---|
| `0x405` |  |
| `0x40F` |  |
| `0xC03` | CPictureSizeSetup |
| `0xC6A` |  |
| `0xD00` | CPIMDeviceSettings |
| `0xD01` | CPIMCEDeviceInfo |
| `0xD02` |  |
| `0xD03` |  |
| `0xD04` |  |
| `0xD05` |  |
| `0xD06` |  |
| `0xD10` |  |
| `0xD11` |  |
| `0xD12` |  |
| `0xD13` |  |
| `0xD14` |  |
| `0xD20` |  |
| `0xD21` |  |
| `0xD22` |  |
| `0xD23` |  |
| `0xD30` |  |
| `0xD31` |  |
| `0xD32` |  |
| `0xD33` |  |
| `0xD40` |  |
| `0xD41` |  |
| `0xD42` |  |
| `0xD43` |  |
| `0xD50` |  |
| `0xD51` |  |
| `0xD52` |  |
| `0xD53` |  |
| `0xD55` |  |
| `0xD60` |  |
| `0xD61` |  |
| `0xD62` |  |


#### 0xDD DUMM main/download/NGTP/cookies — class ctor 0x857bb68 (34)
- Desc `0x8c339e0` (`count=0x22`, keys `0x8c33a74`, fns `0x8c339ec`), dispatcher `0x88d2708`; strings `DummImpl`, `CookieMgr`, `CertMgr`, `onStartDownload...`, `onAbortDownload...`, `onUpdateCertificates...`, `responseUpdateRootCertificate...`; component table `DummAdapterDevImpl`=`0xDD` at `0x8ca749c`.


| FktID | Name (tsv 0xDD) |
|---|---|
| `0x005` | CAppUnavailability |
| `0xC00` | CAbortDownload |
| `0xC07` | CPauseDownload |
| `0xC08` | CResumeDownload |
| `0xC09` | CStartDownload |
| `0xC10` | CAbortUpload |
| `0xC17` | CPauseUpload |
| `0xC18` | CResumeUpload |
| `0xC19` | CStartUpload |
| `0xC20` | CCreateQueue |
| `0xC21` | CDeleteQueue |
| `0xC22` | CSendMessage |
| `0xC23` | CReceiveMessage |
| `0xC24` | CQueuePolling |
| `0xC25` | CUploadDownloadQueue |
| `0xC26` |  |
| `0xC28` | CSendMessageState |
| `0xC29` | CSendHTTPRequest |
| `0xC2A` | CMessagingManagerQueues |
| `0xC2B` | CUpdateQueue |
| `0xC30` | CDUMMVersion |
| `0xC40` | CCreateNGTPQueue |
| `0xC41` | CDeleteNGTPQueue |
| `0xC42` | CNGTPQueue |
| `0xC43` | CSendNGTPMessage |
| `0xC44` | CReceiveNGTPMessage |
| `0xC45` | CUpdateNGTPQueue |
| `0xC60` | CAppAvailabilityDEM |
| `0xC70` | CUpdateCertificates |
| `0xC80` | CAvailableCookies |
| `0xC81` | CGetCookies |
| `0xC82` | CSetCookie |
| `0xC83` | CDeleteCookie |
| `0xC84` | CDeleteAllCookies |


#### 0xDD DUMM provisioning — ProvDUMMDevImpl, ctor 0x83e17f4 (13)
- Desc `0x8ad0670` (`count=0x0D`, keys `0x8ad06b0`, fns `0x8ad067c`), dispatcher `0x840b43c`; strings `[DC_DD3]`, `ProvisioningControl`, `ProvisioningState`, `ARType`, `SPDeliverCoding`.


| FktID | Name (tsv 0xDD) |
|---|---|
| `0x005` | CAppUnavailability |
| `0xC30` | CDUMMVersion |
| `0xC50` | CGetPortalAccessData |
| `0xC51` | CProvisioningControl |
| `0xC52` | CProvisioningState |
| `0xC53` | CAccessData |
| `0xC54` | CGetACL |
| `0xC55` | CGetBCL |
| `0xC56` | CProvisioningVehicleProfile |
| `0xC57` | CProvisioningConfiguration |
| `0xC58` | CGetProvParameter |
| `0xC59` | CGetPortalAccessDataCustomerDevice |
| `0xC5A` | CAccessDataCustomerDevice |


#### 0xDC ComMgrAdapterDevImpl, ctor 0x83b1568 (20)
- Desc `0x8acfd98` (`count=0x14`, keys `0x8acfdf4`, fns `0x8acfda4`), dispatcher `0x8406fd4`; strings `[DC_DC2]`, `AccessControlMgr`, `ComMgr`, `onOpenPort...`, `onClosePort...`, `onGrantAccess...`, `onCloseAccess...`, `onVehicleAuthLevel...`, `onConnectionAvailability...`, `onCurrentNetworkStatus...`; table record byte `0xDC` at `0x8ca7484`. Not in functions.tsv.


| FktID |
|---|
| `0x5` |
| `0xC30` |
| `0xC31` |
| `0xC32` |
| `0xC40` |
| `0xC41` |
| `0xC50` |
| `0xC51` |
| `0xC52` |
| `0xC53` |
| `0xC54` |
| `0xC55` |
| `0xC56` |
| `0xC57` |
| `0xC58` |
| `0xC59` |
| `0xC5A` |
| `0xC5B` |
| `0xC5D` |
| `0xC5E` |


### 4. FktID→member-property switch (TelematicAssistDevice)

- Class `CTelematicAssistDeviceImpl`, ctor `0x85379b8` (factory size `0x1c4` at `0x804c93c`), vtables `0x8b3c204`, `0x8b3c290`, `0x8b3c2ec`; component table `TelematicAssistDevice`=`0xDE` at `0x8ca7490`.
- Lookup/switch `0x85492cc(this+0xcc, fktid)`: compiler binary-search tree on `r5` vs immediates (pool `0x8549420..`), returning member property object. `InitUnusedFunctions` at `0x8536bce..0x8536e80` iterates a subset for init/deinit.


| FktID | Name (tsv 0xDE) |
|---|---|
| `0x400` | CTelematicsFunctionTrigger |
| `0x402` | CTelematicInitialisationStatus |
| `0x403` | CAvailableTelematicServices |
| `0x500` | CTeleserviceMobileServiceCallStatus |
| `0x502` | CTeleserviceDealerServiceCallStatus |
| `0x503` | CTeleserviceHotlineServiceCallStatus |
| `0x580` | CEmergencyCallStatus |
| `0x58F` | CPOI_Delete |
| `0x590` | CPOI_InformationServiceResults |
| `0x591` | CPOI_InformationServiceStatus |
| `0x592` | CTrafficInfoServiceStatus |
| `0x667` | CTMCAccessProfiles |
| `0xC00` | CTelematicInfoMessageShowList |
| `0xC01` | CTelematicInfoMessageShowDetails |
| `0xC02` | CTelematicInfoMessageAttribute |
| `0xC03` | CTelematicInfoMessageStorage |
| `0xC04` | CTelematicInfoMessageAnswerDelete |
| `0xC05` | CTelematicInfoMessageFetchStatus |
| `0xC06` | CTelematicInfoMessageNewMessageIndication |
| `0xC07` | CTelematicInfoMessageShowListNGTP |
| `0xC08` | CTelematicInfoMessageShowDetailsNGTP |
| `0xC09` | CTelematicInfoMessageAttributeNGTP |
| `0xC10` | CTeleXVoiceServiceTrigger |
| `0xC11` | CTeleXVoiceServiceTerminate |
| `0xC12` | CTeleXVoiceServiceCallStatus |
| `0xC13` | CRegisterState |
| `0xC40` |  |
| `0xC41` |  |
| `0xC42` |  |
| `0xC43` |  |
| `0xC44` |  |
| `0xC50` |  |
| `0xC60` | CPOI_InformationAttributesResult |
| `0xC61` | CPOI_InformationServiceShowList |
| `0xC62` | CPOI_NewMessageIndication |
| `0xC63` | CPOI_InformationServiceShowListNGTP |
| `0xC64` | CPOI_InformationServiceShowDetailsNGTP |
| `0xC65` | CPOI_NewNavigationDestinationIndication |
| `0xC66` | CPOI_InformationServiceAttributeNGTP |
| `0xC70` | CTelematicMsgNewIndication |
| `0xC71` | CTelematicMsgShowList |
| `0xC72` | CTelematicMsgShowDetails |
| `0xC73` | CTelematicMsgAttributes |
| `0xC74` | CTelematicMsgAnswer |
| `0xC75` | CTelematicMsgDelete |
| `0xC76` | CTelematicMsgNewNaviDest |


Not found in this switch (present in CIC tsv): `0x251,0x253,0x254,0x255,0x25A,0x401,0x404,0x405,0x407,0x421,0x423,0x424,0x427,0x510,0x600,0xC20–0xC24`. Follow-up: likely another component/class or unimplemented.


## OpTypes and payload status

- **Not stored in the static tables**: dispatch is by FktID only; OpType/reason is checked at runtime inside handlers/stubs.
- MoCCA reasons in strings: `REASON_SET/GET/SETGET/NOTIFICATION/ERROR_AUTOSTATUS/DELETE_NOTIFICATION/DYNARRAY_INS|DEL`.
- Generated stubs branch on `[event+20]` (e.g. PIM C03 wrapper `0x82c718c` checks `{0,0x10}`; DUMM stubs check `9`,`16`) and dispatch to virtual methods / PMF slots; PIM method functions show `on...SRA`/`AA`/`STARTRESULTACK`/`ABORTACK`, Telematics shows `on...STARTRESULTACK`. A per-FktID numeric OpType bitmask was NOT recovered.
- Payload hints: stubs pass member offsets (`[this+0x3e4]` for PIM C03; `0x94/0xc4/...` in CTelematicAssistDeviceImpl) into generic CHBFunctionProperty helpers (framework strings `framework_frameworkcomponents_most_CHBFunctionProperty`, `CHBFunctionMethod`, code ~`0x809a...` / `0x80a9...`).


## Method

- Parsed PT_LOAD via ELF program headers; disassembled SH-4 with `sh4qnx` docker objdump on raw bytes; resolved `mov.l` literal pools to strings; tracked PC-relative `mov.w` literal constants through disassembly to decode binary-search switch cases; located descriptor tables via xrefs to `0x8814816`; mapped FktIDs to names via `functions.tsv`.


## Follow-up work

1. Resolve the `PIM_Service`/`0x51` vs `0xED` discrepancy by decoding the record format built at `0x8052430` into `0x8ca73ac` and the registration that binds FktID tables to FBlockKey.
2. Decode per-FktID OpType support by following each stub/handler branch on `[event+20]` and string logs.
3. Search other classes for missing 0xDE IDs (`0x251..`, `0x401..`, `0xC20–C24`).


---

## 0x54 Bluetooth — OpType recovery (2026-12-25, proven)

**Mechanism** (proven): `onCommand` (0x811a90c) dispatches **by FktID only** (checks FBlockID
== 0x54, scans the 12-byte table at 0x8c7307c, calls `handler(this+adj, event)`). The MOST
operation is the **"reason"** at `event[0]` — `onCommand`'s own trace string is
`"...FBlockID = 0x%X, FuncID = 0x%X, reason = 0x%X"`. Each handler branches on `event[0]` and
logs `'...unhandled reason 0x%X!'` for ones it rejects.

**Reason enum** (proven, table @0x8a91b50, `reasonToString`): 0 SET, 1 GET, 2 SETGET,
3 INCREMENT, 4 DECREMENT, 5 GETINTERFACE, 6 START, 7 ABORT, 8 STARTRESULT, 9 STARTRESACK,
10 ABORTACK, 11 STARTACK, 12 ACTIVATED, 13 DEACTIVATED, 14 INST_CHANGE, 15 ERROR_INTERNAL,
16 ERROR_AUTOSTATUS, 17(0x11) NOTIFICATION, 18 DELETE_NOTIFICATION, 19/20 DYNARRAY_INS/DEL …
(32 = UNDEFINED). Properties' GET/STATUS are auto-served by the framework (REASON_ERROR_AUTOSTATUS
path), so a settable property's handler typically only shows the SET path.

**Per-FktID classification.** Type/OpType from the proven reason compares + the handler's own
`MOST-Set:` / `MOST-Request:` / `MOST-Response:` log strings. "Property" = Set/Get/Status;
"Method" = StartResult (+Abort); "Notification" = event Combox→head-unit.

| FktID | Name | Type | OpType evidence |
|---|---|---|---|
| 0x200 | BluetoothEnable | Property | `MOST-Set: 'BluetoothEnable'` → **Set** (+Get/Status auto) |
| 0x201 | BD_Address | Property (ro) | no Set path → **Get/Status** (inferred) |
| 0x220 | BTInquiry | **Method** | reasons ABORT(7)+STARTRESULT(8); `MOST-Request: 'BTInquiry'` |
| 0x221 | DeviceList | Property/array | no Set; list + notification → **Get/Status** (inferred) |
| 0x223 | RemoveTrustedDevice | **Method** | STARTRESULT(8); `MOST-Request: 'RemoveTrustedDevice'` + ACK |
| 0x224 | SetPasskey | Property | GET(1) + name → **Set/Get** |
| 0x402 | UserFriendlyName | Property | `MOST-Set: 'UserFriendlyName'='%s'` → **Set** (+Get) |
| 0x420 | DiscoverableMode | Property | `MOST-Set: 'DiscoverableMode'` → **Set** (+Get) |
| 0x421 | PairableMode | Property | `MOST-Set: 'PairableMode'` → **Set** (+Get) |
| 0x423 | PasskeyRequired | **Notification** | reason NOTIFICATION(0x11) — Combox→HU event |
| 0x443 | MovePosition | **Method** | START(6); `MOST-Request/Response: 'MovePositionCtrl'` |
| 0xC0A | ManualConnectRequired | Property | no Set path → **Get/Notification** (inferred) |
| 0xC0C | BluetoothServiceActivationSwitch | **Method** | `MOST-Request: '...'=0x%X, Session…` (SessionHandle → StartResult) |
| 0xC10 | RemNoOfPinEntries | **Notification** | reason NOTIFICATION(0x11), read-only status |
| 0xC11 | BTDConnectAs | **Method** | `MOST-Request: 'BTDConnectAs': address, whichService…` |
| 0xC12 | BTDDisconnectAs | **Method** | `MOST-Request: 'BTDDisconnectAs'…` + START |
| 0xC13 | BTDCustomerSelection | **Method** | `MOST-Request: '…BTDCustomerSelection'=0x%X, Session…` |

**Caveat:** reason compares were read from a bounded window per handler; the `MOST-*` strings are
the primary evidence. Payload byte layouts per FktID are the remaining follow-up (the handlers
pull params via framework `CHBFunctionProperty` accessors at member offsets, not inline parsing).

---

## 0x54 / 0xC11 BTDConnectAs — payload layout (2026-12-26, proven unless noted)

Handler 0x0813b638. This is an **acknowledged method** (SessionHandle protocol): the handler
processes the invocation on **reason 9 = STARTRESACK** (`cmp/eq #9, event[0]` @0x813b6aa;
any other reason → `'process_BTDConnectAs': unhandled reason 0x%X!`). Same pattern for
BTDDisconnectAs (0xC12) and BTDCustomerSelection (0xC13); the non-session methods (BTInquiry
0x220, RemoveTrustedDevice 0x223) instead use reason 8 START RESULT / 7 ABORT.

**Logical parameters** (from the handler's `MOST-Request: 'BTDConnectAs': with address = '%s',
whichService = 0x%X, SessionHandle Hi:0x%X, SessionHandle Lo:0x%X` trace):

| Field | Type / size | Evidence |
|---|---|---|
| **BD_ADDR** | 6-byte Bluetooth address | formatter string `"FF:FF:FF:FF:FF:FF"` (0x89cdfe0); 6-byte comparator 0x80b9998 using the 17-char `+17` string field |
| **whichService** | 1-byte enum (proven values 1–4; width inferred) | jump table @0x8125730: **1=HFP primary, 2=HFP secondary, 3=A2DP, 4=DUN/PAN**; `cmp/hi #3` on `svc-1` ⇒ 0/>4 invalid |
| **SessionHandle** | 64-bit, two 32-bit words (Hi `event[20]`, Lo `event[24]`) | masked `0xFFFF` only for the trace; caller-assigned, echoed in the ACK |

**Wire order (request, head-unit → Combox):** MOST telegram `FBlock=0x54, Fkt=0xC11,
OpType=StartResultAck`, data = `BD_ADDR[6] ‖ whichService[1]`; the SessionHandle belongs to the
acknowledged-method framing (framework-managed), not the user data body. *(Byte order of the
6-byte address on the wire = MSB-first BD_ADDR per BMW MOST convention — inferred, confirm by
capture.)*

**Response / ACK (Combox → head-unit), proven from strings:**
- `SendMostAckForBTDConnectAs` → ACK carries **address (6) + errorcode (0x%X)**, SessionHandle
  echoed (`MOST-Response: 'BTDConnectAs': send ACK via MOST (for address '%s'): error = 0x%X
  (SessionHandle: Lo:0x%X, Hi:0x%X)`).
- Later async status `Response for 'BTDConnectAs': errorcode, address, service, ConnectionStatus,
  instance, device`.

**Error/precondition paths (proven strings, numeric codes not yet decoded):** address not in
device list ("given address invalid, not listed in devicelist"); requested profile **not enabled
via coding**; profile not supported; already connected (ACK 'ok'); job already in execution/
requested; a BTDDisconnectAs/RemoveDevice already ongoing → request blocked.

**Follow-up:** decode the numeric errorcode enum; confirm whichService wire width (1 B) and the
6-byte address byte order from a live `:7331` capture of a real connect.

---

## 0xC11 BTDConnectAs — errorcode (2026-12-26)

**Finding (proven): the BTDConnectAs MOST errorcode is numeric, not symbolic.** BMW_APPL has
**no compiled name table** for it. In the `ConnectionTable`/`RequestTable 'Connect'` setters the
value is computed (e.g. `exts.w r8,r6` with `r8 = [entry]-1` @0x8130558) and passed straight to
the `errorcode = 0x%X` logs and to `SendMostAckForBTDConnectAs`. (The repeated `mov #88`/`0x58`
in those functions are a struct member offset, not the code.) There are **two** values surfaced:
an internal `errorcode` / `internal error` and a separate **`GapErrorCode`** from the BT GAP/SDP
layer (`SendMostAckFor…: internal error = 0x%X, GapErrorCode = 0x%X`).

**What is fully decodable — the error conditions (proven from strings).** For crafting/interpreting
a connect these matter more than the raw numbers:

| Condition | ACK to head-unit |
|---|---|
| entry successfully added to RequestTable 'Connect' | proceeds (async result later) |
| address invalid — not listed in devicelist (not paired) | error |
| requested profile **not enabled via coding** | error |
| requested profile not supported | error |
| wrong parameter | error |
| not allowed | error |
| already connected to the requested device | **ACK 'ok'** (treated as success) |
| already connected in another instance | error |
| job already in execution (internal / via MOST) | error / flagged |
| job already requested (internal / via MOST) | error / listed |
| a BTDDisconnectAs or RemoveDevice is ongoing | request blocked |
| other (unexpected) | error |

**Adjacent error enums that ARE symbolic (for reference, not ConnectAs):**
- Internal BT job-result enum (compound log strings, names proven, values not tabulated):
  `RESULT_OK`, `RESULT_NOP`, `RESULT_DATA_OK`, `RESULT_DATA_INVALID`, `RESULT_DSI_IMPORT`,
  `RESULT_REQUEST_BUSY`, `RESULT_REQUEST_ERROR` (`CTelephoneMostDeviceCtrl::processEventBT`).
- **DUMM/NGTP** data-messaging error enum — a real symbolic table @0x8b689a4 (index order):
  `NO_ERROR`, `GENERAL_ERROR`, `UNDEFINED_APPCODE`, `QUEUE_ALREADY_EXISTS`, `APPCODE_NOT_IN_BCL`,
  `NO_BEARER_AVAILABLE`, `QUEUE_NOT_EXISTENT`, `QUEUE_DELETION_IN_PROGRESS`,
  `REQUESTING_TRANSMISSION_MODULE_FAILED`, `SENDING_MESSAGE_FAILED`, `BEARER_ACCESS_DENIED`,
  `NETWORK_NOT_AVAILABLE`, `TRANSMISSION_MODULE_INOPERABLE` (belongs to FBlock 0xDD, not 0x54).

**To get the numeric ConnectAs codes:** they must be read from a live `:7331` capture of real
connect attempts (success = 0, plus the failure cases above), or traced through the
connection-manager return values — the dump alone does not symbolize them.
