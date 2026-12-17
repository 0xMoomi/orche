"""Orche runs a gated done's VERIFY itself (R-DISPATCH-9a): once donegate.after_run passes on a new
commit, the brief's VERIFY commands go through the merge queue's own selection and runner
(queue/gate.py: `gate.steps`, only steps whose first token is a file tracked in the commit, and
`gate.run`), in the worker's worktree, under one cpu slot of the heavy lock (heavy.py, as `orche heavy`
takes one) and the queue's time budget (`queue.timeout_s`). No tracked step: nothing runs. The merge
queue still runs its own gate on the merged result."""
import shlex

from .. import config, heavy, log, paths, units

TAIL_LINES = 30


def _commands(verify):
    """The brief's VERIFY commands (the queue's verify_cmds), loaded here: queue/ imports runs."""
    from ..queue import verify_cmds
    return verify_cmds(verify)


def _names_ci(cmds, ci) -> bool:
    for cmd in cmds:
        try:
            argv = shlex.split(str(cmd))
        except ValueError:
            continue
        if argv and argv[0].removeprefix("./") == ci:
            return True
    return False


def steps(worktree, head, verify) -> list:
    """[(name, argv)]: gate.steps on `head` for the brief's VERIFY commands; ci.sh only when VERIFY names it
    (the queue adds it to every gate; here only the brief's own steps run)."""
    from ..queue import gate
    cmds = _commands(verify)
    if not cmds:
        return []
    out = gate.steps(worktree, head, cmds)
    if out and out[0][0] == gate.CI and not _names_ci(cmds, gate.CI):
        out = out[1:]
    return out


def log_path(unit, tag):
    folder = paths.orche_home() / "runner" / "verify"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{str(tag or unit).replace('/', '_')}.log"


def check(job, head, verify, cfg, tag=None):
    """None when VERIFY passes, has no tracked step, or cannot be run here (a log line: the queue's gate still
    runs); else {"step", "code", "result", "tail", "log"} for the step that stopped it."""
    st = steps(job.worktree, head, verify)
    if not st:
        return None
    from ..queue import gate
    timeout_s = max(1, units.num((cfg.get("queue") or {}).get("timeout_s"), config.DEFAULTS["queue"]["timeout_s"]))
    directory, n = heavy.lock_dir(cfg), heavy.slot_count(cfg)
    say = lambda line: log.log("hooks", f"runner: {job.unit}: VERIFY {line}")   # noqa: E731
    try:
        heavy.ensure(directory, n)
        held = heavy.acquire(directory, n, False, heavy.Wait(timeout_s, say))
    except (heavy.GaveUp, OSError) as exc:
        log.log("hooks", f"runner: {job.unit}: VERIFY not run ({type(exc).__name__}: {exc}); the queue's gate still runs")
        return None
    try:
        g = gate.run(job.worktree, st, env_=gate.env(), timeout_s=timeout_s, log=log_path(job.unit, tag))
    finally:
        heavy.release(held)
    log.log("hooks", f"runner: {job.unit}: VERIFY {g['result']} ({g['gate']}, {g['secs']}s)")
    if g["result"] == "green":
        return None
    return {"step": g["step"], "code": g["code"], "result": g["result"], "tail": gate.tail(g["log"], TAIL_LINES),
            "log": g["log"]}


def gap(failed) -> str:
    """The done-gate gap line of a failed VERIFY."""
    how = "timed out" if failed["result"] == "timeout" else f"exit {failed['code']}"
    return f"VERIFY failed: `{failed['step']}` {how}"


def prompt_tail(failed) -> str:
    """What the finishing continuation's prompt adds: the failing step and the tail of its output."""
    return (f"\n\nOrche ran your VERIFY after your commit and `{failed['step']}` failed. Its output, last lines:\n"
            f"```\n{failed['tail']}\n```\nFix the cause, commit, and run VERIFY again before your STATUS line.")
