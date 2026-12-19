#!/usr/bin/env python3
"""T12 — string harvest from the live dump (base 0x08400000), with virtual addresses.

Every string emitted here was read out of the running process's memory
(/proc/14/as) and is byte-identical to the carve at the same VA (see map-report.txt),
so the VA column is valid both for the dump and for the static image.

Output: strings.tsv  (va<TAB>string)   -- regeneration: python3 strings.py
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DUMP = os.path.join(HERE, 'ece-data-4m.bin')
BASE = 0x08400000
PAT = re.compile(rb'[ -~]{4,}')


def main():
    d = open(DUMP, 'rb').read()
    out = os.path.join(HERE, 'strings.tsv')
    with open(out, 'w') as fh:
        fh.write('va\tstring\n')
        n = 0
        for m in PAT.finditer(d):
            s = m.group().decode('latin-1')
            fh.write(f'0x{BASE+m.start():08x}\t{s}\n')
            n += 1
    print(f'{n} strings -> {out}')


if __name__ == '__main__':
    main()
