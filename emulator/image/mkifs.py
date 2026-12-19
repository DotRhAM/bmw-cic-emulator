#!/usr/bin/env python3
"""mkifs.py -- clean-room QNX 6.3 image-filesystem (IFS) builder for SH-4 (little endian).

Written from the public on-disk format (sys/startup.h, sys/image.h) and verified
byte-for-byte against the BMW CIC image (see README.md / test_roundtrip.sh).
It does NOT use or interact with the QNX SDK's mkifs / licence machinery.

Usage:   python3 -I mkifs.py SPEC.json OUT.bin [-v]

Python 3 stdlib only.  Spec format: see README.md.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import paths   # ${NAME} in a spec's src/elf/raw expands to paths.NAME

# ---------------------------------------------------------------- constants
STARTUP_HDR_SIGNATURE = 0x00FF7EEB
STARTUP_HDR_VERSION = 1
STARTUP_HDR_SIZE = 0x100
F1_VIRTUAL, F1_BIGENDIAN = 0x01, 0x02
F1_COMPRESS_MASK = 0x1C

IFS_INO_PROCESSED_ELF = 0x80000000
IFS_INO_RUNONCE_ELF = 0x40000000
IFS_INO_BOOTSTRAP_EXE = 0x20000000
IFS_INO_FLAGS = 0xE0000000
IMAGE_FLAGS_INO_BITS = 0x04
IMAGE_FLAGS_READONLY = 0x02
PAGE = 0x1000

S_IFMT, S_IFDIR, S_IFREG, S_IFLNK = 0o170000, 0o040000, 0o100000, 0o120000
S_IFCHR, S_IFBLK, S_IFIFO, S_IFNAM, S_IFSOCK = 0o020000, 0o060000, 0o010000, 0o050000, 0o140000

SCRIPT_FLAGS = {"extsched": 0x01, "session": 0x02, "sched_set": 0x04, "cpu_set": 0x08,
                "background": 0x20, "kdebug": 0x40}
SCRIPT_POLICY = {"nochange": 0, "fifo": 1, "rr": 2, "other": 3}
SCRIPT_TYPE = {"external": 0, "waitfor": 1, "reopen": 2, "display_msg": 3,
               "procmgr_symlink": 4, "extsched_aps": 5}

PT_LOAD, PF_X = 1, 1


class IfsError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def num(v, what="value"):
    """int, or string: '0x..' hex, leading-0 octal ('0755'/'0o755'), decimal; negative ok."""
    if isinstance(v, bool):
        raise IfsError("%s: bool not allowed" % what)
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        s = v.strip()
        neg = s.startswith("-")
        if neg:
            s = s[1:]
        if len(s) > 1 and s[0] == "0" and s[1].isdigit():
            r = int(s, 8)
        else:
            r = int(s, 0)
        return -r if neg else r
    raise IfsError("%s: cannot parse %r" % (what, v))


def al(n, a):
    return (n + a - 1) // a * a


def le32(v):
    return struct.pack("<I", v & 0xFFFFFFFF)


def cksum(buf):
    """QNX image checksum: negated sum of little-endian 32-bit words (len % 4 == 0)."""
    assert len(buf) % 4 == 0
    s = sum(struct.unpack("<%dI" % (len(buf) // 4), buf)) & 0xFFFFFFFF
    return (-s) & 0xFFFFFFFF


def mk_mode(n, typebits, default):
    """`mode` may be permission bits only (0o755) or a full st_mode including the type bits."""
    if "mode" not in n:
        return typebits | default
    m = num(n["mode"])
    if m & S_IFMT:
        if m & S_IFMT != typebits:
            raise IfsError("%s: mode %#o type bits do not match entry type" % (n["path"], m))
        return m
    return typebits | (m & 0o7777)


def cstr(s):
    return s.encode("utf-8") + b"\0"


# ---------------------------------------------------------------- ELF (ELF32 LE)
class Elf:
    def __init__(self, data, name="?"):
        self.data, self.name = data, name
        if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
            raise IfsError("%s: not an ELF32 little-endian file" % name)
        (self.e_type, self.e_machine, _v, self.entry, self.phoff, self.shoff, self.flags,
         _eh, self.phentsize, self.phnum, self.shentsize, self.shnum,
         self.shstrndx) = struct.unpack_from("<HHIIIIIHHHHHH", data, 16)
        self.phdrs = []
        for i in range(self.phnum):
            (p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags,
             p_align) = struct.unpack_from("<8I", data, self.phoff + self.phentsize * i)
            self.phdrs.append(dict(type=p_type, offset=p_offset, vaddr=p_vaddr, paddr=p_paddr,
                                   filesz=p_filesz, memsz=p_memsz, flags=p_flags, align=p_align))
        self.loads = [p for p in self.phdrs if p["type"] == PT_LOAD]

    def symbol(self, name):
        """Return (value, extent) of symbol `name` from .symtab, or None.  extent = st_size, or if that
        is 0, the distance to the next higher symbol address (upper bound for what may be written)."""
        if not self.shoff:
            return None
        secs = [struct.unpack_from("<10I", self.data, self.shoff + self.shentsize * i)
                for i in range(self.shnum)]
        for sh in secs:
            if sh[1] == 2:  # SHT_SYMTAB
                strsh = secs[sh[6]]
                found, vals = None, []
                for off in range(sh[4], sh[4] + sh[5], 16):
                    st_name, st_value, st_size, st_info, st_other, st_shndx = \
                        struct.unpack_from("<IIIBBH", self.data, off)
                    s0 = strsh[4] + st_name
                    s1 = self.data.index(b"\0", s0)
                    if st_shndx:
                        vals.append(st_value)
                    if self.data[s0:s1] == name.encode() and found is None:
                        found = (st_value, st_size)
                if found:
                    ext = found[1] or min([v for v in vals if v > found[0]] or [found[0]]) - found[0]
                    return found[0], ext or None
        return None


# ---------------------------------------------------------------- startup
def flatten_startup(elf, base):
    """Flatten ELF PT_LOADs into bytes whose index 0 is VA `base` (= image_vaddr + 0x100).
    Bytes below `base` may only be ELF header/phdrs (dropped); bss is stored as zeros
    (the car's startup also carries its bss inside startup_size)."""
    hdrlen = 52 + elf.phentsize * elf.phnum
    end = base
    for p in elf.loads:
        end = max(end, p["vaddr"] + p["memsz"])
    buf = bytearray(end - base)
    for p in elf.loads:
        if p["filesz"] == 0:
            continue
        seg = elf.data[p["offset"]:p["offset"] + p["filesz"]]
        va = p["vaddr"]
        if va < base:
            cut = base - va
            if p["offset"] != 0:
                raise IfsError("startup: PT_LOAD at %#x starts below image_vaddr+0x100 (%#x); link the "
                               "startup with -Ttext=image_vaddr+0x100" % (va, base))
            seg, va = seg[cut:], base
        buf[va - base:va - base + len(seg)] = seg
    return bytes(buf)


def encode_bootargs(entries):
    out = b""
    for e in entries:
        blob = b"".join(cstr(a) for a in e["argv"]) + b"".join(cstr(a) for a in e.get("env", []))
        size = al(8 + len(blob), 4)
        if size > 0xFFFF or len(e["argv"]) > 127 or len(e.get("env", [])) > 127:
            raise IfsError("bootargs entry too large")
        out += struct.pack("<BBbbI", size & 0xFF, size >> 8, len(e["argv"]), len(e.get("env", [])),
                           e["shdr_addr"] & 0xFFFFFFFF) + blob.ljust(size - 8, b"\0")
    return out


# ---------------------------------------------------------------- script
def encode_script(cmds):
    out = b""
    for c in cmds:
        t = c["type"]
        if t == "external":
            fl = c.get("flags", 0)
            if isinstance(fl, (list, tuple)):
                fl = sum(SCRIPT_FLAGS[x] for x in fl)
            pol = c.get("policy", 0)
            pol = SCRIPT_POLICY[pol] if isinstance(pol, str) else pol
            argv, env = c["argv"], c.get("env", [])
            ext = c.get("extsched", [0, 0])
            body = struct.pack("<BBBBBBBB", num(c.get("cpu", 0)), num(fl), ext[0], ext[1], pol,
                               num(c.get("priority", 0)), len(argv), len(env))
            body += cstr(c["path"]) + b"".join(cstr(a) for a in argv) + b"".join(cstr(e) for e in env)
        elif t in ("waitfor", "reopen"):
            n = num(c.get("checks", 50))
            body = struct.pack("<BB", n & 0xFF, n >> 8) + cstr(c["path"])
        elif t == "display_msg":
            body = cstr(c["msg"])
        elif t == "procmgr_symlink":
            body = cstr(c["src"]) + cstr(c["dest"])
        elif t == "extsched_aps":  # layout from sys/image.h; UNTESTED against a real image
            crit = num(c["critical"])
            body = struct.pack("<BBBBB", c["parent"], c["budget"], crit & 0xFF, crit >> 8,
                               c["id"]) + cstr(c["pname"])
        else:
            raise IfsError("script: unknown command type %r" % t)
        size = al(4 + len(body), 4)
        if size > 0xFFFF:
            raise IfsError("script command too large")
        out += struct.pack("<BBBB", size & 0xFF, size >> 8, SCRIPT_TYPE[t], c.get("spare", 0))
        out += body.ljust(size - 4, b"\0")
    return out + b"\0\0\0\0"  # size-0 terminator


# ---------------------------------------------------------------- imagefs
def build_imagefs(spec, base_dir, image_vaddr, startup_size, log):
    """Return (imagefs_bytes, info dict, bootstrap_file_vaddrs)."""
    ifs_vaddr = image_vaddr + startup_size
    mountpoint = spec.get("mountpoint", "/")
    ifs_flags = num(spec.get("ifs_flags", IMAGE_FLAGS_INO_BITS))

    entries = spec.get("entries")
    if entries is None:  # convenience form: root dir, dirs, links, bootstrap, script, files
        entries = [{"type": "dir", "path": ""}]
        entries += [dict(e, type="dir") for e in spec.get("dirs", [])]
        entries += [dict(e, type="symlink") for e in spec.get("links", [])]
        entries += [dict(e, type="file", bootstrap=True) for e in spec.get("bootstrap", [])]
        if "script" in spec:
            entries.append({"type": "file", "path": spec.get("script_path", "proc/boot/.script"),
                            "script": True, "mode": 0o100666})
        entries += [dict(e, type="file") for e in spec.get("files", [])]

    script_data = None
    if "script" in spec:
        script_data = encode_script(spec["script"])

    # ---- normalise entries
    norm, used_ino = [], set()
    for e in entries:
        n = dict(e)
        n["path"] = n["path"].lstrip("/")
        n["type"] = n["type"]
        for k in ("uid", "gid", "mtime"):
            n[k] = num(n.get(k, 0))
        n["ino_given"] = "ino" in n
        if n["ino_given"]:
            n["ino"] = num(n["ino"]) & 0xFFFFFFFF
            used_ino.add(n["ino"] & ~IFS_INO_FLAGS)
        norm.append(n)
    nxt = 1
    boot_list = []
    for n in norm:
        t = n["type"]
        if t == "file":
            if n.get("script"):
                n["data"] = script_data
                if script_data is None:
                    raise IfsError("entry marked script but spec has no 'script'")
            elif "data_hex" in n:
                n["data"] = bytes.fromhex(n["data_hex"])
            elif "data_text" in n:
                n["data"] = n["data_text"].encode()
            else:
                src = os.path.join(base_dir, paths.expand(n["src"]))
                with open(src, "rb") as fh:
                    n["data"] = fh.read()
            if n.get("pad_size_to"):
                n["data"] = n["data"].ljust(al(len(n["data"]), num(n["pad_size_to"])), b"\0")
            n["mode"] = mk_mode(n, S_IFREG, 0o555 if n.get("bootstrap") else 0o777)
        elif t == "dir":
            n["mode"] = mk_mode(n, S_IFDIR, 0o755)
        elif t == "symlink":
            n["mode"] = mk_mode(n, S_IFLNK, 0o777)
        elif t == "device":
            fmt = {"chr": S_IFCHR, "blk": S_IFBLK, "fifo": S_IFIFO, "nam": S_IFNAM,
                   "sock": S_IFSOCK}[n.get("kind", "chr")]
            n["mode"] = mk_mode(n, fmt, 0o666)
        else:
            raise IfsError("unknown entry type %r" % t)
        if not n["ino_given"]:
            while nxt in used_ino:
                nxt += 1
            n["ino"] = nxt
            used_ino.add(nxt)
            if n.get("bootstrap"):
                n["ino"] |= IFS_INO_BOOTSTRAP_EXE | IFS_INO_PROCESSED_ELF | IFS_INO_RUNONCE_ELF
            elif n.get("processed"):
                n["ino"] |= IFS_INO_PROCESSED_ELF
        if n.get("bootstrap"):
            boot_list.append(n)
    if len(boot_list) > 4:
        raise IfsError("at most 4 bootstrap executables (image_header.boot_ino[4])")

    # ---- directory entries
    dirents = []
    for n in norm:
        t = n["type"]
        attr = struct.pack("<HHIIIII", 0, 0, n["ino"], n["mode"], n["gid"], n["uid"], n["mtime"])
        path = cstr(n["path"])
        if t == "file":
            body = struct.pack("<II", 0, len(n["data"])) + path      # offset patched later
        elif t == "dir":
            body = path
        elif t == "symlink":
            tgt = n["target"].encode()
            body = struct.pack("<HH", len(path), len(tgt)) + path + tgt + b"\0"
        else:
            body = struct.pack("<II", num(n.get("dev", 0)), num(n.get("rdev", 0))) + path
        size = al(len(attr) + len(body), 4)
        d = bytearray((attr + body).ljust(size, b"\0"))
        struct.pack_into("<H", d, 0, size)
        dirents.append(d)

    hdr = 88 + len(cstr(mountpoint))
    dir_offset = al(hdr, 4)
    hdr_dir_size = dir_offset + sum(len(d) for d in dirents) + 4

    # ---- data layout (entries in listed order; offsets are from the imagefs header)
    cursor = hdr_dir_size
    boot_vaddrs = []
    for n, d in zip(norm, dirents):
        if n["type"] != "file":
            continue
        want_va = None
        if n.get("bootstrap") and n.get("xip", True):
            elf = Elf(n["data"], n["path"])
            if elf.e_type != 2:
                raise IfsError("%s: bootstrap file must be a prelinked ET_EXEC" % n["path"])
            starts = {p["vaddr"] - p["offset"] for p in elf.loads if p["filesz"]}
            if len(starts) != 1:
                raise IfsError("%s: PT_LOAD segments do not share one (p_vaddr - p_offset); "
                               "cannot execute-in-place (set \"xip\": false to copy instead)" % n["path"])
            want_va = starts.pop()
        elif n.get("processed") or (n["ino"] & IFS_INO_PROCESSED_ELF) or n.get("align"):
            a = num(n.get("align", PAGE))
            want_va = al(ifs_vaddr + cursor, a)
        if want_va is not None:
            off = want_va - ifs_vaddr
            if off < cursor:
                raise IfsError("%s: needs file start at %#x (image offset %#x) but layout is already "
                               "at %#x (overlap) -- move it earlier in 'entries' or enlarge the gap"
                               % (n["path"], want_va, off, cursor))
            if n.get("bootstrap"):
                boot_vaddrs.append(want_va)
            cursor = off
        elif n.get("bootstrap"):
            boot_vaddrs.append(ifs_vaddr + cursor)
        n["offset"] = cursor
        struct.pack_into("<I", d, 24, cursor)
        log("  %-48s off=%#9x size=%#8x ino=%#010x" % (n["path"] or "/", cursor, len(n["data"]), n["ino"]))
        cursor += len(n["data"])
    end = al(cursor, 4)
    image_size = end + 4

    # ---- assemble
    boot_ino = [n["ino"] for n in boot_list] + [0] * (4 - len(boot_list))
    script_ino = 0
    for n in norm:
        if n.get("script"):
            script_ino = n["ino"]
    head = bytearray(b"imagefs")
    head += struct.pack("<B", ifs_flags)
    head += struct.pack("<III4II", image_size, hdr_dir_size, dir_offset, *boot_ino, script_ino)
    head += struct.pack("<I", num(spec.get("chain_paddr", 0))) + b"\0" * 40
    head += struct.pack("<I", num(spec.get("mountflags", 0))) + cstr(mountpoint)
    head = bytes(head).ljust(dir_offset, b"\0")
    img = bytearray(image_size)
    img[:len(head)] = head
    p = dir_offset
    for d in dirents:
        img[p:p + len(d)] = d
        p += len(d)
    # (4 zero bytes: dirent terminator)
    for n in norm:
        if n["type"] == "file":
            img[n["offset"]:n["offset"] + len(n["data"])] = n["data"]
    struct.pack_into("<I", img, image_size - 4, cksum(bytes(img[:image_size - 4])))
    return bytes(img), dict(boot_vaddrs=boot_vaddrs, boot_list=boot_list, image_size=image_size,
                            hdr_dir_size=hdr_dir_size, ndirents=len(dirents)), boot_vaddrs


# ---------------------------------------------------------------- top level
def build(spec, base_dir, log=lambda s: None):
    image_vaddr = num(spec["image_vaddr"])
    delta = num(spec.get("paddr_bias", -0x80000000))   # paddr = vaddr + delta
    if delta > 0 and delta != 0x80000000:
        delta = -delta
    paddr_bias_hdr = (-delta) & 0xFFFFFFFF              # startup_header.paddr_bias
    image_paddr = (image_vaddr + delta) & 0xFFFFFFFF
    machine = num(spec.get("machine", 42))
    flags1 = num(spec.get("flags1", F1_VIRTUAL))
    if flags1 & F1_COMPRESS_MASK:
        raise IfsError("compression not supported (flags1 compress bits must be 0)")
    if flags1 & F1_BIGENDIAN:
        raise IfsError("big-endian images not supported")

    # ---- startup
    st = spec["startup"]
    code_base = image_vaddr + STARTUP_HDR_SIZE
    if "elf" in st:
        p = os.path.join(base_dir, paths.expand(st["elf"]))
        with open(p, "rb") as fh:
            elf = Elf(fh.read(), p)
        if elf.e_machine != 42:
            raise IfsError("startup ELF is not EM_SH")
        body = bytearray(flatten_startup(elf, code_base))
        entry = elf.entry
        ba = num(st["bootargs_addr"]) if "bootargs_addr" in st else None
        bsize = None
        if ba is None:
            sym = elf.symbol("boot_args")
            if sym is None:
                raise IfsError("startup ELF has no 'boot_args' symbol (and no startup.bootargs_addr)")
            ba, bsize = sym
            # In libstartup, boot_args is a 16-byte slot directly below `stack_end`; the args blob is
            # written over the lowest part of the (3 KiB) startup stack, which grows down from the top.
            # So the usable extent runs up to the `stack` symbol (car image: same layout, proven by
            # boot_args+0x10+0xc00 == initial sp).  Keep args small (< ~256 bytes) to leave stack room.
            stk = elf.symbol("stack")
            if stk and stk[0] > ba:
                bsize = min(stk[0] - ba, 0x100)
    else:
        with open(os.path.join(base_dir, paths.expand(st["raw"])), "rb") as fh:
            body = bytearray(fh.read())
        entry = num(st["entry"])
        ba = num(st["bootargs_addr"])
        bsize = None
    body += b"\0" * (al(len(body), 4) - len(body))
    startup_size = STARTUP_HDR_SIZE + len(body) + 4
    if entry < code_base or entry >= code_base + len(body):
        raise IfsError("startup entry %#x lies outside the startup image" % entry)

    ifs_vaddr = image_vaddr + startup_size
    img_log = log
    imagefs, info, boot_vaddrs = build_imagefs(spec, base_dir, image_vaddr, startup_size, img_log)

    # ---- bootargs (startup argv/env + optional per-bootstrap entries)
    sb = spec.get("bootargs", {})
    ents = []
    if "argv" in sb or "startup_argv" in sb:
        ents.append(dict(argv=sb.get("argv", sb.get("startup_argv")), env=sb.get("env", []),
                         shdr_addr=num(sb["shdr_addr"]) if "shdr_addr" in sb else image_vaddr))
    for n, va in zip(info["boot_list"], boot_vaddrs):
        if n.get("args") or n.get("env"):
            # shdr_addr for non-startup programs: UNTESTED (car has none) -- default: file start VA
            ents.append(dict(argv=n.get("args", []), env=n.get("env", []),
                             shdr_addr=num(n["shdr_addr"]) if "shdr_addr" in n else va))
    if ents:
        blob = encode_bootargs(ents) + b"\0\0\0\0"
        o = ba - code_base
        if o < 0 or o + len(blob) > len(body) or (bsize is not None and len(blob) > bsize):
            raise IfsError("bootargs (%d bytes) do not fit at %#x%s" %
                           (len(blob), ba, " (symbol size %d)" % bsize if bsize else ""))
        body[o:o + len(blob)] = blob

    # ---- startup header + trailer
    info_words = [num(x) for x in spec.get("info", [])]
    if len(info_words) > 48:
        raise IfsError("startup info[] has more than 48 words")
    info_words += [0] * (48 - len(info_words))
    ram_paddr = num(spec["ram_paddr"]) if "ram_paddr" in spec else image_paddr
    ram_size = num(spec["ram_size"]) if "ram_size" in spec else \
        startup_size + len(imagefs) + num(spec.get("ram_extra", 0))
    stored_size = startup_size + len(imagefs)
    hdr = struct.pack("<IHBBHHIIIIIIIIIHH3I48I", STARTUP_HDR_SIGNATURE, STARTUP_HDR_VERSION, flags1,
                      num(spec.get("flags2", 0)), STARTUP_HDR_SIZE, machine, entry, paddr_bias_hdr,
                      image_paddr, ram_paddr, ram_size, startup_size, stored_size, 0,
                      len(imagefs), 0, 0, 0, 0, 0, *info_words)
    assert len(hdr) == STARTUP_HDR_SIZE, len(hdr)
    pre = hdr + bytes(body)
    out = pre + le32(cksum(pre)) + imagefs
    log("startup: image_vaddr=%#x paddr=%#x entry=%#x startup_size=%#x bootargs@%#x imagefs@%#x size=%#x"
        % (image_vaddr, image_paddr, entry, startup_size, ba, ifs_vaddr, len(imagefs)))
    return out


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("-")]
    verbose = "-v" in argv
    if len(args) != 2:
        sys.stderr.write(__doc__)
        return 2
    spec_path, out_path = args
    with open(spec_path) as fh:
        spec = json.load(fh)
    try:
        data = build(spec, os.path.dirname(os.path.abspath(spec_path)),
                     (lambda s: sys.stderr.write(s + "\n")) if verbose else (lambda s: None))
    except (IfsError, KeyError, OSError) as e:
        sys.stderr.write("mkifs: error: %s: %s\n" % (type(e).__name__, e))
        return 1
    with open(out_path, "wb") as fh:
        fh.write(data)
    sys.stderr.write("mkifs: wrote %s (%d bytes)\n" % (out_path, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
