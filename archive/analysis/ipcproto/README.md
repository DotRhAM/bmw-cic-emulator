# analysis/ipcproto/ — T13 evidence: `CHBIpcProtocol` / `CGIpcProtocol`, and the peer channel

Material **derived from the unit's firmware**. Local only — same handling class as `private/dumps/`
(`analysis/README.md`, `CLAUDE.md` §7). No VIN, no credentials, no key material.
Basis of `docs/IPC-PROTOCOL.md` (campaign target **T13**).

Input: `analysis/cicroot/CicHighEceUsaRoot.elf` (sha256 `a3eb30d3…c7d4a`) only. Nothing else was read.

## Regenerate

    sh analysis/ipcproto/gen.sh          # writes every .txt in this directory

`gen.sh` calls `../cicroot/d.py` (annotated disassembly) and `../cicroot/pv.py` (literal-pool /
call-site finder), both of which shell out to the `sh4qnx` container described in
`analysis/cicroot/README.md`. No file here is hand-edited.

| file | address range | what it proves |
|---|---|---|
| `t13_class_table.txt` | `0x8396988` | the class/method name table: project id, `init`, `transmitTelegram`, `startThread`, `receiveThread`, `transmitThread`, class name, and the zeroed per-method global slots `0x84f09d4…0x84f0a24` |
| `t13_protocol_init.txt` | `0x839603c` | `CHBIpcProtocol::init`: `sprintf("%s%u")`, open, fd → `this+4`, listener → `this+60`, rx thread → `+16`, tx thread → `+20` |
| `t13_ipcd_init.txt` | `0x8380608` | `IPCD::init`: opens `/dev/ipc/ioc/ch3`, then calls `CHBIpcProtocol::init` |
| `t13_ipcd_call.txt` | `0x8380688` | the only call into `init`, with `r5 = 4` (the channel number) |
| `t13_devname_getter.txt` | `0x82306c0` | the 3-instruction function that returns `/dev/ipc/ioc/ch` (`0x845113c`) |
| `t13_receive_thread.txt` | `0x8396144` | frame read, sequence byte at `buf[0]`, frame-count check, retries, listener callbacks |
| `t13_receive_magic.txt` | `0x83961e2` | `cmp/eq #-6` / `cmp/eq #-34` = the `0xFA 0xDE` marker test |
| `t13_transmit_telegram.txt` | `0x8395e50` | frame build (counter byte at `buf[0]`), write wrapper, `EINTR` retry, `strerror` log |
| `t13_transmit_thread.txt` | `0x83965a0` | tx loop, the `0x8395c78(fd,0)` gate, "waiting for external clients (THREAD TERMINATED)" |
| `t13_destructor.txt` | `0x839638c` | `~CHBIpcProtocol()`: "Stop Rx Thread"/"Stop Tx Thread" + `pthread_abort` |
| `t13_shmcloexec.txt` | `0x808cc68` | `fcntl(fd, F_GETFD)` then `fcntl(fd, F_SETFD, flags & ~1)` — the MoCCA shm fd is made **inheritable** |
| `t13_refs.txt` | `pv.py` | `init` has **one** caller; `0x807b1d8` (transfer-area ctor) has **one** caller; all three `mmap` sites sit inside that ctor |

## Scratch

`$TMPDIR/opencode/ipcproto/`. No writes outside this directory and that scratch.
