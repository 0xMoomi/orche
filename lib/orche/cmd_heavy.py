"""`orche heavy [--exclusive] [--background] [--max-wait SECONDS] -- <command> [args...]`: run a heavy command
(a full test suite, a typecheck, a build, a pre-push verification) under the machine-wide heavy lock
(lib/orche/heavy.py), so that many units working at once never run more than a few of them together.

A cpu job (the default) shares the machine with at most `runner.heavy_slots` cpu jobs; `--exclusive` runs
alone (anything that measures time). `--background` runs the command at low priority. While it waits, one
stderr line says why (`orche heavy: waiting (cpu: all 2 slots busy)`), and a command that started after a
wait of a second or more says `orche heavy: started after waiting 42s`.

Exit: the command's own code (128+signal when a signal ended it); 128+signal when `orche heavy` itself got
SIGTERM, SIGINT or SIGHUP (the command's group is ended first); 75 when --max-wait passed before the lock was
free; 127 when the command cannot be started; 1 for a usage error or a lock directory that cannot be made.
`--dry-run` prints the class and the argv and runs nothing.
"""
import argparse
import shlex
import sys

from . import cli, config, heavy, paths, shell

USAGE = "orche heavy [--exclusive] [--background] [--max-wait SECONDS] -- <command> [args...]"


def _seconds(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of seconds: {text!r}") from None
    if value < 0 or value != value:
        raise argparse.ArgumentTypeError(f"not a number of seconds: {text!r}")
    return value


def register(subparsers):
    p = subparsers.add_parser(
        "heavy", usage=USAGE,
        help="run a heavy command (tests, typecheck, build) under the machine-wide lock",
        description="Run a heavy command under the machine-wide heavy lock: at most runner.heavy_slots cpu "
                    "jobs at once, an exclusive job alone. Exit: the command's code, 75 when --max-wait passed.")
    p.add_argument("--exclusive", action="store_true", help="run alone (anything that measures time)")
    p.add_argument("--background", action="store_true",
                   help="run at low priority (taskpolicy -b on macOS, nice -n 10 elsewhere)")
    p.add_argument("--max-wait", type=_seconds, metavar="SECONDS",
                   help="give up after waiting this long for the lock (exit 75); default: wait as long as needed")
    p.add_argument("command", nargs=argparse.REMAINDER, help="the command and its arguments, after --")
    p.set_defaults(func=cmd_heavy)


def _say(line) -> None:
    print(f"orche heavy: {line}", file=sys.stderr, flush=True)


def cmd_heavy(args) -> int:
    command = list(args.command)
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        return cli.fail(cli.EXIT_USER, f"heavy: no command given; usage: {USAGE}")
    kind = "exclusive" if args.exclusive else "cpu"
    cmd = heavy.argv(command, args.background)
    if args.dry_run:
        cli.dry(f"heavy {kind}: {shlex.join(cmd)}")
        return cli.EXIT_OK
    if shell.which(command[0]) is None:
        _say(f"cannot start {command[0]}: not found or not executable")
        return heavy.EXIT_NOT_STARTED
    cfg = config.load()
    directory, n = heavy.lock_dir(cfg), heavy.slot_count(cfg)
    try:
        heavy.ensure(directory, n)
    except OSError as exc:
        return cli.fail(cli.EXIT_USER, f"heavy: cannot prepare the lock directory {paths.tilde(directory)}: "
                                       f"{exc.strerror or exc}")
    with heavy.Supervisor() as sup:
        try:
            return _job(sup, cmd, directory, n, args.exclusive, heavy.Wait(args.max_wait, _say))
        except heavy.Interrupted as exc:      # raised once, by the first signal before the command started
            return 128 + exc.signum


def _job(sup, cmd, directory, n, exclusive, wait) -> int:
    try:
        held = heavy.acquire(directory, n, exclusive, wait)
    except heavy.GaveUp as exc:
        _say(f"gave up after waiting {int(wait.waited)}s ({exc.reason})")
        return heavy.EXIT_GAVE_UP
    except OSError as exc:
        return cli.fail(cli.EXIT_USER, f"heavy: cannot lock {paths.tilde(directory)}: {exc.strerror or exc}")
    try:
        if wait.reason is not None and wait.waited >= 1:
            _say(f"started after waiting {int(wait.waited)}s")
        try:
            return sup.run(cmd)
        except OSError as exc:
            _say(f"cannot start {cmd[0]}: {exc.strerror or exc}")
            return heavy.EXIT_NOT_STARTED
    finally:
        heavy.release(held)
