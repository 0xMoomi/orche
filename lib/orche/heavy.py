"""The heavy lock (`orche heavy`): at most a few heavy commands (test suites, typechecks, builds, pre-push
verifications) run at once on the machine, whoever starts them.

Two classes. A cpu job shares the machine with at most `runner.heavy_slots` cpu jobs; an exclusive job runs
alone. The lock directory holds empty files, created when missing and then only opened read-only, locked
with flock(2) in this order:

- exclusive: flock(.gate, EX), flock(.lock, EX), close .gate, run.
- cpu: flock(.cpu, SH) for the job's whole life, waiting included; one free slot by flock(.slotK, EX|NB),
  K = 1..N, a round a second; flock(.gate, EX), flock(.lock, SH), close .gate, run.

The gate makes a waiting exclusive job block new cpu jobs instead of starving behind them; a cpu job takes
its slot before the gate, so at most N slot holders ever contend with an exclusive job. The order and the
file names are a contract: a shell tool that takes the same locks with flock(1) cooperates with this one.

The locks belong to this process. The command runs as a child in its own session with no lock descriptor
(every descriptor here is non-inheritable, and the child starts with close_fds), so nothing it leaves
behind can keep a lock, and the kernel frees them all the moment this process ends or is killed.

The child is started with subprocess.Popen, as headless.spawn and queue/gate.py start theirs (shell.run
captures output and cannot hand the terminal, the process group or the signals over).
"""
import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import paths

LOCK, GATE, CPU = ".lock", ".gate", ".cpu"
DEFAULT_SLOTS = 2
EXIT_GAVE_UP = 75          # EX_TEMPFAIL: --max-wait passed before the locks were free
EXIT_NOT_STARTED = 127     # the command could not be started (the shell's code)
SLOT_ROUND_S = 1.0         # a cpu job tries every slot once a round
POLL_S = 0.1               # a wait with a deadline polls the lock; one without blocks in flock(2)
GRACE_S = 0.5              # a cpu job holds .gate only for an instant: a lock busy this long is a wait worth a line
KILL_WAIT_S = 5            # after a signal: SIGTERM to the command's group, SIGKILL to what is left this much later
SWEEP_WAIT_S = 2           # after the command exited: SIGTERM to its group's leftovers, SIGKILL this much later
SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)

EXCLUSIVE_WAIT = "exclusive: waiting for running jobs"
GATE_WAIT = "cpu: waiting for an exclusive job"


def slots_wait(n) -> str:
    return "cpu: the only slot is busy" if n == 1 else f"cpu: all {n} slots busy"


def lock_dir(cfg) -> Path:
    """$ORCHE_HEAVY_DIR, else config `runner.heavy_dir` when non-empty, else ORCHE_HOME/heavy."""
    env = os.environ.get("ORCHE_HEAVY_DIR")
    if env:
        return Path(env).expanduser()
    configured = (cfg.get("runner") or {}).get("heavy_dir") or ""
    return Path(configured).expanduser() if configured else paths.orche_home() / "heavy"


def slot_count(cfg) -> int:
    """`runner.heavy_slots` (a positive integer), else DEFAULT_SLOTS."""
    n = (cfg.get("runner") or {}).get("heavy_slots")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else DEFAULT_SLOTS


def names(n) -> list:
    return [LOCK, GATE, CPU] + [f".slot{k}" for k in range(1, n + 1)]


def ensure(directory: Path, n: int) -> None:
    """Create the lock directory and its empty files when missing; one that exists is never written (a
    sandbox that cannot write the directory still takes the locks). Raises OSError."""
    if not directory.is_dir():
        directory.mkdir(parents=True, exist_ok=True)
    for name in names(n):
        path = directory / name
        if not path.exists():
            os.close(os.open(path, os.O_WRONLY | os.O_CREAT, 0o644))


def argv(command, background, platform=None) -> list:
    """The argv that runs `command`: behind `taskpolicy -b` (macOS) or `nice -n 10` (elsewhere) when
    `background`."""
    if not background:
        return list(command)
    if (platform or sys.platform) == "darwin":
        return ["taskpolicy", "-b", *command]
    return ["nice", "-n", "10", *command]


