#!/bin/sh
# prepare.sh SOURCES OUT -- josemalm32's cic-bmw-diagnostics v0.3.3 + komplett-1.6.2.patch, made READ-ONLY, into OUT/src.
# Read-only: the transport refuses every request but the five read services and the engine's temporary list of values (see below), whoever
# asks, and no page offers to clear.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
rm -rf "$2/src"; mkdir -p "$2/src"
git -C "$1" archive v0.3.3 src third_party/cfw-diag | tar -x -C "$2/src"
patch -s -p1 -d "$2/src" < "$HERE/komplett-1.6.2.patch"
python3 -I - "$2/src" <<'P'
import sys
def edit(path, *changes):
    path = sys.argv[1] + '/' + path
    s = open(path, encoding='utf-8').read()
    for old, new in changes:
        if s.count(old) != 1:
            sys.exit('%s: not exactly once: %s' % (path, old))
        s = s.replace(old, new)
    open(path, 'w', encoding='utf-8').write(s)
path = sys.argv[1] + '/third_party/cfw-diag/moip.c'
s = open(path, encoding='utf-8').read()
if s.count('request_ok(req, n)') != 3:
    sys.exit('moip.c: request_ok is not where it was')
open(path, 'w', encoding='utf-8').write(s.replace('request_ok(req, n)', 'request_ok(target, req, n)'))
edit('third_party/cfw-diag/moip.c',
     ('static int request_ok(const unsigned char *r, unsigned n)', 'static int request_ok(unsigned target, const unsigned char *r, unsigned n)'),
     ('    return cicfw_diag_allowed(r, n) || cicfw_diag_clear_allowed(r, n);',
      '    /* READ-ONLY build: identification, data by number, fault memory.  No 14 (clear), no 3E.  The one exception, allowed by the owner on\n'
      '     * 2026-12-23: the engine computer (12) puts up to eight values into a temporary list in its RAM, F302 or F303 (2C 03 empties it, 2C 01\n'
      '     * fills it with whole values), which 22 then reads in one answer */\n'
      '    if (n && r[0] == 0x2c) {\n'
      '        unsigned i;\n'
      '        if (target != 0x12 || n < 4 || r[2] != 0xf3 || (r[3] != 0x02 && r[3] != 0x03)) return 0;\n'
      '        if (r[1] == 0x03) return n == 4;\n'
      '        if (r[1] != 0x01 || n < 8 || n > 36 || n % 4) return 0;\n'
      '        for (i = 4; i < n; i += 4) if (r[i] < 0x40 || r[i] > 0x5f || r[i + 2] != 1 || r[i + 3] < 1 || r[i + 3] > 4) return 0;\n'
      '        return 1;\n'
      '    }\n'
      '    return n && (r[0] == 0x1a || r[0] == 0x22 || r[0] == 0x17 || r[0] == 0x18 || r[0] == 0x19) && cicfw_diag_allowed(r, n);'))
# the gateway the CIC does not list (06/F7 on a 2012 F13) is not asked for an answer when another one we know is listed: 4 s less at every start
edit('third_party/cfw-diag/moip.c',
     ('        reply = probe_route(m);\n', '        if (i < 2u && !(m->models[candidate[i] >> 3] & (1u << (candidate[i] & 7u))) && (m->models[candidate[i ^ 1u] >> 3] & (1u << (candidate[i ^ 1u] & 7u)))) { cicfw_moip_close(m); continue; }\n        reply = probe_route(m);\n'))
edit('src/app.c',
     ('    if (total_dtc(a) || any_cut(a)) put(o, A_CLEARALL,', '    if (0) put(o, A_CLEARALL,'),
     ('    if (e->state != 1 || e->total || e->cut) put(o, A_CLEARECU,', '    if (0) put(o, A_CLEARECU,'))
P
