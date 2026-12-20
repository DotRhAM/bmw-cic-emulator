#!/usr/bin/env python3
"""Print the text part of fake-otf log lines from a console log: otftxt.py console.log [grep-regex]"""
import sys, re
rx = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None
for l in open(sys.argv[1], errors='replace'):
    m = re.match(r'OTF (w\d+) len=\d+ hex=([0-9a-f]+)\.*\s+txt=(.*)', l)
    if m:
        t = m.group(3)
        # events: 'header|...|text' -> take last '|' piece of >=3 chars
        txt = t.split('|')
        s = max(txt, key=len) if len(txt) > 1 else t
        if len(txt) > 1 and len(txt[-1]) > 2: s = txt[-1]
        if not rx or rx.search(s): print(m.group(1), s)
