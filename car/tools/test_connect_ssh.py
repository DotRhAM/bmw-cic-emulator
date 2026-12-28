#!/usr/bin/env python3
"""Offline tests for the SSH transport selector and the shared guard.

No network, no car: ssh_probe/subprocess are injected or monkeypatched, and the
guard is exercised directly. Run with:

    python3 -m unittest discover -s tests -v
"""
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_d = HERE
while not os.path.isfile(os.path.join(_d, "emulator", "paths.py")):
    _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "emulator")); import paths
PROBES = paths.CAR_TOOLS      # connect.py and ftp-put.py sit next to this test


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


connect = load("cicconnect_test", os.path.join(PROBES, "connect.py"))
ftpput = load("cicftpput_test", os.path.join(PROBES, "ftp-put.py"))


def args(**kw):
    """Namespace with the attributes connect.py reads off argparse."""
    base = dict(host=connect.HOST, port=connect.PORT_TELNET,
                ssh_port=connect.PORT_SSH, ssh_key=None, transport="auto",
                dry_run=False, allow_write=False, lines=40, timeout=20.0)
    base.update(kw)
    return type("A", (), base)()


class FakeSession:
    """Stands in for Telnet or Ssh: records what was handed to the transport."""

    def __init__(self, alive=True):
        self.sent, self._alive, self.closed = [], alive, False

    def cmd(self, line, timeout=20.0, max_lines=40):
        self.sent.append(line)
        return ["ok"], ""

    def cmd_stream(self, line, timeout=20.0):
        self.sent.append(line)
        return True

    def alive(self):
        return self._alive

    def close(self):
        self.closed = True


def quiet(fn, *a, **kw):
    """Call something that prints guard chatter, without polluting test output."""
    with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


HALT_TRIGGERS = [
    "cp /mnt/hbuser/x /dev/fs0p3",
    "cp /mnt/hbuser/x /dev/fs0",
    "dd if=/mnt/hbuser/x of=/dev/fs0p3",
    "flashit -v /dev/fs0",
    "devf-generic /dev/fs0",
    "mkqnx6fs /dev/fs0p3",
    "chkfsys /dev/fs0p3",
    "chkqnx6fs /dev/fs0p3",
    "mount -uw /mnt/EFS_RO",
    "mount -u -w /mnt/EFS_RO",
    "slay CicHighEceUsaRoot",
    "kill CicHighEceUsaRoot",
    "kill HmiMain",
    "rm -rf /mnt/HBpersistence",
    "cp /mnt/hbuser/x /mnt/EFS_RO/x",
    "reboot",
    "shutdown",
    "poweroff",
]


class KeyFile:
    """A throwaway 0600 key file, so ssh_key_ready() has something real to stat."""

    def __init__(self, mode=0o600):
        self.dir = tempfile.mkdtemp(prefix="cickey-")
        self.path = os.path.join(self.dir, "cic_client_ed25519")
        with open(self.path, "w") as fh:
            fh.write("not a real key\n")
        os.chmod(self.path, mode)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        shutil.rmtree(self.dir, ignore_errors=True)


class TestHost(unittest.TestCase):
    """what differs between macOS and Linux"""
    def test_nc_timeout(self):
        with mock.patch.object(connect, "MACOS", True):
            self.assertEqual(connect.nc_argv("h", 23, 6.0), [connect.NC, "-G", "6", "h", "23"])
            self.assertEqual(connect.nc_argv("h", 23, 2.0, "-z"), [connect.NC, "-G", "2", "-z", "h", "23"])
        with mock.patch.object(connect, "MACOS", False):
            self.assertEqual(connect.nc_argv("h", 23, 6.0), [connect.NC, "h", "23"])      # -w would end an idle session
            self.assertEqual(connect.nc_argv("h", 23, 2.0, "-z"), [connect.NC, "-w", "2", "-z", "h", "23"])

    def test_linux_finds_the_cable(self):
        out = ("1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever\n"
               "3: enx00e04c    inet 169.254.7.8/16 brd 169.254.255.255 scope link enx00e04c\\       valid_lft forever\n")
        with mock.patch.object(connect, "MACOS", False), mock.patch.object(connect, "local_output", return_value=out):
            self.assertEqual(connect.link_local_iface(), "enx00e04c")
        with mock.patch.object(connect, "MACOS", False), mock.patch.object(connect, "local_output", return_value=""):
            self.assertIsNone(connect.iface_ipv4(None))