class GaveUp(Exception):
    """The deadline passed before the locks were free; `reason` says what the job was waiting for."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Interrupted(Exception):
    """SIGTERM, SIGINT or SIGHUP arrived before the command started."""

    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


class Wait:
    """A job's wait: its deadline (None: none), when it began, and the first reason it had to wait, told
    once through `say(line)`."""

    def __init__(self, max_wait, say):
        self.began = time.monotonic()
        self.deadline = None if max_wait is None else self.began + max_wait
        self.reason = None
        self._say = say

    def busy(self, reason) -> None:
        if self.reason is None:
            self.reason = reason
            self._say(f"waiting ({reason})")

    def left(self):
        """Seconds to the deadline (None: no deadline; zero or less: it passed)."""
        return None if self.deadline is None else self.deadline - time.monotonic()

    @property
    def waited(self) -> float:
        return time.monotonic() - self.began


def _open(directory, name) -> int:
    return os.open(directory / name, os.O_RDONLY)      # non-inheritable (PEP 446)


def _try(fd, op) -> bool:
    try:
        fcntl.flock(fd, op | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def _take(fd, op, wait, reason) -> None:
    """flock `op` on fd. A lock still busy after GRACE_S is a wait: `reason` is told once, then the job
    blocks in flock(2) (no deadline) or polls to the deadline (GaveUp)."""
    quiet_until = time.monotonic() + GRACE_S
    while not _try(fd, op):
        left = wait.left()
        if left is not None and left <= 0:
            raise GaveUp(reason)
        if time.monotonic() >= quiet_until:
            wait.busy(reason)
            if left is None:
                fcntl.flock(fd, op)
                return
        time.sleep(POLL_S if left is None else min(POLL_S, left))


def _slot(directory, n, wait) -> int:
    """The descriptor of the first free slot, K = 1..N, a round every SLOT_ROUND_S."""
    while True:
        for k in range(1, n + 1):
            fd = _open(directory, f".slot{k}")
            if _try(fd, fcntl.LOCK_EX):
                return fd
            os.close(fd)
        wait.busy(slots_wait(n))
        left = wait.left()
        if left is not None and left <= 0:
            raise GaveUp(slots_wait(n))
        time.sleep(SLOT_ROUND_S if left is None else min(SLOT_ROUND_S, left))


def acquire(directory: Path, n: int, exclusive: bool, wait: Wait) -> list:
    """Take a job's locks in the protocol's order: the descriptors to keep while the command runs (closing
    them, or this process ending, frees the locks). Raises GaveUp past the deadline; Interrupted (from the
    signal handler) or OSError close what was taken."""
    held = []
    try:
        if exclusive:
            held.append(gate := _open(directory, GATE))
            _take(gate, fcntl.LOCK_EX, wait, EXCLUSIVE_WAIT)
            held.append(lock := _open(directory, LOCK))
            _take(lock, fcntl.LOCK_EX, wait, EXCLUSIVE_WAIT)
        else:
            held.append(cpu := _open(directory, CPU))
            _take(cpu, fcntl.LOCK_SH, wait, GATE_WAIT)
            held.append(_slot(directory, n, wait))
            held.append(gate := _open(directory, GATE))
            _take(gate, fcntl.LOCK_EX, wait, GATE_WAIT)
            held.append(lock := _open(directory, LOCK))
            _take(lock, fcntl.LOCK_SH, wait, GATE_WAIT)
        held.remove(gate)
        os.close(gate)
        return held
    except BaseException:
        release(held)
        raise


def release(held) -> None:
    for fd in held:
        try:
            os.close(fd)
        except OSError:
            pass
    held.clear()


def _killpg(pgid, sig) -> None:
    """Signal the command's process group; never our own."""
    if not pgid or pgid == os.getpgrp():
        return
    try:
        os.killpg(pgid, sig)
    except OSError:
        pass


def _group_alive(pgid) -> bool:
    try:
        os.killpg(pgid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def end_group(pgid, wait_s) -> None:
    """SIGTERM what is left of the group, SIGKILL whatever still lives `wait_s` later."""
    if not pgid or pgid == os.getpgrp() or not _group_alive(pgid):
        return
    _killpg(pgid, signal.SIGTERM)
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if not _group_alive(pgid):
            return
        time.sleep(0.05)
    _killpg(pgid, signal.SIGKILL)


class Supervisor:
    """`with Supervisor() as sup:` the first SIGTERM, SIGINT or SIGHUP before the command starts raises
    Interrupted (the flock or sleep in progress ends at once; later ones are only recorded); once `run`
    starts the command, a signal sends SIGTERM to its group and the first one sets the exit code. Main
    thread only; the previous handlers come back on exit."""

    def __init__(self):
        self.signum, self.at, self.pgid, self.running = None, None, None, False
        self._previous = {}

    def __enter__(self):
        for sig in SIGNALS:
            self._previous[sig] = signal.signal(sig, self._on_signal)
        return self

    def __exit__(self, *exc):
        for sig, handler in self._previous.items():
            signal.signal(sig, handler if handler is not None else signal.SIG_DFL)
        self._previous.clear()
        return False

    def _on_signal(self, signum, frame):
        first = self.signum is None
        if first:
            self.signum, self.at = signum, time.monotonic()
        if self.running:
            _killpg(self.pgid, signal.SIGTERM)
        elif first:
            raise Interrupted(signum)

    def run(self, cmd) -> int:
        """Start `cmd` in its own session with no inherited descriptor but stdin, stdout and stderr, wait for
        it, then end what is left of its group. Its exit code (128+signal when a signal ended it), or
        128+signal when this process got one. Raises OSError when it cannot start."""
        self.running = True
        proc = subprocess.Popen(cmd, start_new_session=True, close_fds=True)
        self.pgid = proc.pid
        if self.signum is not None:            # arrived while it was starting
            _killpg(proc.pid, signal.SIGTERM)
        killed = False
        while True:
            try:
                proc.wait(timeout=POLL_S)
                break
            except subprocess.TimeoutExpired:
                if self.signum is not None and not killed and time.monotonic() - self.at >= KILL_WAIT_S:
                    _killpg(proc.pid, signal.SIGKILL)
                    killed = True
        if self.signum is not None:
            end_group(proc.pid, max(0.0, self.at + KILL_WAIT_S - time.monotonic()))
            return 128 + self.signum
        end_group(proc.pid, SWEEP_WAIT_S)
        code = proc.returncode
        return code if code >= 0 else 128 - code
