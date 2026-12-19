#!/bin/sh
# run.sh [outdir]  -- run the SH7785 bare-metal test; SCIF0 -> scif0.log, SCIF1 over a TCP socket (QEMU waits for the client)
# (the socket lets the host feed a byte for the RXI test).  Needs build.sh to have run first.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
. "$HERE/../../../paths.sh"
QEMU="${QEMU:-$QEMU_BIN}"
OUT="${1:-${TMPDIR:-/tmp}/opencode/m1-sh7785/run}"
PORT="${PORT:-45785}"
mkdir -p "$OUT"; cd "$OUT"; rm -f scif0.log scif1.log qemu.log stderr.txt
"$QEMU" -M r2d -cpu sh7785 -nographic -monitor none \
  -serial file:scif0.log -chardev "socket,id=s1,host=127.0.0.1,port=$PORT,server=on,wait=on" -serial chardev:s1 \
  -d unimp,guest_errors -D qemu.log \
  -device loader,file="$HERE/sh7785-test.bin",addr=0x08800000,force-raw=on \
  -device loader,addr=0xA8800000,cpu-num=0 2>stderr.txt &
QPID=$!
trap 'kill $QPID 2>/dev/null || true' EXIT
python3 -I - "$PORT" <<'PY' > scif1.log
import socket, sys, time
port = int(sys.argv[1]); s = None
for _ in range(50):
    try:
        s = socket.create_connection(("127.0.0.1", port)); break
    except OSError:
        time.sleep(0.1)
buf = b""; sent = False; t0 = time.time()
s.settimeout(0.2)
while time.time() - t0 < 15:
    try:
        d = s.recv(4096)
        if not d: break
        buf += d
    except socket.timeout:
        pass
    if not sent and b"RXI1 ready" in buf:
        time.sleep(0.3); s.sendall(b"Q"); sent = True
    if b"DONE" in buf: break
sys.stdout.write(buf.decode("latin1"))
PY
echo "== scif0.log"; cat scif0.log
echo "== scif1.log"; cat scif1.log
echo "== qemu.log (unimp/guest errors)"; cat qemu.log