class TestSelection(unittest.TestCase):
    def test_auto_picks_ssh_when_key_ready_and_probe_ok(self):
        with KeyFile() as key:
            choice, why = connect.select_transport("auto", key, lambda: True)
        self.assertEqual(choice, "ssh", why)

    def test_auto_falls_back_when_probe_fails(self):
        with KeyFile() as key:
            choice, why = connect.select_transport("auto", key, lambda: False)
        self.assertEqual(choice, "telnet", why)
        self.assertIn("probe failed", why)

    def test_auto_falls_back_when_key_missing_and_never_probes(self):
        calls = []

        def probe():
            calls.append(1)
            return True

        choice, why = connect.select_transport("auto", "/nonexistent/key", probe)
        self.assertEqual(choice, "telnet")
        self.assertEqual(calls, [], "a missing key must not trigger a connection")

    def test_world_readable_key_is_rejected(self):
        with KeyFile(mode=0o644) as key:
            choice, why = connect.select_transport("auto", key, lambda: True)
            self.assertEqual(choice, "telnet")
            self.assertIn("0600", why)
            with self.assertRaises(SystemExit):
                connect.select_transport("ssh", key, lambda: True)

    def test_forced_ssh_without_key_exits(self):
        with self.assertRaises(SystemExit):
            connect.select_transport("ssh", "/nonexistent/key", lambda: True)

    def test_forced_ssh_with_failed_probe_exits(self):
        with KeyFile() as key:
            with self.assertRaises(SystemExit):
                connect.select_transport("ssh", key, lambda: False)

    def test_forced_telnet_ignores_a_good_key(self):
        calls = []
        with KeyFile() as key:
            choice, _ = connect.select_transport(
                "telnet", key, lambda: calls.append(1) or True)
        self.assertEqual(choice, "telnet")
        self.assertEqual(calls, [])

    def test_broken_probe_is_a_failed_probe(self):
        def boom():
            raise OSError("no route to host")

        with KeyFile() as key:
            choice, why = connect.select_transport("auto", key, boom)
        self.assertEqual(choice, "telnet")
        self.assertIn("no route to host", why)

    def test_open_session_auto_returns_ssh_and_never_reads_the_password(self):
        with KeyFile() as key, \
                mock.patch.object(connect, "ssh_probe", return_value=True), \
                mock.patch.object(connect, "credentials",
                                  side_effect=AssertionError("SSH must not need a password")):
            s = quiet(connect.open_session, args(ssh_key=key))
        self.assertIsInstance(s, connect.Ssh)
        self.assertEqual(s.key, key)

    def test_dry_run_preview_needs_no_network(self):
        with KeyFile() as key, \
                mock.patch.object(connect, "ssh_probe",
                                  side_effect=AssertionError("no network in --dry-run")):
            choice, why = connect.transport_preview(args(ssh_key=key))
        self.assertEqual(choice, "ssh")
        self.assertIn("probe not run", why)


class TestSshInvocation(unittest.TestCase):
    def test_argv_carries_batchmode_and_host_key_options(self):
        argv = connect.ssh_argv("root", connect.HOST, connect.PORT_SSH,
                                "/k", "/bin/ls /mnt")
        self.assertEqual(argv[0], "/usr/bin/ssh")
        self.assertIn("BatchMode=yes", argv)
        self.assertIn("StrictHostKeyChecking=no", argv)
        self.assertIn("UserKnownHostsFile=/dev/null", argv)
        self.assertIn("ConnectTimeout=10", argv)
        self.assertEqual(argv[argv.index("-i") + 1], "/k")
        self.assertEqual(argv[-2], f"root@{connect.HOST}")
        self.assertEqual(argv[-1], "/bin/ls /mnt")

    def test_cmd_runs_usr_bin_ssh_with_the_same_options(self):
        seen = {}

        def fake_run(argv, **kw):
            seen["argv"], seen["kw"] = argv, kw
            return subprocess.CompletedProcess(argv, 0, b"hello\n", None)

        s = connect.Ssh(connect.HOST, connect.PORT_SSH, "root", "/k")
        with mock.patch.object(connect.subprocess, "run", side_effect=fake_run):
            lines, warn = s.cmd("/usr/bin/pidin", timeout=7.0)
        self.assertEqual(lines, ["hello"])
        self.assertEqual(warn, "")
        self.assertEqual(seen["argv"][0], "/usr/bin/ssh")
        self.assertIn("BatchMode=yes", seen["argv"])
        self.assertIn("/usr/bin/pidin", seen["argv"])
        self.assertEqual(seen["kw"]["timeout"], 7.0)

    def test_ssh_exit_255_marks_the_session_dead(self):
        s = connect.Ssh(connect.HOST, connect.PORT_SSH, "root", "/k")
        with mock.patch.object(connect.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 255, b"", None)):
            _, warn = s.cmd("/bin/ls /mnt")
        self.assertFalse(s.alive())
        self.assertIn("255", warn)

    def test_probe_returns_false_on_failure_and_timeout(self):
        with mock.patch.object(connect.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 255, b"", None)):
            self.assertFalse(connect.ssh_probe(connect.HOST, 22, "root", "/k"))
        with mock.patch.object(connect.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired([], 8)):
            self.assertFalse(connect.ssh_probe(connect.HOST, 22, "root", "/k"))
        with mock.patch.object(connect.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 0, b"cic-probe\n", None)):
            self.assertTrue(connect.ssh_probe(connect.HOST, 22, "root", "/k"))


