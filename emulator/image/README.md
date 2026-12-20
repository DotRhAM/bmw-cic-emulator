# emulator/image -- clean-room QNX 6.3 IFS builder (SH-4, little endian) and the boot-image build scripts

`mkifs.py` builds a QNX 6.3 *startup header + startup + imagefs* image from a JSON spec.  It is written
from the public format (`sys/startup.h`, `sys/image.h`) and checked against the car's real image.
It does not use, wrap, or interact with the SDK's `mkifs` or any licence machinery.
`ifsinfo.py` parses/dumps images, decompresses the car's LZO image (pure Python) and extracts a spec.

    python3 -I mkifs.py  spec.json out.bin [-v]
    python3 -I ifsinfo.py image                    # dump headers, dirents, script, checksums
    python3 -I ifsinfo.py car.img --decompress u   # LZO car image -> uncompressed image
    python3 -I ifsinfo.py u --extract DIR          # DIR/spec.json, startup.raw, files/
    sh test_roundtrip.sh                           # the proof (reads private/dumps/ read-only; scratch in $TMPDIR)

Load: `-device loader,file=out.bin,addr=<image_paddr>,force-raw=on -device loader,addr=<startup_vaddr>,cpu-num=0`
(image_paddr = 0x08010000, startup_vaddr = ELF entry; both printed by `-v`).

