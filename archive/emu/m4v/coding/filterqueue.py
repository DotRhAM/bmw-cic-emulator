#!/usr/bin/env python3
"""filterqueue.py IN OUT FB[,FB...]  -- copy of the fake-mtp queue with the given FBlock ids removed from the registry (type 7 and NM 0xA01 lists)
and all their status telegrams dropped (own variant; the default firmware/local/f13-us/carfs/hmi/mtp-queue.txt is not touched)."""
import sys
drop = {int(x, 16) for x in sys.argv[3].split(',')}
out = []
for l in open(sys.argv[1]):
    if l.startswith('#') or not l.strip(): out.append(l.rstrip('\n')); continue
    b = bytes(int(x, 16) for x in l.split())
    if len(b) > 12 and b[2] == 7:      # registry: 8 byte header + 4 byte entries {id16, fb, inst}
        ents = [b[8 + i:12 + i] for i in range(0, len(b) - 8, 4)]; ents = [e for e in ents if e[2] not in drop]
        b = bytes([0, 0, 7, b[3], len(ents) >> 8, len(ents) & 255, 0, 0]) + b''.join(ents); n = len(b); b = bytes([n >> 8, n & 255]) + b[2:]
    elif len(b) > 12 and b[2] == 2:
        if b[6] in drop: continue
        if b[6] == 1 and b[8:10] == b'\x0a\x01':   # NM CentralRegistry status
            ents = [b[12 + i:16 + i] for i in range(0, len(b) - 12, 4)]; ents = [e for e in ents if e[2] not in drop]
            b = b[:12] + b''.join(ents); n = len(b); b = bytes([n >> 8, n & 255]) + b[2:]
    out.append(' '.join('%02x' % x for x in b))
open(sys.argv[2], 'w').write('\n'.join(out) + '\n')
