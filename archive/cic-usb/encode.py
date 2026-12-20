#!/usr/bin/env python3
"""Encode/decode a CIC USB update script (copie_scr.sh) with BMW's XOR scheme.

Our own reimplementation of the EncDecSH keystream the CIC's USB update
mechanism uses. Symmetric: the same op encodes and decodes; it is NOT
authentication. Algorithm transcribed from the reference
(josemalm32/bmw-cic-androidauto tools/encdec_sh.py): seed 0x001BE3AC, the
first PRNG value is discarded, then each byte is XORed with the low byte of
successive PRNG outputs.

Usage: python encode.py <input> <output>
"""
import sys

INITIAL_SEED = 0x001BE3AC
MASK32 = 0xFFFFFFFF


def transform(data: bytes) -> bytes:
    seed = INITIAL_SEED

    def rnd() -> int:
        nonlocal seed
        prev = seed
        r1 = ((seed >> 1) | (seed << 31)) & MASK32
        r3 = (((r1 >> 16) & 0xFF) + r1) & MASK32
        r1 = ((r3 >> 8) & 0xFF) << 16
        seed = (r3 - r1) & MASK32
        return prev

    rnd()  # discard first (matches the C++ original)
    return bytes(b ^ (rnd() & 0xFF) for b in data)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: encode.py <input> <output>")
    data = open(sys.argv[1], "rb").read()
    open(sys.argv[2], "wb").write(transform(data))
    print(f"wrote {sys.argv[2]} ({len(data)} bytes)")