Image build scripts (each writes its spec to `var/images/specs/` and the image to `var/images/`; `emulator/build-all.sh` builds every
guest binary, then all of these): `mkimg-unit.sh [PROFILE]` (cic.ifs, the default image: the stock car), `mkimg-unit.sh --apps`
(cic-apps.ifs: the same plus the platform shim underneath the unit's EFS_RO flash, for `cic run --enable-apps`; the platform's HDD
files, the apps and sshd come at boot from a payload disk, `emulator/cic/features/apps.py`), `mkimg-shadow.sh` (cic-shadow.ifs, shadow
mode), `mkimg-plain.sh` (cic-plain.ifs: the HMI alone, no unit stack and no features).  They all go through `mk-cic-spec.py --coding DIR --extra DST=SRC,...`:
`base/cic.json` (the car's HMI stack, our fakes and display driver) + the coding generated from the profile's coding input
(`common.sh` `mkcoding`: `firmware/profiles/<profile>/coding.args` + `profile.json` coding.set, via `firmware/tools/mkcoding_v.py`) + the ONE
guest boot script `guest/boot/cic.sh` + the extras of the image.  `cic image build [all|unit|apps|shadow|plain]` wraps these scripts (`all` = `emulator/build-all.sh`).  `cic run` picks the features at boot with environment variables
(`CIC_UNIT`, `CIC_APPS`; see the header of `cic.sh`), so every image carries the same script.  Inputs: tracked sources, `private/`,
`third_party/`, `firmware/local/` (the AA images also need `firmware/tools/extract_aa_carfs.py` once), and `emulator/emu.env` for the
unit image's emulator-only login.  A spec's `src`, `elf` and `raw` may contain `${NAME}`, expanded by `mkifs.py` to `emulator/paths.py` NAME
(for example `${CARFS}`, `${GUEST_FAKES}`).

## Layout (all proven from the car image unless marked)
- file offset 0: `struct startup_header` (0x100 bytes, `info[48]` carried verbatim), then startup bytes
  (VA = image_vaddr + file offset), then 4-byte startup trailer = `-sum32(header+startup)`, then the imagefs.
  startup_size = 0x100 + body + 4; imagefs header VA = image_vaddr + startup_size.
- imagefs: 88-byte header + mountpoint (NUL, pad to 4) -> `dir_offset`; dirents (each padded to 4, size-prefixed);
  4 zero bytes terminate the list (`hdr_dir_size` includes them); file data follows **in dirent order**; offsets are
  from the imagefs header; last file padded to 4; 4-byte trailer = `-sum32(everything before it)`; `image_size` includes it.
  Only explicit dirs get dirents (implicit parents are not emitted).  Symlink dirent: `sym_offset` = len(path)+1,
  `sym_size` = len(target) (no NUL counted, one NUL stored), total padded to 4.
- ino high bits: 0x80000000 processed ELF, 0x40000000 run-once, 0x20000000 bootstrap.  Every processed-ELF file
  starts on a 4 KiB boundary of its *memory* address; other files are packed unaligned.  boot_ino[] = bootstrap inos.
- Script file = array of `script_cmd` (size_lo,size_hi,type,spare ...) ended by a size-0 header.  external:
  `cpu,flags,ext[2],policy,priority,argc,envc` then `path\0 argv[0..argc)\0 env\0` (argv[0] is separate from path).
  waitfor/reopen: 16-bit checks + path.  display_msg: string.  procmgr_symlink: `src\0dest\0`.
  (`extsched_aps` encoding follows image.h but is untested.)
- Bootstrap (procnto) is placed so each PT_LOAD satisfies `p_vaddr == file_vaddr + p_offset` (execute-in-place);
  the builder pads up to that address and errors on overlap or if the PT_LOADs disagree.

## Spec (JSON; ints may be "0x.." strings; `mode` may be perms only or full st_mode)
```
image_vaddr 0x88010000   paddr_bias -0x80000000 (paddr = vaddr + bias)   machine 42   flags1 1 (VIRTUAL; no compression)
ram_size / ram_paddr / info[] (optional; default ram_size = startup_size + imagefs_size)
startup:  {"elf": "startup.elf"}                      # final-linked ET_EXEC; entry = e_entry; boot_args = symbol
          {"raw": "startup.raw", "entry": .., "bootargs_addr": ..}   # pre-flattened bytes (VA = image_vaddr+0x100+i)
bootargs: {"argv": ["startup-x","-v"], "env": [], "shdr_addr": image_vaddr}
mountpoint "/", ifs_flags 4 (INO_BITS)
entries: ordered list (= dirent order = data order) of
   {"type":"dir","path":..}  {"type":"symlink","path":..,"target":..}  {"type":"device","kind":"chr","dev":..,"rdev":..}
   {"type":"file","path":..,"src":"host/file" | "data_hex" | "data_text", "mode","uid","gid","mtime","ino",
    "bootstrap":true,"args":[..],"env":[..],"processed":true,"align":N,"pad_size_to":N,"script":true}
 or the convenience form: "dirs":[], "links":[], "bootstrap":[], "script":[cmds], "files":[] (emitted in that order,
 root dir first, script at proc/boot/.script).
script: [{"type":"external","path":..,"argv":[..],"env":[..],"flags":["session","background","sched_set"]|int,
          "policy":"rr","priority":12,"cpu":0}, {"type":"reopen|waitfor","path":..,"checks":50},
         {"type":"display_msg","msg":".."}, {"type":"procmgr_symlink","src":..,"dest":..}]
```
Auto-assigned inos are sequential (the car's numbering is not reproduced; give `ino` for exactness).

## Startup link rule
Link our startup with the SDK linker (no licence): `sh-unknown-nto-qnx6.3.0-ld -Ttext=<image_vaddr+0x100> -e _start`
(e.g. `-Ttext=0x88010100` for image_vaddr 0x88010000).  Proven from the car: startup byte at image offset X has VA
image_vaddr+X, code starts right after the 0x100 header, header VA == bootargs `shdr_addr` == image_vaddr.  With this
link the first PT_LOAD spans from image_vaddr (ELF headers, dropped) and the builder flattens the rest (bss stored as
zeros, like the car).  `emulator/guest/startup/build/startup-qemu-r2d` is `ld -r` output; link it as above first (test stage 6).

## bootargs_entry (proven from the car at VA 0x8801c030)
`{u8 size_lo, u8 size_hi, i8 argc, i8 envc, u32 shdr_addr, args...}` size = align4(8 + strings), strings = argv then env,
each NUL-terminated.  Car: `2c 00 04 00 | 00 00 01 88 | "startup-sh7785\0-v\0-n84M\0-Nl6target\0"`; shdr_addr = image_vaddr.
Location = libstartup symbol `boot_args` (16-byte slot below `stack_end`; the blob overwrites the low end of the
startup stack: car boot_args+0x10+0xc00 == initial sp 0x8801cc40).  Keep it under ~256 bytes.  Per-bootstrap
(procnto) entries: the car has none; our `args`/`env` on a bootstrap file emit an entry with shdr_addr = file VA -- **untested**.

## Proof results (test_roundtrip.sh)
1. Pure-Python LZO decode of `fs0p2.img` reproduces the previously extracted imagefs byte-for-byte; both checksums verify.
   Header changes vs the compressed car image (exactly these 3 ranges): flags1 0x09->0x01, stored_size 0x4a3904->
   0xa77f60, startup trailer cksum recomputed (it covers the header).  imagefs untouched.
2. `--extract` (135 dirents; implicit dirs are not entries) -> `mkifs.py` (bootargs scrubbed first so the
   builder regenerates them) gives a 10,977,120-byte image identical to the reference **except 4 padding bytes and the
   trailer checksum**: imagefs+0x5b (mountpoint pad, car 0x8d) and imagefs+0x75..0x77 (root dirent path pad, car 2d 57 6c) hold
   uninitialised bytes in the car's image (mkifs emitted stack garbage); we write zeros.  The 3 checksum bytes differ only
   because of those (inferred cause; proven consequence: copying the 4 bytes + recomputing the checksum gives byte-identical,
   and zeroing them on the car side gives byte-identical).  Dirent order, offsets, alignment, script encoding,
   bootstrap placement, boot_ino, startup region, header: all exact.
3. Negative tests: bootstrap overlap and compressed flags are rejected.  Stage 6 links our own startup, builds via the ELF path.

## Not covered / untested
No compression; no big-endian; no extended attributes; no chain/multiple imagefs; ELF "processing" (what mkifs does to
executables) is not reproduced -- files are copied verbatim, so our own ELFs are unprocessed (loader copies them; XIP only
for bootstrap files, which must already be prelinked).  A QEMU boot of an image from this builder has not been verified here.
