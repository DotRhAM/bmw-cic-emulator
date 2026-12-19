#!/usr/bin/env python3
"""emu/aa/hpecho.py PORT -- TCP echo server on 127.0.0.1:PORT for hpbench (cic-hostpipe raw throughput). One client at a time."""
import socket, sys
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(1)
while True:
    c, _ = s.accept()
    try:
        while True:
            b = c.recv(65536)
            if not b: break
            c.sendall(b)
    except OSError:
        pass
    c.close()
