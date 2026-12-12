"""`orche heavy` (lib/orche/heavy.py, lib/orche/cmd_heavy.py): the machine-wide lock for heavy commands.

Every job runs the real CLI in a child process against a temporary lock directory (ORCHE_HEAVY_DIR). The
commands are small Python scripts that leave marker files; the tests wait on markers and stderr lines with a
deadline, never on a fixed sleep, so a loaded machine only makes them slower."""
import fcntl
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

import support
from orche import heavy

ORCHE = [sys.executable, str(support.ROOT / "bin" / "orche.py")]
DEADLINE_S = 30
# A job's command: records its pid, then `<name>.start`, holds until `<name>.release` (or `ALL.release`)
# exists, then records `<name>.end` and exits 0. A SIGTERM records `<name>.term` and exits 143.
HOLD = """\
import os, signal, sys, time
from pathlib import Path
marks, name = Path(sys.argv[1]), sys.argv[2]
def term(signum, frame):
    (marks / (name + ".term")).touch()
    os._exit(128 + signum)
signal.signal(signal.SIGTERM, term)
(marks / (name + ".pid")).write_text(str(os.getpid()))
(marks / (name + ".start")).touch()
deadline = time.monotonic() + 120
while time.monotonic() < deadline and not any((marks / n).exists() for n in (name + ".release", "ALL.release")):
    time.sleep(0.02)
(marks / (name + ".end")).touch()
"""
# A command that leaves two sleepers behind, both inheriting every descriptor it has but stdin, stdout and
# stderr (the test reads those to their end): one in its process group and one in a session of its own (a
# daemon); it records their pids and its descriptors open on a lock file (there may be none).
LEAVE = """\
import json, os, subprocess, sys
from pathlib import Path
marks, locks = Path(sys.argv[1]), Path(sys.argv[2])
inodes = {(st.st_dev, st.st_ino) for st in (p.stat() for p in locks.iterdir())}
held = []
for fd in range(3, 1024):
    try:
        st = os.fstat(fd)
    except OSError:
        continue
    if (st.st_dev, st.st_ino) in inodes:
        held.append(fd)
sleeper = [sys.executable, "-c", "import time; time.sleep(120)"]
quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": False}
kid = subprocess.Popen(sleeper, **quiet)
daemon = subprocess.Popen(sleeper, start_new_session=True, **quiet)
(marks / "leave.json").write_text(json.dumps({"kid": kid.pid, "daemon": daemon.pid, "held": held}))
"""


