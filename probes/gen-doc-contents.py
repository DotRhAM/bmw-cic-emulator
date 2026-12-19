#!/usr/bin/env python3
"""Regenerate docs/CONTENTS.md — a section index with line numbers for every doc.

Why: the corpus is ~9,000 lines. Nobody reads it whole, and an agent asked a
narrow question should jump to a heading rather than load a document. This makes
every document addressable at section granularity.

Run after adding/renaming documents or sections:

    python probes/gen-doc-contents.py

It rewrites docs/CONTENTS.md only. Nothing else is touched.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(REPO, "docs")
OUT = os.path.join(DOCS, "CONTENTS.md")

SKIP = {"CONTENTS.md"}


def sections(path):
    """(title, [(level, heading, line)]) for one document."""
    title = None
    out = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for n, line in enumerate(fh, 1):
            if line.startswith("# ") and title is None:
                title = line[2:].strip()
                continue
            m = re.match(r"^(#{2,3})\s+(.*)$", line)
            if m:
                out.append((len(m.group(1)), m.group(2).strip(), n))
    return title, out


def main():
    files = sorted(f for f in os.listdir(DOCS)
                   if f.endswith(".md") and f not in SKIP)
    lines = ["# Contents — every document, section by section",
             "",
             "**Generated** by `probes/gen-doc-contents.py`. Do not edit by hand;",
             "re-run the script after changing headings or adding documents.",
             "",
             "Use this when you need one section of a long document. The routing",
             "table in `INDEX.md` tells you *which* document; this tells you where",
             "inside it.",
             ""]
    total = 0
    for f in files:
        title, secs = sections(os.path.join(DOCS, f))
        nlines = sum(1 for _ in open(os.path.join(DOCS, f),
                                     encoding="utf-8", errors="replace"))
        total += nlines
        lines.append(f"## `{f}` — {nlines} lines")
        if title and title.strip():
            lines.append(f"_{title}_")
        lines.append("")
        if not secs:
            lines.append("(no sections)")
        for level, head, n in secs:
            indent = "  " if level == 3 else ""
            lines.append(f"{indent}- L{n} — {head}")
        lines.append("")
    lines.insert(5, f"**Corpus:** {len(files)} documents, {total} lines."
                    " Anything under ~200 lines is meant to be read whole;"
                    " anything over ~800 is meant to be jumped." )
    lines.insert(6, "")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"wrote {OUT}: {len(files)} documents, {total} lines total")


if __name__ == "__main__":
    sys.exit(main())
