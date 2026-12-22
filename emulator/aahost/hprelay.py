#!/usr/bin/env python3
"""emulator/aahost/hprelay.py LISTEN_PORT TARGET_PORT LOG -- the emulated USB phone's (QEMU usb-android) other end: a TCP relay to the
phone's Android Auto head unit server (adb forward tcp:5277 tcp:5277).

The USB phone is plugged in while its chardev is connected.  The relay accepts QEMU only while TARGET_PORT is served on this Mac (the adb
forward exists), so no forward = no phone on the cable.  It opens the phone connection only when the first guest bytes arrive (the
VERSION_REQUEST), so the phone never sees an idle connection, and closes both when either side closes (= the cable is pulled, then
plugged in again).  Logs connection events and byte counts only (no payload: the session carries TLS).
SIGUSR1 drops the current session (both sockets), as unplugging the phone would (cic --test aa disconnect check)."""
import select, signal, socket, sys, threading, time

lp, tp, logf = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
t0 = time.time()
def log(m):
    with open(logf, 'a') as f:
        f.write('[%8.2f] %s\n' % (time.time() - t0, m))

def pump(src, dst, cnt, key):
    try:
        while True:
            b = src.recv(262144)
            if not b: break
            dst.sendall(b)
            cnt[key] += len(b)
    except OSError:
        pass
    for s in (src, dst):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass

live = []
def drop(*_):
    log('SIGUSR1: dropping the session (phone unplug)')
    for x in list(live):
        try: x.shutdown(socket.SHUT_RDWR)
        except OSError: pass
signal.signal(signal.SIGUSR1, drop)

def served():
    """something listens on the target port (tested by trying to take it: a connection would reach the phone)"""
    with socket.socket() as t:
        try: t.bind(('127.0.0.1', tp))
        except OSError: return True
    return False

srv = None; n = 0; was = None
while True:
    now = served()
    if now != was:
        was = now; log('phone %s' % ('there (port %d is served)' % tp if was else 'not there (no adb forward)'))
        if srv: srv.close(); srv = None
    if not was: time.sleep(1); continue
    if not srv:
        srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(('127.0.0.1', lp)); srv.listen(1)
    if not select.select([srv], [], [], 1)[0]: continue
    q, _ = srv.accept(); n += 1; first = b''
    while not select.select([q], [], [], 1)[0]:             # plugged in, no session yet: the cable goes with the forward
        if not served(): break
    else:
        try: first = q.recv(65536)
        except OSError: pass
    if not first:
        q.close(); continue
    try:
        p = socket.create_connection(('127.0.0.1', tp), timeout=5); p.settimeout(None)
    except OSError as e:
        log('#%d phone connect failed: %s' % (n, e)); q.close(); continue
    p.sendall(first)
    cnt = {'up': len(first), 'down': 0}; ts = time.time()
    log('#%d session start (first guest write %d B) @%.3f' % (n, len(first), time.time()))
    a = threading.Thread(target=pump, args=(q, p, cnt, 'up')); b = threading.Thread(target=pump, args=(p, q, cnt, 'down'))
    live[:] = [q, p]
    a.start(); b.start(); a.join(); b.join(); live[:] = []
    dt = time.time() - ts
    log('#%d session end after %.1f s: guest->phone %d B, phone->guest %d B (%.1f kB/s down)' % (n, dt, cnt['up'], cnt['down'], cnt['down'] / dt / 1000 if dt else 0))
    q.close(); p.close()
