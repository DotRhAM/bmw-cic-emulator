#!/usr/bin/env python3
"""Write analysis/inputown/ipc-chain.txt: the instruction windows docs/INPUT-OWNERSHIP.md
cites, concatenated with headers. Regenerate with:

    python3 chain.py dev-ipc.elf > ipc-chain.txt

Requires the `sh4qnx` container (see README.md).
"""
import subprocess
import sys

WINDOWS = [
    ('chan table + device naming (usr/bin/dev-ipc)', 0x08047600, 0x080477b0),
    ('channel lookup 0x8047c00 + client-count change 0x8047c80', 0x08047c00, 0x08047d40),
    ('COMM ON (0x8047ac0) / comm switch (0x80451a0)', 0x08047ac0, 0x08047bc0),
    ('comm switch 0x80451a0', 0x080451a0, 0x08045290),
    ('queue create 0x8046d00 / reserve slot 0x8046f80', 0x08046d00, 0x08047010),
    ('queue primitives: is-empty 0x8047100, get 0x8047180, consume 0x8047220',
     0x08047100, 0x080472f0),
    ('queue add 0x8047320 / tx-get 0x8047400 / tx-put 0x8047440',
     0x08047320, 0x08047500),
    ('resmgr_attach + connect/io funcs tables + pulse_attach of 0x8048b80',
     0x08048440, 0x080485a0),
    ('OCB allocation, per-open slot and client-list insert', 0x08048c00, 0x08048e20),
    ('OCB allocator 0x8048c60 (56 B, mode=2, rcvid=-1)', 0x08048c60, 0x08048d40),
    ('fan-out pusher 0x8048b80: one MsgReply per waiting client', 0x08048b80, 0x08048c50),
    ('close_ocb 0x8048f80 / client deregister 0x8048e20', 0x08048e20, 0x080490c0),
    ('open 0x80490c0', 0x080490c0, 0x08049100),
    ('read 0x8049100 (per-OCB index at OCB+24)', 0x08049100, 0x080492a0),
    ('deliver-from-slot 0x8048980', 0x08048980, 0x08048b80),
    ('write 0x80492a0', 0x080492a0, 0x08049420),
    ('notify 0x8049540 (ionotify, per-subscriber)', 0x08049540, 0x08049620),
    ('devctl 0x8049680 (complete dcmd chain)', 0x08049680, 0x08049940),
    ('client-count reset 0x8047ea0 / count read in notify 0x8049626',
     0x08047e90, 0x08047ee0),
    ('notify: count->condition bit 0x8049626', 0x08049600, 0x08049660),
    ('main 0x80453a0 (init order)', 0x080453a0, 0x08045530),
]


def main(path):
    for title, s, e in WINDOWS:
        print('==== %s  [%#010x..%#010x]' % (title, s, e))
        out = subprocess.run([sys.executable, 'dis.py', path, hex(s), hex(e)],
                             capture_output=True, text=True)
        sys.stdout.write(out.stdout)
        print()


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'dev-ipc.elf')
