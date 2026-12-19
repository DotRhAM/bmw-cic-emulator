# analysis/mocca/ — T7 transfer-area evidence (local only)

Derived from the unit's firmware. **Do not commit** (same class as `private/dumps/`, `CLAUDE.md` §7).
No VIN, no credentials, no key material. Basis of `docs/MOCCA-TRANSFER.md`.

Every file here is a plain annotated disassembly produced by `analysis/cicroot/d.py`, so nothing
here is hand-written. Regenerate all of it with:

```sh
analysis/mocca/gen.sh
```

`gen.sh` uses `analysis/cicroot/{d.py,elf.py}` and `analysis/cicroot/CicHighEceUsaRoot.elf`
(sha256 `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a`, 4,946,792 B).
`d.py` shells out to `sh-unknown-nto-qnx6.3.0-objdump` inside the `sh4qnx` docker container
(`/Users/isaacrivas10/Personal/bmw/third_party/downloads/qnx632-sdk` → `/sdk`). No network, no car.

| File | Range disassembled | What it shows |
|---|---|---|
| `t7_shm_open.txt` | `0x808cb40 +0x120` | `sprintf("/HarmanBecker.MoCCAV2.%d.%d")` → `shm_open(name,0x502,0700)`, `getpid`, the name counter |
| `t7_transfer_ctor.txt` | `0x807b1d8 +0x230` | size arithmetic, shared header field stores, 28-byte slot records, 6 `ChannelCreate(2)` per record |
| `t7_slot_lookup.txt` | `0x807af28 +0x40` | slot-record address = `base + 28*idx + 28` |
| `t7_mmap_wrapper.txt` | `0x807af5c +0x30` | `mmap(0, len, prot, MAP_SHARED, fd, off)` argument order |
| `t7_receiver.txt` | `0x806bec0 +0x2d0` | the live ingress: 12-byte doorbell, type 6/7, slot lookup, table dispatch, reply ordering |
| `t7_receiver_ctor.txt` | `0x806bf5c +0x70` | receiver object fields; `+24` = deserializer descriptor (3rd ctor arg) |
| `t7_event_ctor.txt` | `0x808a92c +0x60` | the event object: vtable, slot base, position, length, rcvid, channel |
| `t7_event_refill.txt` | `0x808aaec +0xa0` | `MsgReply(rcvid,1)`, `MsgReceive(chid,8)` discarding pulses, `pos += msg[1]` |
| `t7_cmd_send_1/2/3.txt` | `0x807b4fc`, `0x807b460`, `0x807b5bc` | the three 8-byte `{cmd,value}` senders, `ConnectAttach(...,0x40000000,1)` |
| `t7_reply_wait.txt` | `0x807b6ac +0x60` | wait for an 8-byte message of type 11 on a slot channel, return `msg[1]` |
| `t7_msgsend_wrapper.txt` / `t7_msgreceive_wrapper.txt` | `0x807822c`, `0x80781d8` | the EINTR-retrying `MsgSend`/`MsgReceive` wrappers (fd/chid taken from a **pointer**) |
| `t7_app_start.txt` | `0x805c608 +0xd8` | the **only** caller of the transfer-area ctor: application start, `MoCCAv2 version is D2_5_R10_1042` |
| `t7_receiver_factory.txt` | `0x805c3f0 +0x40` | receiver built from a `{transferArea, table}` pair |
| `t7_pulse_mssnal.txt` | `0x82b9dd0 +0x60` | a `MsgSendPulse` site — belongs to MSS-NAL, not to this protocol |
| `scan_tables.py` | — | the exhaustive `{u32 count; void** fns;}` scan of `.data` that denies a static deserializer table (`python3 analysis/mocca/scan_tables.py` → 2 control pairs, **0** qualifying) |

Bulk commands used for the exhaustive negative claims (one-liners, no file kept):

```sh
python3 analysis/cicroot/pv.py 0x84aaad4        # ~300 hits -> 0x84aaad4 is a wide global, not a table
python3 analysis/cicroot/pv.py 0x80475d8        # shm_open: exactly one loading site (0x808cc22)
```
