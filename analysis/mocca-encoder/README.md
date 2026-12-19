# analysis/mocca-encoder/ — encoder-by-inversion artifact set (T10, local only)

Material **derived from the unit's firmware** — do not commit (same class as `private/dumps/`).
No VIN, no credentials, no key material. Basis of `docs/MOCCA-ENCODER.md`.

Carve used: `analysis/cicroot/CicHighEceUsaRoot.elf`, 4,946,792 B,
sha256 `a3eb30d3d5b8c6e646fb9c0629e0aae15cf89a488fe864e5be8245d1360c7d4a` (**re-verified**).

## Regenerate everything

```sh
sh analysis/mocca-encoder/gen.sh
```

Requires python3, the `sh4qnx` docker container with
`/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump`, and the carve above
(itself reproducible with `python3 analysis/cicroot/carve.py`, which reads only
`private/dumps/flash-20261215/fs0p2.img`).

## Tools

| file | what |
|---|---|
| `dis.py` | `dis.py <addr> [len]` — annotated SH-4 disassembly. Same output as `cicroot/d.py` but **race-free**: it uses a unique temp file per run, so parallel invocations cannot corrupt each other (the shared `/tmp/cr_slice.bin` in `cicroot/d.py` does). |
| `strings.py` | `strings.py [substr]` — printable strings with vaddrs. |
| `table.py` | dumps the sorted `{name, transferFn, classId}` event-class table at `0x83a7cec`. |

## Evidence files → the claim each supports

| file | range | claim in `docs/MOCCA-ENCODER.md` |
|---|---|---|
| `e01_header_transfer.txt` | `0x8064040` | the 16-byte base header is transferred as one block: `stream->vtable[5](obj+40, 16)` |
| `e02_service_req_classfn.txt` | `0x8061bd0` | `CHBServiceRequestEvent` transfers **only** those 16 bytes |
| `e03a_mvdc_classfn.txt`, `e03b_mvdc_body.txt` | `0x805111c`, `0x80514c8` | `CHBMOSTDeviceRequestEvent` likewise transfers only 16 bytes |
| `e04_variant_accessor.txt` | `0x80536f4` | element `i` of a container = `*(container+8) + (i<<4)`; bound `0x3d4` |
| `e05_variant_cmp.txt` | `0x8062d98` | a variant is 4 words; compare order word0 → word1 (`-1` = absent) → tail |
| `e06_send_doorbell.txt` | `0x806bb4a` | name→entry binary search; `msg[2] = entry->classId`; writer built; class fn called with the writer |
| `e07_writer_write.txt` | `0x808ac88` | `write()` = `vtable[5]` of the writer — the mirror image of `read()` `0x808a9c8` |
| `e08a…d_field_*.txt` | `0x805244a`, `0x80528ea`, `0x806e558`, `0x8073b78` | the field primitives: 4 B, 2 B, length-prefixed string, count+bytes |
| `e09_derived_field_order.txt` | `0x8105dfc` | a derived class transfers its fields **in call order** = ascending byte offset |
| `e10_arg_tag_getter.txt` | `0x8053bd0` | in-memory arguments are addressed by tag `0xC0000000+i`, `i` bounded to 0..8 |
| `e11_arg_slot_table.txt` | `0x8053f10` | one vtable slot per tag, each `(object field offset, tag)` |
| `e12a/b_stub_*.txt` | `0x82632e8`, `0x8263460` | the `CHBMOSTDeviceStub` dispatch: `processEvent` asserts the type, dispatch switches on `*(evt+44)` |
| `e13a/b_impl_buildvc_*.txt` | `0x81bf7f8`, `0x81bf710` | `buildVideoConnection` adapter + body: `u8 source`, `u8 sink`, session hard-coded `-1,-1` |
| `e14_receiver.txt` | `0x806c030` | receive path: `fns[msg[2]](&stream, pageBase, chid)`; reply; release |
| `e15_pool_xrefs.txt` | — | every literal-pool load site of the addresses quoted above |
| `e16_class_table.tsv` | `0x83a7cec` | the 78 static event classes, their transfer functions and class ids |
