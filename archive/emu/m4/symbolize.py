#!/usr/bin/env python3
"""Annotate thrstat output (stdin or file) with HmiMain dynsym names (analysis/hmimain/syms.txt, FUNC/OBJ nearest-preceding).
usage: symbolize.py console.log   -> prints THR lines and 'addr  func+off (demangled by c++filt if available)'."""
import sys, re, bisect, os, subprocess
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../analysis/hmimain/syms.txt')
syms = []
for l in open(root):
    p = l.split()
    if len(p) >= 3 and p[0].startswith('0x') and p[1] == 'FUNC': syms.append((int(p[0], 16), p[2]))
syms.sort(); ad = [s[0] for s in syms]
def name(a):
    i = bisect.bisect_right(ad, a) - 1
    return '%s+0x%x' % (syms[i][1], a - syms[i][0]) if i >= 0 else '?'
for l in open(sys.argv[1], errors='replace'):
    m = re.match(r'\s+\[sp\+[0-9a-f]+\] ([0-9a-f]{8})', l)
    if m: l = l.rstrip() + '  ' + name(int(m.group(1), 16)) + '\n'
    m = re.match(r'THR .* ip=([0-9a-f]{8})', l)
    if m and 0x08040000 <= int(m.group(1), 16) < 0x09190000: l = l.rstrip() + '  ' + name(int(m.group(1), 16)) + '\n'
    if l.startswith('THR') or l.startswith('  ['): sys.stdout.write(l)
