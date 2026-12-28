#!/usr/bin/env python3
"""SUPERSEDED (2026-12-16) -- prefer `scp`/`ssh`; this is fallback only.

sshd is proven working on the unit (private/FINDINGS.md §0.3), so file upload is
`scp -i <key> <local> root@169.254.199.99:<remote>` from `car/tools/connect.py`'s
key, or `ssh ... '/bin/cat > <remote>' < file`. This FTP uploader is kept only
for the case where **sshd is not running** on the unit -- it needs the telnet/FTP
path, which is now the fallback and is known to be the more fragile of the two.

Upload one file to the CIC over ACTIVE-mode FTP using nc for the data socket.

Why not curl: this unit's ftpd rejects curl's STOR path (curl rc 9 / FTP 553), yet
the same ftpd accepts a manual PORT + STOR sequence. Why not Python sockets:
macOS Local Network privacy denies them (EHOSTUNREACH), so the control channel is
a /bin/sh pipe to nc, and the data channel is `nc -l <port>` reading the file.

Process hygiene (2026-12-16): the data channel runs in its OWN PROCESS GROUP and
the whole group is killed on every exit path -- success, refusal, exception,
timeout, Ctrl-C. Killing only the `sh` was a real bug: it left `nc -l` alive for
24 minutes holding a half-open data connection, and the unit's ftpd sessions then
wedged the shared inetd path badly enough that the unit needed a restart. There
is also a hard `--timeout` so a stalled transfer can never sit on a listener.

The root password never appears in argv: it is written down the nc control pipe
only. Nothing is written to the unit except the named file.

Refuses device and boot paths -- the remote path is screened twice: the local
FORBIDDEN_PREFIXES list here, and connect.py's guard(), so FTP upload cannot be
used to reach a target telnet/SSH would refuse.

Usage:
    car/tools/ftp-put.py <local-file> <remote-absolute-path> [--timeout 90]
"""
import argparse
import importlib.util
import os
import select
import shlex
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
CONNECT = os.path.join(HERE, "connect.py")
NC = "/usr/bin/nc"

FORBIDDEN_PREFIXES = ("/dev/", "/proc/", "/fs/", "/etc/", "/mnt/EFS_RO",
                      "/mnt/HBpersistence", "/mnt/logistics")
DATA_PORT = 50006          # fixed; the unit connects back to us on this port


def load_client():
    spec = importlib.util.spec_from_file_location("cicconnect", CONNECT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_until(proc, seconds=4.0):
    buf = b""
    end = time.time() + seconds
    while time.time() < end:
        r, _, _ = select.select([proc.stdout], [], [], 0.25)
        if r:
            chunk = os.read(proc.stdout.fileno(), 4096)
            if not chunk:
                break
            buf += chunk
        elif buf:
            break
    return buf.decode("latin-1")


def kill_group(proc, grace=1.5):
    """SIGTERM then SIGKILL the whole process group that `proc` leads.

    `proc` must have been started with start_new_session=True, so its pgid is its
    own pid and killpg cannot reach this process. The orphaned `nc -l` inherits
    the group; killing only the `sh` leaves it listening.
    """
    if proc is None:
        return
    try:
        pgid = os.getpgid(proc.pid)
    except OSError:
        pgid = None
    if pgid is not None:
        try:
            os.killpg(pgid, signal.SIGTERM)
        except OSError:
            pass
        end = time.time() + grace
        while time.time() < end:
            try:
                os.killpg(pgid, 0)          # any member still alive?
            except OSError:
                break                       # group is gone: nothing to escalate
            time.sleep(0.05)
        else:
            try:
                os.killpg(pgid, signal.SIGKILL)
            except OSError:
                pass
    elif proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=grace)
    except (subprocess.TimeoutExpired, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def main(argv):
    ap = argparse.ArgumentParser(
        description="FTP upload -- SUPERSEDED, fallback only: prefer scp -i <key> "
                    "(see docs/research/CIC-CONNECT-RUNBOOK.md, SSH transport).",
        epilog="Kept for the case where sshd is not running on the unit.")
    ap.add_argument("local")
    ap.add_argument("remote")
    ap.add_argument("--timeout", type=float, default=90.0,
                    help="hard cap on the whole transfer in seconds (90)")
    a = ap.parse_args(argv[1:])
    local, remote = a.local, a.remote.strip()

    print("[*] ftp-put.py is SUPERSEDED -- prefer `scp -i <key>` / `ssh`. FTP is "
          "fallback only (sshd not running).", file=sys.stderr)

    if not remote.startswith("/"):
        sys.exit("remote path must be absolute")
    for bad in FORBIDDEN_PREFIXES:
        if remote.startswith(bad):
            sys.exit(f"refusing to upload to {bad} -- pick a writable user area")
    if not os.path.isfile(local):
        sys.exit(f"no such local file: {local}")

    m = load_client()

    # Same choke point as the SSH/telnet path: this is a write, so allow_write is
    # True, but R3/R4/R5 (flash, raw devices, protected trees) still refuse.
    ok, why = m.guard(f"cp {shlex.quote(local)} {remote}", allow_write=True)
    if not ok:
        sys.exit(f"[!] connect.py guard refuses {remote}:\n{why}")

    user, password = m.credentials()
    src = m.iface_ipv4(m.IFACE)
    if not src:
        sys.exit(f"no IPv4 on {m.IFACE or 'a link-local interface'} -- PORT must name a reachable address")
    p1, p2 = DATA_PORT // 256, DATA_PORT % 256
    port_arg = f"{src.replace('.', ',')},{p1},{p2}"

    size = os.path.getsize(local)
    deadline = time.time() + a.timeout
    data = ctl = None
    try:
        # Data channel first: nc listens, the unit connects back when STOR runs.
        # start_new_session=True puts sh AND nc in a group we can kill together.
        data = subprocess.Popen(["/bin/sh", "-c",
                                 f"cat {shlex.quote(local)} | {NC} -l {DATA_PORT}"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
        time.sleep(0.6)
        ctl = subprocess.Popen([NC, m.HOST, "21"], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               bufsize=0)

        def send(line):
            ctl.stdin.write((line + "\r\n").encode())
            ctl.stdin.flush()

        def left():
            return max(0.5, deadline - time.time())

        read_until(ctl)
        send(f"USER {user}");    read_until(ctl)
        send(f"PASS {password}"); read_until(ctl)
        send("TYPE I");          read_until(ctl)
        send(f"PORT {port_arg}"); read_until(ctl)
        send(f"STOR {remote}")
        reply = read_until(ctl, min(8.0, left()))
        if "150" not in reply and "125" not in reply:
            print(f"  STOR refused: {reply.strip()[:120]}")
            return 1
        try:
            data.wait(timeout=left())
        except subprocess.TimeoutExpired:
            print(f"  data connection did not finish within {a.timeout:g}s "
                  f"-- killing the nc listener's process group")
            return 1
        final = read_until(ctl, min(6.0, left()))
        if "226" not in final and "250" not in final:
            print(f"  transfer not confirmed: {final.strip()[:120]}")
            return 1
        print(f"  PUT {os.path.basename(local)} -> {remote}: {size} B sent, confirmed")
        return 0
    finally:
        # Every exit path lands here: refusal, timeout, exception, Ctrl-C.
        if ctl is not None:
            try:
                ctl.stdin.close()
            except (OSError, ValueError):
                pass
            try:
                ctl.terminate()            # ctl shares OUR group: never killpg it
                ctl.wait(timeout=1.5)
            except (subprocess.TimeoutExpired, OSError):
                try:
                    ctl.kill()
                except OSError:
                    pass
        kill_group(data)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
