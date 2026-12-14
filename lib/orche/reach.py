"""An unreachable Main: consecutive failed wakes and deliveries of one Main session.

`orche nudge` and `orche deliver` record each attempt's state on a Main (record): a failed state (deliver.FAILED
but `locked`, which is another attempt holding the pane, not a failure of it) adds one to
`inbox/<main-p>/.unreachable` {fails, since, reason, logged}; `nudged` or `queued` clears it; any other state
(busy, user-typing, nothing-pending, ...) leaves it. On the FAILS-th failure in a row one events line
`unreachable session=<s> fails=<n> since=<iso> reason=<state>` (reason `wrapped` when the screen was wider than
Orca's view); once it was logged, the next `nudged` or `queued` logs `reachable session=<s>`. Both lines are a
contract (an add-on greps them).

While logged, the project's status card, status line, Staff card line and daily brief show it as a wait on the
owner (owner_wait, through project.blocked), with LINE.
"""
from . import inbox, log, units, util

STATE = ".unreachable"
FAILS = 3
CLEARS = ("nudged", "queued")
NOT_COUNTED = ("locked",)
LINE = ("Main {session} cannot be woken since {hhmm} ({reason}): open its pane in Orca, or restart it "
        "(its conversation is kept).")


def _path(session):
    return inbox.box(session) / STATE


def read(session):
    """The session's record, or None (also when unreadable)."""
    try:
        return util.read_dict(_path(session))
    except (OSError, ValueError):
        return None


def record(session, state, failed, reason=None) -> None:
    """One attempt on Main `session` ended `state`; `failed`: the states that count (deliver.FAILED);
    `reason` overrides the state as the logged reason (`wrapped`). Never raises."""
    try:
        rec = read(session) or {}
        if state in CLEARS:
            if rec:
                _path(session).unlink(missing_ok=True)
                if rec.get("logged"):
                    log.log("events", f"reachable session={session}")
            return
        if state not in failed or state in NOT_COUNTED:
            return
        fails = int(rec.get("fails") or 0) + 1
        rec = {"fails": fails, "since": rec.get("since") or units.iso(units.now()), "reason": reason or state,
               "logged": bool(rec.get("logged"))}
        if fails >= FAILS and not rec["logged"]:
            rec["logged"] = True
            log.log("events", f"unreachable session={session} fails={fails} since={rec['since']} reason={rec['reason']}")
        util.write_json(_path(session), rec)
    except (OSError, ValueError, TypeError) as exc:
        log.log("hooks", f"reach: cannot record {session}: {type(exc).__name__}: {exc}")


def owner_wait(key, now=None):
    """Project `key`'s Main as a wait on the owner (project.blocked's row shape, status `unreachable`) while its
    unreachable line was logged, else None."""
    session = f"main-{key}"
    try:
        rec = read(session)
    except ValueError:
        return None
    if not rec or not rec.get("logged"):
        return None
    since = units.parse_iso(rec.get("since"))
    now = now or units.now()
    hhmm = units.hhmm(since)
    return {"unit": session, "status": "unreachable", "since": hhmm,
            "minutes": int((now - since).total_seconds() // 60) if since else 0, "waits_for": "owner",
            "ask": LINE.format(session=session, hhmm=hhmm, reason=rec.get("reason") or "?")}
