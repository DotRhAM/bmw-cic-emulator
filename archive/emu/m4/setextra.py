#!/usr/bin/env python3
"""usage: setextra.py QUEUE fb inst fkt hexpayload [fb inst fkt hexpayload ...]  -- replace the '# extra' telegrams at the end of the queue"""
import sys
q = open(sys.argv[1]).read().rstrip('\n').split('\n')
q = q[:q.index(next(l for l in q if l.startswith('# extra')))]
q.append('# extra (setextra.py)')
a = sys.argv[2:]
for i in range(0, len(a), 4):
    fb, inst, fkt, pl = int(a[i],16), int(a[i+1],16), int(a[i+2],16), bytes.fromhex(a[i+3])
    n = 12 + len(pl); q.append(' '.join('%02x' % x for x in bytes([n>>8, n&255, 2, 0, 1, 0, fb, inst, fkt>>8, fkt&255, 0xC, 0]) + pl))
open(sys.argv[1], 'w').write('\n'.join(q) + '\n')