class TestGuardIsShared(unittest.TestCase):
    """The guard must behave identically for SSH and telnet -- same code path."""

    def test_every_halt_trigger_is_refused_on_both_transports(self):
        for cmd in HALT_TRIGGERS:
            for write in (False, True):
                with self.subTest(cmd=cmd, allow_write=write):
                    ok, why = connect.guard(cmd, write)
                    self.assertFalse(ok, f"{cmd!r} was allowed (allow_write={write})")
                    self.assertIn("REFUSED", why)

    def test_refusals_never_reach_either_transport(self):
        for name, session in (("ssh", FakeSession()), ("telnet", FakeSession())):
            a = args(allow_write=True)      # even the permissive flag must not ship these
            rc = quiet(connect.dispatch, a, session, HALT_TRIGGERS)
            self.assertEqual(rc, 2, name)
            self.assertEqual(session.sent, [], f"{name} was sent a halt trigger")
            self.assertTrue(session.closed is False)   # dispatch does not close

    def test_allowed_commands_reach_both_transports(self):
        for name, session in (("ssh", FakeSession()), ("telnet", FakeSession())):
            rc = quiet(connect.dispatch, args(), session, ["/bin/ls /mnt/hbuser"])
            self.assertEqual(rc, 0, name)
            self.assertEqual(session.sent, ["/bin/ls /mnt/hbuser"], name)

    def test_pipeline_filtering_still_happens_before_the_transport(self):
        s = FakeSession()
        quiet(connect.dispatch, args(), s, ["/usr/bin/pidin | /bin/grep x"])
        self.assertEqual(s.sent, ["/usr/bin/pidin"])


class TestGateG1(unittest.TestCase):
    """--gate G1 lifts R6 for exactly two commands, and nothing else."""

    ALLOWED = ["slay -h HmiMain", "slay -u HmiMain", "/bin/slay -h HmiMain"]
    STILL_REFUSED = ["slay HmiMain", "slay -9 HmiMain", "kill HmiMain",
                     "slay -h CicHighEceUsaRoot", "slay -h HmiMain CicHighEceUsaRoot",
                     "slay -h hmimain", "slay -h HmiMain ; slay CicHighEceUsaRoot"]

    def test_without_the_gate_suspend_is_refused(self):
        for cmd in self.ALLOWED:
            with self.subTest(cmd=cmd):
                self.assertFalse(connect.guard(cmd, True)[0])

    def test_gate_allows_only_suspend_and_resume(self):
        for cmd in self.ALLOWED:
            with self.subTest(cmd=cmd):
                ok, why = quiet(connect.guard, cmd, False, "G1")
                self.assertTrue(ok, why)

    def test_gate_does_not_lift_anything_else(self):
        for cmd in self.STILL_REFUSED + HALT_TRIGGERS:
            with self.subTest(cmd=cmd):
                ok, _ = quiet(connect.guard, cmd, True, "G1")
                self.assertFalse(ok, f"{cmd!r} passed with gate G1")

    def test_gate_reaches_the_transport_via_dispatch(self):
        s = FakeSession()
        rc = quiet(connect.dispatch, args(gate="G1"), s, ["slay -h HmiMain"])
        self.assertEqual(rc, 0)
        self.assertEqual(s.sent, ["slay -h HmiMain"])
        s2 = FakeSession()
        quiet(connect.dispatch, args(), s2, ["slay -h HmiMain"])
        self.assertEqual(s2.sent, [])


class TestFtpPutProcessGroup(unittest.TestCase):
    def test_kill_group_kills_the_shell_and_its_child(self):
        # `sleep 30 ; :` keeps a real shell alive with a child, like `sh -> nc`.
        p = subprocess.Popen(["/bin/sh", "-c", "sleep 30 ; :"],
                             start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pgid = os.getpgid(p.pid)
        ftpput.kill_group(p)
        self.assertIsNotNone(p.poll(), "shell survived kill_group")
        with self.assertRaises(ProcessLookupError):
            os.killpg(pgid, 0)            # no member of the group may remain
        p.wait(timeout=2)

    def test_data_channel_is_started_in_its_own_session(self):
        """The nc listener Popen call must pass start_new_session=True."""
        with open(os.path.join(PROBES, "ftp-put.py")) as fh:
            src = fh.read()
        m = re.search(r"Popen\(\[.*?NC.*?DATA_PORT.*?\]\s*,[^)]*"
                      r"start_new_session=True", src, re.S)
        self.assertIsNotNone(m, "nc data channel is not started in its own session")

    def test_device_and_boot_paths_are_refused_before_any_network(self):
        local = os.path.join(tempfile.mkdtemp(prefix="cicup-"), "f.bin")
        try:
            with open(local, "wb") as fh:
                fh.write(b"x")
            for remote in ("/dev/fs0p3", "/mnt/HBpersistence/x",
                           "/mnt/EFS_RO/x", "/mnt/logistics/x", "relative/path"):
                with self.subTest(remote=remote):
                    with self.assertRaises(SystemExit):
                        quiet(ftpput.main, ["ftp-put.py", local, remote])
        finally:
            shutil.rmtree(os.path.dirname(local), ignore_errors=True)

    def test_docstring_marks_the_tool_superseded(self):
        self.assertIn("SUPERSEDED", ftpput.__doc__)
        self.assertIn("scp", ftpput.__doc__)


if __name__ == "__main__":
    unittest.main(verbosity=2)