def alive(pid) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class HeavyCase(support.TempHomeCase):
    def setUp(self):
        super().setUp()
        self.locks = self.home / "heavy-locks"
        self.marks = self.home / "marks"
        self.marks.mkdir()
        (self.home / "hold.py").write_text(HOLD)
        (self.home / "leave.py").write_text(LEAVE)
        os.environ["ORCHE_HEAVY_DIR"] = str(self.locks)     # TempHomeCase drops every ORCHE_* at tearDown
        self.procs, self.strays = [], []

    def tearDown(self):
        (self.marks / "ALL.release").touch()
        for proc in self.procs:
            try:
                proc.wait(timeout=DEADLINE_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        for pid in self.strays:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        super().tearDown()

    def slots(self, n):
        cfg = support.no_wake({"runner": {"heavy_slots": n}})
        (self.home / "config.json").write_text(json.dumps(cfg))

    def hold(self, name):
        return [sys.executable, str(self.home / "hold.py"), str(self.marks), name]

    def start(self, name, *flags):
        """Start `orche heavy [flags] -- <hold name>` in the background, its stderr in marks/<name>.err."""
        with open(self.marks / f"{name}.err", "w") as err:
            proc = subprocess.Popen([*ORCHE, "heavy", *flags, "--", *self.hold(name)], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=err)
        self.procs.append(proc)
        return proc

    def heavy(self, *argv, timeout=DEADLINE_S):
        return subprocess.run([*ORCHE, "heavy", *argv], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=timeout)

    def until(self, check, what, timeout=DEADLINE_S):
        deadline = time.monotonic() + timeout
        while not check():
            if time.monotonic() > deadline:
                self.fail(f"timed out waiting for {what}")
            time.sleep(0.02)

    def mark(self, name, kind):
        return (self.marks / f"{name}.{kind}").exists()

    def started(self, name):
        self.until(lambda: self.mark(name, "start"), f"{name} to start")

    def release(self, name):
        (self.marks / f"{name}.release").touch()

    def err(self, name):
        return (self.marks / f"{name}.err").read_text()

    def waits(self, name, reason):
        self.until(lambda: f"orche heavy: waiting ({reason})" in self.err(name), f"{name} to wait ({reason})")

    def done(self, proc):
        return proc.wait(timeout=DEADLINE_S)


class ExitCodeTest(HeavyCase):
    def test_the_commands_own_exit_code_and_128_plus_its_signal(self):
        for script, code in (("pass", 0), ("raise SystemExit(3)", 3),
                             ("import os, signal; os.kill(os.getpid(), signal.SIGKILL)", 128 + signal.SIGKILL)):
            res = self.heavy("--", sys.executable, "-c", script)
            self.assertEqual(res.returncode, code, script)
            self.assertEqual(res.stderr, "", script)

    def test_output_and_arguments_pass_through_without_a_double_dash_too(self):
        res = self.heavy(sys.executable, "-c", "import sys; print(sys.argv[1:])", "--exclusive", "x")
        self.assertEqual((res.returncode, res.stdout), (0, "['--exclusive', 'x']\n"))

    def test_usage_errors(self):
        for argv in ((), ("--",), ("--max-wait", "-1", "--", "true"), ("--max-wait", "soon", "--", "true")):
            res = self.heavy(*argv)
            self.assertEqual(res.returncode, 1, argv)
        self.assertIn("no command given; usage: orche heavy", self.heavy("--").stderr)

    def test_a_missing_command_exits_127_before_any_lock(self):
        res = self.heavy("--", "orche-no-such-command")
        self.assertEqual(res.returncode, 127)
        self.assertEqual(res.stderr, "orche heavy: cannot start orche-no-such-command: not found or not executable\n")
        self.assertFalse(self.locks.exists())


class SlotTest(HeavyCase):
    def test_one_slot_runs_two_cpu_jobs_one_after_the_other(self):
        self.slots(1)
        a = self.start("a")
        self.started("a")
        b = self.start("b")
        self.waits("b", "cpu: the only slot is busy")
        self.assertFalse(self.mark("b", "start"))
        self.release("a")
        self.started("b")
        self.assertTrue(self.mark("a", "end"))       # a had ended before b began
        self.release("b")
        self.assertEqual((self.done(a), self.done(b)), (0, 0))

    def test_two_slots_run_two_cpu_jobs_together(self):
        self.slots(2)
        a, b = self.start("a"), self.start("b")
        self.started("a")
        self.started("b")
        self.assertFalse(self.mark("a", "end") or self.mark("b", "end"))   # both run at once
        self.release("a")
        self.release("b")
        self.assertEqual((self.done(a), self.done(b)), (0, 0))
        self.assertNotIn("slot", self.err("a") + self.err("b"))     # neither waited for a slot

    def test_an_exclusive_job_runs_alone_and_a_cpu_job_behind_it_waits(self):
        self.slots(2)
        a = self.start("a")
        self.started("a")
        x = self.start("x", "--exclusive")
        self.waits("x", heavy.EXCLUSIVE_WAIT)
        self.assertFalse(self.mark("x", "start"))
        b = self.start("b")                          # a free slot, but the exclusive job waits at the gate
        self.waits("b", heavy.GATE_WAIT)
        self.assertFalse(self.mark("b", "start"))
        self.release("a")
        self.started("x")
        self.assertTrue(self.mark("a", "end"))
        self.assertFalse(self.mark("b", "start"))
        self.release("x")
        self.started("b")
        self.assertTrue(self.mark("x", "end"))
        self.release("b")
        self.assertEqual([self.done(p) for p in (a, x, b)], [0, 0, 0])

    def test_an_exclusive_job_holds_off_a_cpu_job_that_comes_later(self):
        x = self.start("x", "--exclusive")
        self.started("x")
        b = self.start("b")
        self.waits("b", heavy.GATE_WAIT)
        self.assertFalse(self.mark("b", "start"))
        self.release("x")
        self.started("b")
        self.assertTrue(self.mark("x", "end"))
        self.release("b")
        self.assertEqual((self.done(x), self.done(b)), (0, 0))


class WaitTest(HeavyCase):
    def test_max_wait_gives_up_with_75(self):
        self.slots(1)
        a = self.start("a")
        self.started("a")
        began = time.monotonic()
        res = self.heavy("--max-wait", "1", "--", *self.hold("late"))
        self.assertEqual(res.returncode, heavy.EXIT_GAVE_UP)
        self.assertGreaterEqual(time.monotonic() - began, 1)
        self.assertRegex(res.stderr, r"^orche heavy: waiting \(cpu: the only slot is busy\)\n"
                                     r"orche heavy: gave up after waiting \d+s \(cpu: the only slot is busy\)\n$")
        self.assertFalse(self.mark("late", "start"))
        self.release("a")
        self.assertEqual(self.done(a), 0)

    def test_one_waiting_line_then_started_after_waiting(self):
        self.slots(1)
        a = self.start("a")
        self.started("a")
        b = self.start("b")
        self.waits("b", "cpu: the only slot is busy")
        seen = time.monotonic()
        self.until(lambda: time.monotonic() - seen >= 1.2, "b to have waited over a second")
        self.release("a")
        self.started("b")
        self.release("b")
        self.assertEqual((self.done(a), self.done(b)), (0, 0))
        lines = self.err("b").splitlines()
        self.assertEqual(lines[0], "orche heavy: waiting (cpu: the only slot is busy)")
        self.assertRegex(lines[1], r"^orche heavy: started after waiting \d+s$")
        self.assertEqual(len(lines), 2)
        self.assertEqual(self.err("a"), "")         # no wait, no line

    def test_a_signal_while_waiting_ends_the_wait_at_once(self):
        self.slots(1)
        a = self.start("a")
        self.started("a")
        b = self.start("b")
        self.waits("b", "cpu: the only slot is busy")
        b.send_signal(signal.SIGTERM)
        self.assertEqual(self.done(b), 128 + signal.SIGTERM)
        self.assertFalse(self.mark("b", "start"))
        self.release("a")
        self.assertEqual(self.done(a), 0)


    def test_a_lock_busy_only_for_an_instant_is_no_wait(self):
        """Two cpu jobs at once may meet on .gate for an instant: no `waiting for an exclusive job` line."""
        heavy.ensure(self.locks, 2)
        other, mine = (os.open(self.locks / heavy.GATE, os.O_RDONLY) for _ in range(2))
        self.addCleanup(os.close, mine)
        fcntl.flock(other, fcntl.LOCK_EX)
        threading.Timer(0.05, os.close, (other,)).start()
        said = []
        wait = heavy.Wait(None, said.append)
        heavy._take(mine, fcntl.LOCK_EX, wait, heavy.GATE_WAIT)
        self.assertEqual((said, wait.reason), ([], None))


class ChildTest(HeavyCase):
    def test_leftovers_keep_no_lock_and_the_group_is_ended(self):
        self.slots(1)
        res = self.heavy("--", sys.executable, str(self.home / "leave.py"), str(self.marks), str(self.locks))
        self.assertEqual(res.returncode, 0, res.stderr)
        left = json.loads((self.marks / "leave.json").read_text())
        self.strays += [left["kid"], left["daemon"]]
        self.assertEqual(left["held"], [])          # the command saw no lock descriptor
        again = self.heavy("--max-wait", "0", "--", sys.executable, "-c", "pass")
        self.assertEqual((again.returncode, again.stderr), (0, ""))   # the slot is free at once
        self.until(lambda: not alive(left["kid"]), "the leftover in the command's group to be gone", timeout=10)
        self.assertTrue(alive(left["daemon"]))      # out of reach in its own session, yet it holds nothing

    def test_sigterm_ends_the_command_and_frees_the_lock(self):
        self.slots(1)
        a = self.start("a")
        self.started("a")
        pid = int((self.marks / "a.pid").read_text())
        a.send_signal(signal.SIGTERM)
        self.assertEqual(self.done(a), 128 + signal.SIGTERM)
        self.until(lambda: not alive(pid), "the command to be gone", timeout=10)
        self.assertTrue(self.mark("a", "term"))       # its group got SIGTERM (not only the SIGKILL that follows)
        self.assertFalse(self.mark("a", "end"))
        res = self.heavy("--max-wait", "0", "--", sys.executable, "-c", "pass")
        self.assertEqual((res.returncode, res.stderr), (0, ""))

    def test_end_group_kills_what_ignores_sigterm(self):
        ready = self.marks / "ready"
        code = ("import signal, time, pathlib, sys; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "pathlib.Path(sys.argv[1]).touch(); time.sleep(120)")
        proc = subprocess.Popen([sys.executable, "-c", code, str(ready)], start_new_session=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.until(ready.exists, "the child to ignore SIGTERM")
        heavy.end_group(proc.pid, 0.3)
        self.assertEqual(proc.wait(timeout=DEADLINE_S), -signal.SIGKILL)


class InteropTest(HeavyCase):
    def test_a_plain_flock_holder_of_the_lock_blocks_a_cpu_job(self):
        heavy.ensure(self.locks, 2)
        fd = os.open(self.locks / heavy.LOCK, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            b = self.start("b")
            self.waits("b", heavy.GATE_WAIT)
            self.assertFalse(self.mark("b", "start"))
        finally:
            os.close(fd)
        self.started("b")
        self.release("b")
        self.assertEqual(self.done(b), 0)

    def test_read_only_lock_files_still_lock(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores file modes")
        heavy.ensure(self.locks, 2)
        for path in self.locks.iterdir():
            path.chmod(0o444)
        self.locks.chmod(0o555)
        try:
            res = self.heavy("--", sys.executable, "-c", "pass")
        finally:
            self.locks.chmod(0o755)
        self.assertEqual((res.returncode, res.stderr), (0, ""))


class SetupTest(HeavyCase):
    def test_lock_dir_env_then_config_then_home(self):
        self.assertEqual(heavy.lock_dir({"runner": {"heavy_dir": "/elsewhere"}}), self.locks)
        del os.environ["ORCHE_HEAVY_DIR"]
        self.assertEqual(heavy.lock_dir({"runner": {"heavy_dir": "~/shared-heavy"}}), Path.home() / "shared-heavy")
        self.assertEqual(heavy.lock_dir({"runner": {"heavy_dir": ""}}), self.home / "heavy")
        self.assertEqual(heavy.lock_dir({}), self.home / "heavy")

    def test_slot_count_and_the_files(self):
        self.assertEqual([heavy.slot_count(c) for c in ({}, {"runner": {"heavy_slots": 3}},
                                                        {"runner": {"heavy_slots": 0}},
                                                        {"runner": {"heavy_slots": "4"}})], [2, 3, 2, 2])
        from orche import config
        self.assertEqual((config.DEFAULTS["runner"]["heavy_slots"], config.DEFAULTS["runner"]["heavy_dir"]), (2, ""))
        heavy.ensure(self.locks, 3)
        self.assertEqual(sorted(p.name for p in self.locks.iterdir()),
                         [".cpu", ".gate", ".lock", ".slot1", ".slot2", ".slot3"])
        self.assertTrue(all(p.stat().st_size == 0 for p in self.locks.iterdir()))

    def test_background_argv_by_platform(self):
        cmd = ["make", "test"]
        self.assertEqual(heavy.argv(cmd, False, "darwin"), cmd)
        self.assertEqual(heavy.argv(cmd, True, "darwin"), ["taskpolicy", "-b", "make", "test"])
        self.assertEqual(heavy.argv(cmd, True, "linux"), ["nice", "-n", "10", "make", "test"])

    def test_dry_run_prints_the_argv_and_runs_nothing(self):
        res = subprocess.run([*ORCHE, "--dry-run", "heavy", "--exclusive", "--background", "--", "make", "test"],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=DEADLINE_S)
        want = shlex.join(heavy.argv(["make", "test"], True))
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", f"[dry-run] heavy exclusive: {want}\n"))
        self.assertFalse(self.locks.exists())


if __name__ == "__main__":
    unittest.main()
