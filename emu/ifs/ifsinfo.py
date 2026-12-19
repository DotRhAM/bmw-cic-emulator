#!/usr/bin/env python3
"""ifsinfo.py -- parse / dump / unpack QNX 6.3 startup+imagefs images (SH, little endian).

  python3 -I ifsinfo.py IMAGE                    dump startup header, imagefs header, dirents, script, checksums
  python3 -I ifsinfo.py IMAGE --decompress OUT   write an uncompressed image (LZO chunks decoded here, in
                                                 pure Python; header flags1/stored_size/startup cksum adjusted)
  python3 -I ifsinfo.py IMAGE --extract DIR      unpack startup.raw, files/, script and write DIR/spec.json
                                                 (input for mkifs.py) -- IMAGE must be uncompressed

Python 3 stdlib only.  Read-only on IMAGE.
"""
import json
import os
import struct
import sys

S_IFMT = 0o170000
TYPES = {0o040000: "dir", 0o100000: "file", 0o120000: "symlink"}
SCRIPT_TYPES = {0: "external", 1: "waitfor", 2: "reopen", 3: "display_msg", 4: "procmgr_symlink",
                5: "extsched_aps"}


def al(n, a):
    return (n + a - 1) // a * a


def cksum(buf):
    assert len(buf) % 4 == 0
    return (-sum(struct.unpack("<%dI" % (len(buf) // 4), buf))) & 0xFFFFFFFF


# ---------------------------------------------------------------- LZO1X decompressor (QNX chunked)
def lzo1x_decompress(src):
    out = bytearray()
    ip = 0
    state = 0
    if src[0] > 17:
        t = src[0] - 17
        ip = 1
        out += src[ip:ip + t]
        ip += t
        state = t if t < 4 else 4
    while True:
        t = src[ip]
        ip += 1
        if t < 16:
            if state == 0:
                if t == 0:
                    while src[ip] == 0:
                        t += 255
                        ip += 1
                    t += 15 + src[ip]
                    ip += 1
                t += 3
                out += src[ip:ip + t]
                ip += t
                state = 4
                continue
            nxt = t & 3
            if state != 4:
                m = len(out) - 1 - (t >> 2) - (src[ip] << 2)
                ln = 2
            else:
                m = len(out) - 0x801 - (t >> 2) - (src[ip] << 2)
                ln = 3
            ip += 1
        elif t >= 64:
            nxt = t & 3
            m = len(out) - 1 - ((t >> 2) & 7) - (src[ip] << 3)
            ip += 1
            ln = (t >> 5) - 1 + 2
        elif t >= 32:
            t &= 31
            if t == 0:
                while src[ip] == 0:
                    t += 255
                    ip += 1
                t += 31 + src[ip]
                ip += 1
            v = src[ip] | src[ip + 1] << 8
            ip += 2
            m = len(out) - 1 - (v >> 2)
            nxt = v & 3
            ln = t + 2
        else:
            m = len(out) - ((t & 8) << 11)
            t &= 7
            if t == 0:
                while src[ip] == 0:
                    t += 255
                    ip += 1
                t += 7 + src[ip]
                ip += 1
            v = src[ip] | src[ip + 1] << 8
            ip += 2
            m -= v >> 2
            nxt = v & 3
            if m == len(out):
                return bytes(out)  # end-of-stream marker
            m -= 0x4000
            ln = t + 2
        if m < 0:
            raise ValueError("LZO: bad match offset")
        for _ in range(ln):
            out.append(out[m])
            m += 1
        state = nxt
        if nxt:
            out += src[ip:ip + nxt]
            ip += nxt


def decompress_qnx_lzo(raw, off, stored_end, out_size):
    """Chunks: u16 big-endian compressed length, then an LZO1X stream expanding to <= 64 KiB.
    Stops once `out_size` bytes are produced (the stored image then has 0-3 pad bytes + a 4-byte
    checksum of the compressed image)."""
    out = bytearray()
    p = off
    while p < stored_end and len(out) < out_size:
        n = struct.unpack_from(">H", raw, p)[0]
        out += lzo1x_decompress(raw[p + 2:p + 2 + n])
        p += 2 + n
    return bytes(out)


# ---------------------------------------------------------------- parsing
SH_FIELDS = ("signature version flags1 flags2 header_size machine startup_vaddr paddr_bias image_paddr "
             "ram_paddr ram_size startup_size stored_size imagefs_paddr imagefs_size preboot_size zero0").split()


def parse_startup_header(d):
    h = dict(zip(SH_FIELDS, struct.unpack_from("<IHBBHHIIIIIIIIIHH", d, 0)))
    h["zero"] = list(struct.unpack_from("<3I", d, 52))
    h["info"] = list(struct.unpack_from("<48I", d, 64))
    return h


def parse_script(s):
    cmds, p = [], 0
    while p + 4 <= len(s):
        size = s[p] | s[p + 1] << 8
        if size == 0:
            break
        t, spare = s[p + 2], s[p + 3]
        body = s[p + 4:p + size]
        c = {"type": SCRIPT_TYPES.get(t, "unknown%d" % t)}
        if spare:
            c["spare"] = spare
        if t == 0:
            cpu, fl, e0, e1, pol, pri, argc, envc = body[:8]
            strs = body[8:].split(b"\0")
            c.update(cpu=cpu, flags=fl, policy=pol, priority=pri)
            if (e0, e1) != (0, 0):
                c["extsched"] = [e0, e1]
            c["path"] = strs[0].decode()
            c["argv"] = [x.decode() for x in strs[1:1 + argc]]
            c["env"] = [x.decode() for x in strs[1 + argc:1 + argc + envc]]
        elif t in (1, 2):
            c["checks"] = body[0] | body[1] << 8
            c["path"] = body[2:].split(b"\0")[0].decode()
        elif t == 3:
            c["msg"] = body.split(b"\0")[0].decode()
        elif t == 4:
            a = body.split(b"\0")
            c["src"], c["dest"] = a[0].decode(), a[1].decode()
        elif t == 5:
            c.update(parent=body[0], budget=body[1], critical=body[2] | body[3] << 8, id=body[4],
                     pname=body[5:].split(b"\0")[0].decode())
        cmds.append(c)
        p += size
    return cmds


def parse_imagefs(d):
    """d: bytes starting at the 'imagefs' header."""
    if d[:7] != b"imagefs":
        raise ValueError("no imagefs signature")
    flags, image_size, hdr_dir_size, dir_offset = struct.unpack_from("<BIII", d, 7)
    h = dict(flags=flags, image_size=image_size, hdr_dir_size=hdr_dir_size, dir_offset=dir_offset,
             boot_ino=list(struct.unpack_from("<4I", d, 20)),
             script_ino=struct.unpack_from("<I", d, 36)[0],
             chain_paddr=struct.unpack_from("<I", d, 40)[0],
             spare=list(struct.unpack_from("<10I", d, 44)),
             mountflags=struct.unpack_from("<I", d, 84)[0],
             mountpoint=d[88:dir_offset].split(b"\0")[0].decode())
    ents, p = [], dir_offset
    while p < hdr_dir_size:
        size, ea, ino, mode, gid, uid, mtime = struct.unpack_from("<HHIIIII", d, p)
        if size == 0:
            break
        e = dict(at=p, size=size, extattr=ea, ino=ino, mode=mode, gid=gid, uid=uid, mtime=mtime)
        body = d[p + 24:p + size]
        t = mode & S_IFMT
        e["type"] = TYPES.get(t, "device")
        if t == 0o100000:
            e["offset"], e["fsize"] = struct.unpack_from("<II", body)
            e["path"] = body[8:].split(b"\0")[0].decode()
        elif t == 0o040000:
            e["path"] = body.split(b"\0")[0].decode()
        elif t == 0o120000:
            so, ss = struct.unpack_from("<HH", body)
            e["path"] = body[4:].split(b"\0")[0].decode()
            e["target"] = body[4 + so:4 + so + ss].decode()
        else:
            e["dev"], e["rdev"] = struct.unpack_from("<II", body)
            e["path"] = body[8:].split(b"\0")[0].decode()
        ents.append(e)
        p += size
    h["dirents_end"] = p
    return h, ents


def load(path):
    raw = open(path, "rb").read()
    sh = parse_startup_header(raw)
    if sh["signature"] != 0x00FF7EEB:
        raise ValueError("bad startup signature")
    return raw, sh


# ---------------------------------------------------------------- decompress
def make_uncompressed(raw, sh):
    """Header changes vs the compressed image (and ONLY these): flags1 compress bits cleared,
    stored_size = startup_size + imagefs_size, startup trailer cksum recomputed (header is inside it).
    The imagefs (incl. its own trailer cksum) is the decompressed stream, unmodified."""
    comp = (sh["flags1"] >> 2) & 7
    if comp == 0:
        return raw
    if comp != 2:
        raise ValueError("only LZO (flags1 compress=2) supported; got %d" % comp)
    s = sh["startup_size"]
    body = decompress_qnx_lzo(raw, s, sh["stored_size"] - 4, sh["imagefs_size"])  # last 4 stored bytes = checksum of the compressed image
    if len(body) != sh["imagefs_size"]:
        raise ValueError("decompressed %d bytes, header says imagefs_size %d" % (len(body), sh["imagefs_size"]))
    hdr = bytearray(raw[:s])
    hdr[6] &= ~0x1C  # flags1 (offset 6): clear compression bits
    struct.pack_into("<I", hdr, 36, s + len(body))  # stored_size
    struct.pack_into("<I", hdr, s - 4, cksum(bytes(hdr[:s - 4])))
    return bytes(hdr) + body


# ---------------------------------------------------------------- dump
def dump(path, out=sys.stdout):
    w = lambda s="": out.write(s + "\n")
    raw, sh = load(path)
    s = sh["startup_size"]
    image_vaddr = (sh["image_paddr"] + sh["paddr_bias"]) & 0xFFFFFFFF
    w("== startup header (%s, %d bytes)" % (os.path.basename(path), len(raw)))
    for k in SH_FIELDS[1:]:
        w("  %-14s %#x" % (k, sh[k]))
    w("  info[] nonzero: %s" % ({i: hex(x) for i, x in enumerate(sh["info"]) if x} or "none"))
    comp = (sh["flags1"] >> 2) & 7
    w("  flags1: virtual=%d bigendian=%d compress=%s" % (sh["flags1"] & 1, (sh["flags1"] >> 1) & 1,
                                                       {0: "none", 1: "zlib", 2: "lzo", 3: "ucl"}[comp]))
    w("  image vaddr (image_paddr + paddr_bias) = %#x" % image_vaddr)
    sc = struct.unpack_from("<I", raw, s - 4)[0]
    cc = cksum(raw[:s - 4])
    w("  startup cksum: stored=%#x computed=%#x %s" % (sc, cc, "OK" if sc == cc else "MISMATCH"))
    ba = find_bootargs(raw[sh["header_size"]:s - 4], image_vaddr + sh["header_size"], image_vaddr)
    if ba:
        w("  bootargs_entry @ vaddr %#x: argc=%d envc=%d %s" % (ba[1], ba[2], ba[3], ba[4]))
    if comp:
        w("  (compressed; use --decompress to inspect imagefs)")
        return
    ifs = raw[s:]
    h, ents = parse_imagefs(ifs)
    w("== imagefs header @ file %#x (vaddr %#x)" % (s, image_vaddr + s))
    for k in ("flags", "image_size", "hdr_dir_size", "dir_offset", "script_ino", "chain_paddr", "mountflags"):
        w("  %-14s %#x" % (k, h[k]))
    w("  boot_ino       %s  mountpoint %r" % ([hex(x) for x in h["boot_ino"]], h["mountpoint"]))
    ic = struct.unpack_from("<I", ifs, h["image_size"] - 4)[0]
    cc = cksum(ifs[:h["image_size"] - 4])
    w("  image cksum: stored=%#x computed=%#x %s" % (ic, cc, "OK" if ic == cc else "MISMATCH"))
    w("  file size %#x  (startup_size + image_size = %#x)" % (len(raw), s + h["image_size"]))
    w("== dirents (%d)" % len(ents))
    for e in ents:
        base = "%#06x ino=%#010x mode=%#o %d:%d" % (e["at"], e["ino"], e["mode"], e["uid"], e["gid"])
        if e["type"] == "file":
            w("  %s file    off=%#x size=%#x %s" % (base, e["offset"], e["fsize"], e["path"]))
        elif e["type"] == "symlink":
            w("  %s symlink %s -> %s" % (base, e["path"], e["target"]))
        elif e["type"] == "dir":
            w("  %s dir     %s" % (base, e["path"] or "/"))
        else:
            w("  %s device  %s dev=%#x rdev=%#x" % (base, e["path"], e["dev"], e["rdev"]))
    sc_ent = [e for e in ents if e["ino"] == h["script_ino"] and e["type"] == "file"]
    if sc_ent:
        e = sc_ent[0]
        w("== script (%s, %d bytes)" % (e["path"], e["fsize"]))
        for i, c in enumerate(parse_script(ifs[e["offset"]:e["offset"] + e["fsize"]])):
            if c["type"] == "external":
                w("  %2d external %s argv=%s env=%d flags=%#x policy=%d prio=%d cpu=%d" %
                  (i, c["path"], c["argv"], len(c["env"]), c["flags"], c["policy"], c["priority"], c["cpu"]))
            else:
                w("  %2d %s" % (i, {k: v for k, v in c.items() if k != "type"}))
            if c["type"] != "external":
                pass


# ---------------------------------------------------------------- extract -> spec
def find_bootargs(body, base, image_vaddr):
    """Locate the startup's struct bootargs_entry: [size_lo,size_hi,argc,envc,shdr_addr==image_vaddr,args]."""
    pat = struct.pack("<I", image_vaddr)
    i = body.find(pat)
    while i >= 0:
        o = i - 4
        if o >= 0 and o % 4 == 0:
            size = body[o] | body[o + 1] << 8
            argc, envc = body[o + 2], body[o + 3]
            if 8 < size < 0x400 and 0 < argc < 64 and size % 4 == 0 and o + size <= len(body):
                strs = body[o + 8:o + size].split(b"\0")
                n = argc + envc
                if len(strs) > n and all(strs[:n]) and al(8 + sum(len(x) + 1 for x in strs[:n]), 4) == size:
                    return o, base + o, argc, envc, [x.decode(errors="replace") for x in strs[:n]]
        i = body.find(pat, i + 1)
    return None


def extract(path, outdir):
    raw, sh = load(path)
    if (sh["flags1"] >> 2) & 7:
        raise SystemExit("image is compressed; run --decompress first")
    s = sh["startup_size"]
    ifs = raw[s:]
    h, ents = parse_imagefs(ifs)
    image_vaddr = (sh["image_paddr"] + sh["paddr_bias"]) & 0xFFFFFFFF
    base = image_vaddr + sh["header_size"]
    body = raw[sh["header_size"]:s - 4]
    os.makedirs(os.path.join(outdir, "files"), exist_ok=True)
    spec = {
        "_comment": "generated by ifsinfo.py --extract; startup is the raw bytes of the existing startup",
        "image_vaddr": image_vaddr, "paddr_bias": -0x80000000 if sh["paddr_bias"] == 0x80000000 else -sh["paddr_bias"],
        "machine": sh["machine"], "flags1": sh["flags1"], "flags2": sh["flags2"],
        "ram_size": sh["ram_size"], "ram_paddr": sh["ram_paddr"],
        "info": sh["info"], "mountpoint": h["mountpoint"], "mountflags": h["mountflags"],
        "chain_paddr": h["chain_paddr"], "ifs_flags": h["flags"],
    }
    with open(os.path.join(outdir, "startup.raw"), "wb") as f:
        f.write(body)
    spec["startup"] = {"raw": "startup.raw", "entry": sh["startup_vaddr"]}
    ba = find_bootargs(body, base, image_vaddr)
    if not ba:
        raise SystemExit("could not locate bootargs_entry in startup")
    o, va, argc, envc, strs = ba
    spec["startup"]["bootargs_addr"] = va
    spec["bootargs"] = {"argv": strs[:argc], "env": strs[argc:], "shdr_addr": image_vaddr}
    out_entries = []
    for i, e in enumerate(ents):
        if e["extattr"]:
            raise SystemExit("extended attributes not supported (entry %s)" % e["path"])
        o = {"type": e["type"], "path": e["path"], "ino": e["ino"], "mode": e["mode"],
             "uid": e["uid"], "gid": e["gid"], "mtime": e["mtime"]}
        if e["type"] == "file":
            data = ifs[e["offset"]:e["offset"] + e["fsize"]]
            if e["ino"] == h["script_ino"]:
                spec["script"] = parse_script(data)
                o["script"] = True
            else:
                fn = "files/f%04d.bin" % i
                with open(os.path.join(outdir, fn), "wb") as f:
                    f.write(data)
                o["src"] = fn
            if e["ino"] in h["boot_ino"]:
                o["bootstrap"] = True
        elif e["type"] == "symlink":
            o["target"] = e["target"]
        elif e["type"] == "device":
            o["kind"] = {0o020000: "chr", 0o060000: "blk", 0o010000: "fifo", 0o050000: "nam",
                         0o140000: "sock"}[e["mode"] & S_IFMT]
            o["dev"], o["rdev"] = e["dev"], e["rdev"]
        out_entries.append(o)
    spec["entries"] = out_entries
    with open(os.path.join(outdir, "spec.json"), "w") as f:
        json.dump(spec, f, indent=1)
    sys.stderr.write("extracted %d entries to %s\n" % (len(out_entries), outdir))


def main(argv):
    a = argv[1:]
    if not a or a[0] in ("-h", "--help"):
        sys.stdout.write(__doc__)
        return 0
    path = a[0]
    if len(a) >= 3 and a[1] == "--decompress":
        raw, sh = load(path)
        with open(a[2], "wb") as f:
            f.write(make_uncompressed(raw, sh))
        return 0
    if len(a) >= 3 and a[1] == "--extract":
        extract(path, a[2])
        return 0
    dump(path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
