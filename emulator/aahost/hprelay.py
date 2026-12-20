#!/usr/bin/env python3
"""emulator/aahost/hprelay.py LISTEN_PORT TARGET_PORT LOG -- lazy TCP relay between QEMU's cic-hostpipe chardev and the phone's
Android Auto head unit server (adb forward tcp:5277 tcp:5277).

QEMU connects at boot and reconnects whenever the guest drops the pipe; the relay opens the phone connection only when
the first guest bytes arrive (the VERSION_REQUEST), so the phone never sees an idle connection, and closes it when
either side closes. Logs connection events and byte counts only (no payload: the session carries TLS).
SIGUSR1 drops the current session (both sockets), as unplugging the phone would (cic --test aa disconnect check)."""
import signal, socket, sys, threading, time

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

srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', lp)); srv.listen(1)
n = 0
while True:
    q, _ = srv.accept(); n += 1
    try:
        first = q.recv(65536)
    except OSError:
        first = b''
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
