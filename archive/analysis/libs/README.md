# analysis/libs/ — symbol and disassembly artefacts for campaign target T3

Basis of `docs/FRAMEWORK-LIB-ROLES.md`. Derived from the unit's shipped libraries; same class as
`private/dumps/` (third-party BMW/Harman/QNX code). **Do not commit this folder.** Offline only.

All inputs are in `private/dumps/lib-20261215/` (read-only):
`lib/dll/libAppFramework.A.so`, `lib/dll/libCoreFramework.A.so`, `lib/dll/libbmwqkcp.so.1`,
`lib/dll/libhmibidi.so`, `lib/dll/libhiddi.so.1`, `lib/dll/libfont.so.1`, `lib/dll/libcpp.so.4`,
`lib/libecpp-ne.so.4`, `lib/libdspipc.so`.

The libraries are `ET_DYN` **with section headers stripped** (`e_shnum = 0`), so `readelf -s` / `nm -D`
cannot be used. Everything is walked out of `PT_DYNAMIC`.

## Files

| File | What | How to regenerate (from the repo root) |
|---|---|---|
| `lib*.syms.txt` (9 files) | full dynamic symbol table of each subject, one per line: `addr kind binding name` | `python3 probes/elf_exports.py private/dumps/lib-20261215/lib/dll/libAppFramework.A.so > analysis/libs/libAppFramework.A.so.syms.txt` (repeat per file; `libecpp-ne.so.4` lives under `lib/`, not `lib/dll/`) |
| `libAppFramework.A.so.jmprel.txt` | 222 PLT entries: index, stub address, GOT slot, symbol. Stub address = `0x7a16 + i*0x1c` | `python3 -` … see the loop in this README's "regenerate all" below |
| `libAppFramework.A.so.relocs.txt` | `DT_RELA` dump with each relocation's symbol — this is how the vtable layouts (`_ZTVN3bmw19IPluginAppConnectorE` @`0x1063c`, `PluginApp` @`0x1059c`) were read | `python3 analysis/libs/dump_relocs.py private/dumps/lib-20261215/lib/dll/libAppFramework.A.so` |
| `libAppFramework.A.so.dis` | raw SH-4 disassembly of the whole 69,632 B object (`-b binary -m sh4 --adjust-vma=0`), 31,524 lines | `docker exec sh4qnx sh -c "/opt/QNXsdk/host/linux/x86/usr/bin/sh-unknown-nto-qnx6.3.0-objdump -D -b binary -m sh4 --adjust-vma=0 /tmp/AppFw.so"` after `docker cp private/dumps/lib-20261215/lib/dll/libAppFramework.A.so sh4qnx:/tmp/AppFw.so` |
| `libAppFramework.A.so.connector_slots.txt` | every site where `PluginApp` dispatches into the `IPluginAppConnector` vtable, with the byte offset it calls | `python3 analysis/libs/scan_connector_slots.py private/dumps/lib-20261215/lib/dll/libAppFramework.A.so analysis/libs/libAppFramework.A.so.syms.txt` |
| `dump_relocs.py` | helper used for the RELA dump | — |
| `scan_connector_slots.py` | pattern scanner behind §4.1 of the doc | — |

## Regenerate all

```sh
cd /Users/isaacrivas10/Personal/bmw
for f in lib/dll/libAppFramework.A.so lib/dll/libCoreFramework.A.so lib/dll/libbmwqkcp.so.1 \
         lib/dll/libhmibidi.so lib/dll/libhiddi.so.1 lib/dll/libfont.so.1 lib/dll/libcpp.so.4 \
         lib/libecpp-ne.so.4 lib/libdspipc.so ; do
  python3 probes/elf_exports.py "private/dumps/lib-20261215/$f" \
    > "analysis/libs/$(basename $f).syms.txt"
done
python3 analysis/libs/dump_relocs.py private/dumps/lib-20261215/lib/dll/libAppFramework.A.so \
  > analysis/libs/libAppFramework.A.so.relocs.txt
python3 analysis/libs/scan_connector_slots.py private/dumps/lib-20261215/lib/dll/libAppFramework.A.so \
  analysis/libs/libAppFramework.A.so.syms.txt \
  > analysis/libs/libAppFramework.A.so.connector_slots.txt
```

`libAppFramework.A.so.jmprel.txt` and `.dis` are one-off; the header of `dump_relocs.py` shows the
`PT_DYNAMIC` walking that both use (`DT_JMPREL` = `0x6f2c`, `DT_PLTRELSZ` = 2664 = 222 × 12).

## Checks that the numbers are self-consistent

- `0x7a16 + 221 × 0x1c = 0x925e` — the last PLT stub ends immediately before `std::_Lockit`
  (`_ZNSt7_LockitC2Ev`) at `0x9260`, the lowest exported C++ symbol. Validates the
  "stub = base + index × 0x1c" model.
- AppFramework's `_ZTVN3bmw19IPluginAppConnectorE` @`0x1063c` is `0xa4` bytes wide
  (`[off_to_top][typeinfo][D1][D0]` + 37 pure-virtual slots); the next vtable,
  `_ZTVN3bmw7Variant16IObjectContainerE`, starts at `0x106e0`. `HmiMain`'s concrete
  `_ZTV24CLocalPluginAppConnector` @`0x9236c84` measures the same 39 words. Same interface, one
  implementation, and the implementation is not a library.
- `"pluginAppConnector"` sits at file offset `0xf29c` in `libAppFramework.A.so`, and the `PluginApp`
  constructor computes exactly that address GOT-relatively (`0x10858 − 0x15bc`, site `0x9fdc`).
