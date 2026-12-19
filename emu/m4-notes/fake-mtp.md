# fake-mtp v0 (2026-12-18)

Files: `emulator/guest/fakes/mtp/{fake-mtp.c,mtp-client.c,build.sh}`, `emu/ifs/m4mtp.json`, `emu/run/m4mtp-run.py`.
Spec: `mtp-protocol.md` section 6. Build: `emulator/guest/fakes/mtp/build.sh`; image: `python3 -I emulator/image/mkifs.py m4mtp.json out/m4mtp.ifs`;
run: `python3 emu/run/m4mtp-run.py -n 3` (entry point read via `ifsentry.py`).

## Design
- Per name: `dispatch_create` + `name_attach(dpp, "mtp00-in"/"-out", 0)` + `dispatch_block` loop, one thread per channel.
  Messages are classified before dispatch: pulses and `_IO_BASE.._IO_MAX` messages (incl. `_IO_CONNECT` from `name_open`) go to
  `dispatch_handler` (the resmgr layer answers them); telegrams (BE16 length == message size) and the 4-byte poll are handled directly.
  Malformed upstream messages get `MsgReply(-1, int32 0)`. Messages larger than the context buffer are fetched with `MsgRead`.
- `in`: reply status 0 + LE int32 = length. `out`: long-poll; reply = next queued telegram, else `00 04 05 00` after `-H` ms
  (100..4000, default 2000). If `MsgReply` fails the telegram is re-queued at the front.
- Options `-q file` (hex lines), `-H ms`, `-l file`, `-n port`, `-v`. SIGUSR1 = counters, SIGTERM/SIGINT = counters + exit.
- Log: `MTP <in|out> len= type= sub= hex=... <decoded> t=ms`; other lines `MTP info|err|cfg|stat`. `in` = HmiMain->fake.

## Evidence (CLAUDE.md section 8)
- **proven (own client, QEMU, 3/3 runs plus 1 earlier)**: both names attach under procnto 6.3.2 in QEMU; `name_open` from a second
  process succeeds against the dispatch-based server (so the resmgr layer's `_IO_CONNECT` handling is sufficient; no manual EOK needed);
  upstream replies (status 0, LE int32 == length) accepted by a HmiMain-style length check; the 4 default telegrams arrive in order via the
  long-poll; 7 heartbeat requests / 7 `00 04 05 01` responses in ~15 s; no errors; `m1-loop.py 2` still passes.
- **untested (everything about real HmiMain)**: that HmiMain's `name_open` token order matches (out/in), that it accepts these downstream
  telegrams, that `Registration complete`/state 7 follows, the real startup catalogue, 5 s timeout behaviour with a real poller,
  large (>64 KiB buffer) and concurrent upstream senders, pulse handling under client death (code path exists, not exercised).
- The client is written from the same spec as the server, so shared misreadings of the protocol would not be caught. Not tested here:
  `-q`, `-l`, `-H` other than default, `-v`, `-n`.
