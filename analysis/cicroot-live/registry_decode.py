#!/usr/bin/env python3
"""T12 — decode `*(0x84ab06c)` and the object it points at (live words
{0x7bf, 0xc80, 0x850601c, 0x1}) using only the static carve.

It checks the one thing that can be checked offline: whether the observed
(size, capacity) pair is on the capacity ladder the container's own growth
routine produces, given the initial capacity the registry's constructor passes.

  registry ctor 0x808c644 : r5 = 100 -> base/thunk 0x808c630 -> 0x8068618
  growth      0x807bbcc   : cap = *(this+4); if (cap <= 3) cap = 4;
                            while (cap < need) cap += cap;  return cap
  ladder from 100         : 100 200 400 800 1600 3200 6400 ...

Run: python3 registry_decode.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'cicroot'))
import elf as E  # noqa: E402

LIVE = {'+0': 0x000007bf, '+4': 0x00000c80, '+8': 0x0850601c, '+12': 0x00000001}


def ladder(seed=100):
    out = [seed]
    while out[-1] < 0x20000:
        out.append(out[-1] * 2)
    return out


def main():
    print('static values in the carve')
    for va in (0x84ab06c, 0x84aaaec, 0x84bda64, 0x84bdd20, 0x84b7c2c):
        print(f'  {hex(va)} = {E.u32(va)}  (u32 in file image)')
    print('  (0x84f92fc and 0x850601c are past the file image end 0x84f8b68 -> heap)')

    size, cap = LIVE['+0'], LIVE['+4']
    lad = ladder()
    print(f'\nlive object: size={size}, capacity={cap} ({hex(cap)})')
    print(f'  capacity ladder from the ctor seed: {[hex(c) for c in lad[:7]]}')
    print(f'  {hex(cap)} on the ladder: {cap in lad}')
    print(f'  smallest ladder value >= size: {hex(next(c for c in lad if c >= size))}'
          f'  -> {"MATCHES the live capacity" if next(c for c in lad if c >= size) == cap else "differs"}')
    print(f'  element size implied by the growth code (shll2 at 0x8066f02): 4 B  ->'
          f' {cap} slots = {cap*4} B of heap for the pointer array')

    print('\nfield roles (static proof)')
    print('  +0 count      : 0x808c6e8  mov.l @r8,r1   (r8 = the registry object)')
    print('  +4 capacity   : 0x8066ee6  mov.l @(4,r8),r1 ; 0x8066eea cmp/ge r9,r1')
    print('  +8 data ptr   : 0x8066f18  mov.l r11,@(8,r8)')
    print('  ctor          : 0x808c644 new(20), r5=100; 0x808c656 -> +12=0, 0x808c65a -> +16=1')
    print('  reserve(100)  : 0x8068618 zeroes +0/+4/+8 -> 0x80685a0 ; 0x80685a6 mov r5,r9 ;')
    print('                  0x80685dc mov.l r9,@(4,r8)  -> capacity 100 allocated at construction')
    print('  id store      : 0x806ff2c mov.w 0,@(node+12) ; 0x806ff36 mov.w r0,@(node+12)')
    print('\nnode record geometry (from the declaration builder 0x806fefc)')
    print('  +0  const char* project key   (0x806ff28 mov.l r5,@r4)')
    print('  +4  const char* method name   (0x806ff24 mov.l r6,@(4,r4))')
    print('  +8,+9,+10  flags              (0x806ff24..0x806ff1e byte stores)')
    print('  +12 u16 id                    (0x806ff2c / 0x806ff36)')
    print('  stride 16 B: consecutive sink nodes 0x84bda64,0x84bda54,... step -0x10')


if __name__ == '__main__':
    main()
