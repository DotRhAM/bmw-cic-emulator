"""tests/test_shadow.py -- shadow mode: the car-facing transports are receive-only (emulator/cic/features/shadow_bridge.py, car/tools/mirror/notes/mirror.md).
No car, no emulator: local stand-ins only.   python3 -m unittest tests.test_shadow -v"""
import ast, importlib.util, os, socket, sys, tempfile, threading, time, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'emulator')); import paths
sys.path.insert(0, paths.EMULATOR)
from cic.features import shadow_bridge as mirror

class Sink:
    def __init__(s): s.recs = []; s.most = []; s.infos = []
    def ch(s, ch, data, car_ts=None): s.recs.append((ch, data, car_ts))
    def most_line(s, l, car_ts=None): s.most.append(l)
    def info(s, t): s.infos.append(t)

class TestReceiveOnly(unittest.TestCase):
    def test_rxsocket_has_no_send_surface(self):
        for name in ('send', 'sendall', 'sendto', 'sendmsg', 'write', 'makefile', 'sendfile'):
            self.assertFalse(hasattr(mirror.RxSocket, name), name)

    def test_trace_tcp_never_writes(self):
        """a local stand-in for :7331 counts every byte the client sends: must be 0; socket send methods are trapped meanwhile"""
        srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1); port = srv.getsockname()[1]; got = []
        real_sendall = socket.socket.sendall               # the stand-in server's own writes are not the client's
        def serve():
            c, _ = srv.accept(); c.settimeout(0.2)
            real_sendall(c, b'client connected\n[05:00=>HMI 0:57:26.327] 0x220 0xC - (0008) 00 00 01 01 00 00 01 00 ........\n')
            end = time.time() + 1.5
            while time.time() < end:
                try:
                    d = c.recv(100)
                    if d: got.append(d)
                    elif d == b'': break
                except socket.timeout: pass
            c.close()
        th = threading.Thread(target=serve); th.start()
        trapped = []
        saved = {n: getattr(socket.socket, n) for n in ('send', 'sendall', 'sendto', 'sendmsg')}
        def trap(name):
            def f(self, *a, **k): trapped.append(name); raise AssertionError('car-facing socket wrote: ' + name)
            return f
        try:
            for n in saved: setattr(socket.socket, n, trap(n))
            sink = Sink(); t = mirror.TraceTcp('127.0.0.1', port, sink); time.sleep(1.0); t.stop()
        finally:
            for n, f in saved.items(): setattr(socket.socket, n, f)
        th.join(); srv.close()
        self.assertEqual(got, []); self.assertEqual(trapped, [])
        self.assertTrue(any('0x220' in l for l in sink.most))

    def test_car_pipe_stdin_is_devnull_and_records_parse(self):
        """the car command runs with stdin=/dev/null: the stand-in proves it reads EOF at once, then prints p_mirror records"""
        d = tempfile.mkdtemp(); probe = os.path.join(d, 'stdin.txt')
        script = ('import sys; data = sys.stdin.read(); open(%r, "w").write(repr(data)); '
                  'print("PMIR I start pid=1 seconds=1 channels=4,2 trace=0 note=READ-ONLY"); '
                  'print("PMIR R 4 1.000001 19 a6010e01020500021f0c000306000a050dfade"); '
                  'print("PMIR R 2 1.000002 9 12000031007c000002"); '
                  'print("PMIR T 1.1 [E0:00=>HMI 1:02:42.249] 0x515 0xC - (0011) 00 00 05 12 21 33 0F 0F 0C 07 EA x"); '
                  'print("PMIR I end reason=deadline")') % probe
        sink = Sink(); cp = mirror.CarPipe([sys.executable, '-I', '-c', script], sink)
        cp.p.wait(10); time.sleep(0.3)
        self.assertEqual(open(probe).read(), "''")
        self.assertEqual([r[0] for r in sink.recs], [4, 2], sink.infos)
        self.assertEqual(len(sink.most), 1)

    def test_remote_command_fixed_and_guarded(self):
        c = mirror.car_remote_cmd(600, True)
        self.assertEqual(c, 'export LD_LIBRARY_PATH=/proc/boot:/lib:/lib/dll:/usr/lib; /tmp/p_mirror -s 600 -c 4,2 -t')
        self.assertTrue(mirror.guard_check(c)[0])
        for bad in ('slay HmiMain', 'echo x > /mnt/EFS_RO/x', 'dd if=/dev/zero of=/dev/fs0p0', 'mount -uw /mnt/EFS_RO'):
            self.assertFalse(mirror.guard_check(bad)[0], bad)
        with self.assertRaises(ValueError): mirror.car_remote_cmd(0, False)
        with self.assertRaises(ValueError): mirror.car_remote_cmd('1; reboot', False)

    def test_ssh_argv_no_stdin_no_tty_batch(self):
        a = mirror.ssh_argv({'CIC_HOST': '169.254.199.99', 'CIC_SSH_KEY': '/k'}, 'X')
        for f in ('-n', '-T', 'BatchMode=yes', 'IdentitiesOnly=yes'): self.assertIn(f, a)
        self.assertEqual(a[-1], 'X')

    def test_ast_no_writes_in_car_facing_classes(self):
        """static audit: the car-facing classes call no send/write method and never touch a process stdin except DEVNULL"""
        tree = ast.parse(open(mirror.__file__).read())
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name in ('RxSocket', 'TraceTcp', 'CarPipe')]:
            for n in ast.walk(cls):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                    self.assertNotIn(n.func.attr, ('send', 'sendall', 'sendto', 'sendmsg', 'write', 'writelines', 'communicate'), cls.name)
                if isinstance(n, ast.keyword) and n.arg == 'stdin':
                    self.assertEqual(ast.unparse(n.value), 'subprocess.DEVNULL', cls.name)

    def test_feeder_is_local_only(self):
        f = mirror.Feeder(0); self.assertEqual(f.srv.getsockname()[0], '127.0.0.1'); f.close()

