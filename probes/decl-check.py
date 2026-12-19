#!/usr/bin/env python3
"""Compare our hand-written declarations against the recovered prototypes.

We ship no `gf.h` / layermanager header: every prototype in our tree is our own
typing. A wrong argument count compiles, links, loads, and then mismatches
registers at call time on the unit. The only defence is mechanical comparison
against prototypes recovered from the real binaries.

Inputs:
  GF-API-PROTOTYPES.md   -- recovered prototypes (markdown table, evidence-backed)
  any C/H files passed   -- our own declarations to check

Two kinds of finding:
  MISMATCH  we declare N arguments, the binary takes M -> real bug, fix it
  UNKNOWN   we declare something with no recovered prototype (audio, ALSA,
            dspipc...) -> not necessarily wrong, but unverified

Usage:
  python probes/decl-check.py                       # scans out/gfx by default
  python probes/decl-check.py path/to/dir file.c
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SPEC = os.path.join(REPO, "docs", "GF-API-PROTOTYPES.md")
DEFAULT_DIRS = [os.path.join(REPO, "out", "gfx")]



def count_params(body):
    """Number of parameters given a prototype's argument text."""
    body = body.strip()
    if body in ("", "void"):
        return 0
    depth = 0
    n = 1
    for ch in body:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == "," and depth == 0:
            n += 1
    return n


def count_args(proto):
    """Number of parameters in a full C prototype."""
    try:
        body = proto[proto.index("(") + 1: proto.rindex(")")]
    except ValueError:
        return None
    return count_params(body)


def load_spec(path):
    """Recovered prototypes, from machine-readable JSON only.

    The markdown table in docs/GF-API-PROTOTYPES.md is the *human* reference; the
    JSON is the *machine* source. A tool must never parse prose for data — one
    reworded table cell would silently change what we think the ABI is, and this
    tool exists precisely to catch a wrong ABI.
    """
    js = os.path.join(REPO, "prototypes-recovered.json")
    if not os.path.exists(js):
        print(f"missing {js}: the machine-readable prototype source.\n"
              f"The human reference is {path}; it is not parsed at run time.",
              file=sys.stderr)
        return {}
    try:
        import json
        with open(js, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"cannot read {js}: {e}", file=sys.stderr)
        return {}
    spec = {}
    for name, rec in data.items():
        if isinstance(rec, dict) and "args" in rec:
            spec[name] = (int(rec["args"]),
                          rec.get("proto") or f"{name}(…{rec['args']} args…)")
    return spec

DECL = re.compile(
    r"\b(?:extern\s+)?[A-Za-z_][A-Za-z0-9_ \*]*?[\s\*](?P<name>[A-Za-z_][A-Za-z0-9_]*)"
    r"\s*\((?P<body>[^;{]*)\)\s*;")


def scan(path):
    """Yield (name, arg_count, text) for every function declaration found."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            src = fh.read()
    except OSError:
        return
    # join continuations so multi-line declarations are seen whole
    src = re.sub(r",\s*\n\s*", ", ", src)
    src = re.sub(r"\(\s*\n\s*", "(", src)
    for m in DECL.finditer(src):
        name = m.group("name")
        if name in ("if", "for", "while", "switch", "return", "sizeof"):
            continue
        n = count_params(m.group("body"))
        yield name, n, " ".join(m.group(0).split())


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*", default=None)
    args = ap.parse_args(argv[1:])
    roots = args.paths or DEFAULT_DIRS

    spec = load_spec(SPEC)
    if not spec:
        print(f"no recovered prototypes found in {SPEC}", file=sys.stderr)
        return 2
    print(f"recovered prototypes: {len(spec)} functions from {os.path.basename(SPEC)}\n")

    files = []
    for root in roots:
        if os.path.isdir(root):
            for d, _sub, names in os.walk(root):
                files += [os.path.join(d, f) for f in names if f.endswith((".c", ".h"))]
        elif os.path.isfile(root):
            files.append(root)

    mismatches = unknown = checked = 0
    for f in sorted(files):
        for name, n, text in scan(f):
            if name in spec:
                checked += 1
                want = spec[name][0]
                if n != want:
                    mismatches += 1
                    print(f"MISMATCH {os.path.basename(f)}: {name}")
                    print(f"    ours     ({n} args)  {text}")
                    print(f"    recovered({want} args)  {spec[name][1]}")
            else:
                unknown += 1

    print(f"\n  files scanned: {len(files)}")
    print(f"  declarations checked against a recovered prototype: {checked}")
    print(f"  mismatches: {mismatches}")
    print(f"  declarations with no recovered prototype (unverified): {unknown}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
