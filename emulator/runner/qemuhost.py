"""qemuhost.py -- the QEMU process of one emulated CIC: command line, console capture, key serial channel, QMP, screendump (stdlib only).
Cic in cic-play.py extends it."""
import json, os, shutil, socket, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE)); import paths
from ifsentry import ifs_entry
from keybridge import frame

class Emu:
    def __init__(s, a, window):
        s.a = a; s.work = tempfile.mkdtemp(prefix='cicemu')
        s.qmp_path = os.path.join(s.work, 'qmp.sock'); s.qkeys_path = os.path.join(s.work, 'qkeys.sock'); s.window = window; s.key_path = os.path.join(s.work, 'key.sock')
        entry = ifs_entry(a.ifs)
        disp = ['-display', 'cocoa', '-chardev', 'socket,id=keys,path=%s,server=on,wait=off' % s.qkeys_path, '-device', 'cic-keys,chardev=keys'] if window else ['-display', 'none']
        cmd = [a.qemu, '-M', 'r2d', '-cpu', 'sh7785', '-monitor', 'none', '-qmp', 'unix:%s,server,nowait' % s.qmp_path,
               '-serial', 'unix:%s,server,nowait' % s.key_path, '-serial', 'stdio',
               '-device', 'loader,file=%s,addr=0x08010000,force-raw=on' % a.ifs, '-device', 'loader,addr=%s,cpu-num=0' % entry,
               '-d', 'guest_errors,unimp', '-D', os.path.join(a.out, 'qemu-%s.log' % a.tag)] + disp + list(getattr(a, 'qextra', []))
        s.q = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        s.out = bytearray(); s.echo = False; s.on_out = None; s.tl = []; s.t_start = time.time()
        threading.Thread(target=s._rd, daemon=True).start()
        s.ks = None; s.klock = threading.Lock(); s.nsent = 0
    def _rd(s):
        buf = b''
        while True:
            b = s.q.stdout.read1(65536)
            if not b: break
            s.out.extend(b); now = time.time(); buf += b
            if s.on_out: s.on_out(b)
            while b'\n' in buf:
                ln, buf = buf.split(b'\n', 1); t = ln.decode('latin1').strip()
                s.tl.append('%.1f %s' % (now - s.t_start, t[:100]))
                if s.echo and t.startswith('CH4SER'): print('[guest]', t, flush=True)
    def speed(s):
        """guest seconds per host second (the key timing scale); a fixed estimate for the emulated SH-4"""
        return 0.4
    def front(s):
        """best effort: bring the QEMU cocoa window to the front"""
        time.sleep(1.5)
        subprocess.run(['osascript', '-e', 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % s.q.pid],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    def has(s, t, start=0): return t.encode() in bytes(s.out[start:])
    def wait_for(s, t, secs, start=0):
        end = time.time() + secs
        while time.time() < end:
            if s.has(t, start): return True
            if s.q.poll() is not None: return s.has(t, start)
            time.sleep(0.1)
        return False
    def typ(s, c):
        for ch in c.encode() + b'\r':
            try: s.q.stdin.write(bytes([ch])); s.q.stdin.flush()
            except Exception: return
            time.sleep(0.03)
    def connect_keys(s):
        k = socket.socket(socket.AF_UNIX); k.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        for _ in range(100):
            try: k.connect(s.key_path); break
            except OSError: time.sleep(0.1)
        s.ks = k
    def write(s, b):
        with s.klock: s.ks.sendall(b)
    def send(s, ev, down):
        s.write(frame(ev, down)); s.nsent += 1
    def qmp(s, cmds, timeout=30):
        c = socket.socket(socket.AF_UNIX); c.settimeout(timeout)
        for _ in range(100):
            try: c.connect(s.qmp_path); break
            except OSError: time.sleep(0.1)
        f = c.makefile('rw'); f.readline()
        def call(x):
            f.write(json.dumps(x) + '\n'); f.flush()
            while True:
                r = json.loads(f.readline())
                if 'return' in r or 'error' in r: return r
        call({'execute': 'qmp_capabilities'}); r = [call(x) for x in cmds]; c.close(); return r
    def shot(s, name):
        png = os.path.join(s.a.out, 'emu-%s-%s.png' % (s.a.tag, name))
        try: return png if 'error' not in s.qmp([{'execute': 'screendump', 'arguments': {'filename': png, 'format': 'png'}}])[0] else None
        except Exception: return None
    def stop(s):
        try: s.q.terminate(); s.q.wait(5)
        except Exception:
            try: s.q.kill()
            except Exception: pass
        try: open(os.path.join(s.a.out, 'timeline-%s.txt' % s.a.tag), 'w').write('\n'.join(s.tl[-300:]))
        except Exception: pass
        try: open(os.path.join(s.a.out, 'console-%s.log' % s.a.tag), 'wb').write(bytes(s.out).replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
        except Exception: pass
        shutil.rmtree(s.work, ignore_errors=True)