class TestModel(unittest.TestCase):
    def test_replay_knob_window_and_state(self):
        br = mirror.Bridge()
        rp = mirror.Replay(['most:' + os.path.join(paths.CAPTURES, 'cic7331-km.log') + '@1:19:33.0-1:19:37.0',
                            'most:' + os.path.join(paths.CAPTURES, 'cic7331-idle.log')], br, speed=1e6)
        br.prime(rp.initial_most()); br.go_live(); rp.start(); rp.done.wait(10)
        self.assertEqual(sum(d for _, d in br.model.rot_events), 4)
        self.assertIn((5, 0, 0x220), br.model.state)
        self.assertEqual(br.model.state[(5, 0, 0x220)]['pl'].hex(), '0000010100000100')

    # made-up messages: a song request (handle, then payload 'AA 01'), its reply, a status longer than the old 240-byte limit
    ASK = '[HMI=>24:0E 0:00:%02d.000] 0x4A4 0x6 - (0004) %s AA 01 ....'
    ANS = '[24:0E=>HMI 0:00:%02d.000] 0x4A4 0xD - (0005) %s AA 01 %s .....'

    def _bridge(self):
        br = mirror.Bridge(); br.sent = []; br._feed = br.sent.append
        return br

    def test_replies_are_matched_by_handle_and_sent_without_it(self):
        br = self._bridge()
        for l in (self.ASK % (1, '08 01'), self.ASK % (1, '09 01'), self.ANS % (2, '09 01', '22'), self.ANS % (2, '08 01', '11'),
                  self.ANS % (3, '08 07', '33')): br.most_line(l)                     # the last one: its request is not in the trace
        self.assertEqual(br.sent, ['M mrq 24 0E 4A4 AA01'] * 2 + ['M mrp 24 0E 4A4 D AA01 AA0122 1000', 'M mrp 24 0E 4A4 D AA01 AA0111 1000'])

    def test_long_status_is_stored_and_forwarded(self):
        br = self._bridge(); n = 1264
        l = '[40:01=>HMI 0:00:01.000] 0xC02 0xC - (%d)%s ....' % (n, ' 5A' * n)
        br.most_line(l); br.go_live(); br.most_line(l)
        self.assertEqual([x.split()[1] for x in br.sent], ['mss', 'mst', 'mst'])
        self.assertTrue(all(x.endswith('5A' * n) for x in br.sent))

    def test_prime_takes_the_last_state_a_replay_the_first(self):
        with tempfile.NamedTemporaryFile('w', suffix='.mirror', delete=False) as f:
            f.write('# cic-mirror session v1\n')
            for t, l in enumerate((self.ASK % (1, '08 01'), self.ANS % (1, '08 01', '11'), '[24:0E=>HMI 0:00:01.000] 0x431 0xC - (0001) 06 .',
                                   self.ASK % (2, '08 02'), self.ANS % (2, '08 02', '22'), '[24:0E=>HMI 0:00:02.000] 0x431 0xC - (0001) 00 .')):
                f.write('%d.000 M %s\n' % (t, l))
        try:
            for last, reply, status in ((False, '11', '06'), (True, '22', '00')):
                br = self._bridge(); br.prime(mirror.Replay([f.name], None).initial_most(last=last))
                self.assertEqual(br.sent, ['M mrq 24 0E 4A4 AA01', 'M mrp 24 0E 4A4 D AA01 AA01%s 0' % reply, 'M mss 24 0E 431 ' + status])
        finally: os.unlink(f.name)

    def test_ch2_decode(self):
        d = mirror.ch2_decode(bytes.fromhex('12000031007c000002'))
        self.assertEqual((d['id'], d['sub'], d['tail']), (0x12, 0, 2))

if __name__ == '__main__':
    unittest.main()
