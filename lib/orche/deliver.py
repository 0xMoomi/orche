"""Waking a pane, detached from every hook: `orche nudge <session>` (the wake) and
`orche deliver <unit>` (a dispatched brief). No hook calls Orca to type (ruling 2).

Both first wake by file (`_by_file`, lib/orche/watch.py): a target whose WATCH record names its Claude
session gets its wake file written, which its FileChanged hook turns into a turn (idle) or a delivery at the
next tool boundary (busy or waiting in `claude agents --json`: `queued`). An idle or unlisted session that
shows no sign of taking it within WAKE_WAIT_S loses its WATCH record and is typed into as below; a target
without the record is typed into as below. The report-due reminder (`remind`) is always typed.

A waking pointer posted to a session starts `orche nudge <session>` (inbox.wake). The nudger holds
`inbox/<session>/.wake.lock`; with a WATCH record it wakes by file after the quiet window. Otherwise it
types the fixed WAKE_TEXT only when a waking pointer is still
pending, the pane's agent is idle (`orca terminal wait --for tui-idle`: status running, no
blockedReason, satisfied) and the composer is empty (`orca terminal read --screen`: `_composer`). Into
Main (a person types there) it first waits until the pane printed nothing for ACTIVE_S (`_hold`), and
types only into a composer the screen shows empty. The `.nudged`
marker is written before the send and removed when the send fails (a receipt without a proven
turn start counts as failed: `_receipt`); the prompt hook removes it after it drains, when the
wake (or any prompt) arrives. A draft that is exactly Orche's own line whose Enter never landed gets one
Enter press instead of the text (`_press_enter`); that line is never typed again or cleared. The text
typed is never pointer content. `orche nudge --unread` (the Stop hook, when a Main turn Orche started
ends) first marks Main's Orca workspace unread (`mark_unread`), then wakes as above.

A project's Staff (`staff-<p>`, not a registry member) is woken the same way, for its errand results and
Main's replies (lib/orche/errand.py): by file, else typed into with Main's rules (a person types there), with
no quiet window. A Staff whose pane is gone is opened again (`_staff_closed`: `staff.open_pane`, no switch)
and typed into once; when that fails its items are copied to Main and drained (`errand.forward`,
`undelivered`, which wakes Main); an asleep Staff (closed in words) is never opened: its items go to Main
quietly (`asleep`). `--unread` marks the Staff workspace for a Staff session.

The Stop hook writes a pane unit's pointer (`via: dispatch`) and starts `orche deliver <unit>`
(spawn). The deliverer holds the target's own `.deliver.lock` (never the wake lock: a brief is not
held up behind a wake's quiet window), wakes by file when it can, else waits up to DELIVER_WAIT_S for
the target to be idle
(then types anyway: a division pane has no human and Claude Code queues typed input), never types
into a draft or a dialog, and types `[orche] inbox: <unit> rev <N>`; a send into a pane that was still
busy, accepted without a turn start, is `queued` (not failed). A failed delivery posts an
urgent `info` to the brief's sender naming the fix. A runner unit is started (`runs.start`) unless
it runs or already ran.

Each nudge and delivery on a Main counts toward its unreachable record (`_reach`, lib/orche/reach.py); a Main
screen wider than Orca's view (`_wrapped`) is that record's reason `wrapped`.
"""
import contextlib
import datetime as _dt
import fcntl
import json
import re
import time

from . import brief, config, inbox, log, orca, paths, procs, reach, roster, runs, shell, staff, units, util, vendors, watch

WAKE_LOCK = ".wake.lock"        # one nudger per session
DELIVER_LOCK = ".deliver.lock"  # one deliverer per target pane
LOCK_WAIT_S = 600.0             # a deliverer waits this long for earlier deliverers to the same pane
POLL_S = 0.5
LAST_NUDGE = ".last-nudge"  # {state, at} of the session's newest `orche nudge` (reconcile's escalation names it)
QUIET_POLL_S = 2.0         # the quiet window's poll (config inbox.quiet_s / quiet_max_s)
SUBMIT_WAIT_S = 20         # `send --wait-submit`: UserPromptSubmit hooks (Orche's 3 s budget plus others) run first
ENTER_WAIT_S = 5           # after an Enter on Orche's own stale line: its composer is read again this long
SEND = ("--enter", "--wait-submit", str(SUBMIT_WAIT_S))
IDLE_WAIT_S = 120          # `terminal wait --for tui-idle` before a wake
DELIVER_WAIT_S = 60        # … before a brief nudge (then it is typed anyway)
WAIT_SLACK_S = 10          # the wait call's timeout beyond its --timeout-ms
CALL_S = 20                # list and read (send: SUBMIT_WAIT_S + WAIT_SLACK_S)
ACTIVE_S = 10              # Main's pane printed within this many seconds: someone may be typing there
HOLD_MAX_S = 60            # … a typing attempt waits for that quiet this long at most (_hold)
# A nudger holds the wake lock for list + (idle wait + read) twice + send (an Enter on Orche's stale line
# and its reads, each read at most ENTER_WAIT_S, take no longer), plus Main's activity hold and
# its quiet window (inbox.quiet_max_s at most): a later nudger waits that long (wake_wait_s), then sees
# the marker (`already-nudged`), never a spurious `locked`.
WAKE_HOLD_S = (CALL_S + 2 * (IDLE_WAIT_S + WAIT_SLACK_S + CALL_S) + SUBMIT_WAIT_S + 2 * WAIT_SLACK_S
               + HOLD_MAX_S)
# After writing the wake file: this long for the session to show it took the wake. It takes 1 to 3 s and up to 5 on a
# busy machine (Claude Code's file watch, the wake hook, then every prompt hook); a session given up too early is typed
# into until its next `cd`, while a deaf one only gets its typed line this much later.
WAKE_WAIT_S = 15
AGENTS_S = 2              # `claude agents --json` (about 0.12 s): its failure is never an error
ARMED_SLACK_S = 2         # a WATCH record's `at` keeps whole seconds (_armed_before)
# forwarded: a closed or asleep Staff's items went to Main (_staff_closed)
OK_STATES = ("nudged", "queued", "already-nudged", "nothing-pending", "forwarded")
FAILED = ("no-pane", "needs-wake", "wake-requested", "dialog", "no-agent", "refused", "nudge-failed", "locked")
WRAP_ROWS = 8             # the screen's bottom rows _wrapped looks at
_why = {}                 # session -> why its last `_type` failed, when the state alone does not say (`wrapped`)


def wake_wait_s(cfg) -> float:
    """How long a nudger waits for the wake lock: WAKE_HOLD_S plus the quiet cap (`inbox.quiet_max_s`)."""
    return WAKE_HOLD_S + float(cfg.get("quiet_max_s", 240))


@contextlib.contextmanager
def _lock(session, name, wait_s, poll_s=POLL_S):
    """Hold `inbox/<session>/<name>` (flock, polled every `poll_s` for up to `wait_s`);
    yields True when held, False when another process kept it."""
    folder = inbox.box(session)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "a") as fh:
        end, ok = time.monotonic() + wait_s, False
        while True:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                ok = True
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    break
                time.sleep(poll_s)
        try:
            yield ok
        finally:
            if ok:
                fcntl.flock(fh, fcntl.LOCK_UN)


def _result(res, key) -> dict:
    """The receipt's `key` object (`{"wait": {...}}` → {...}); a flat receipt is taken as is."""
    if not isinstance(res, dict):
        return {}
    inner = res.get(key)
    return inner if isinstance(inner, dict) else res


def _type(session, text, *, strict, wait_s, still_needed, before_send=None, on_fail=None, settle=None, reopen=None,
          owner=False):
    """Type `text` + Enter into `session`'s pane. (state, waited seconds).

    The pane title is the session name. strict: not idle after `wait_s` → `busy` (else send anyway: Claude Code queues typed input,
    and an accepted send with no `turn_started` is then `queued`, not `nudge-failed`).
    still_needed(): checked after the wait; False → `nothing-pending`. before_send() runs right
    before the send; on_fail() after a send that failed (`refused`, `dialog`, `nudge-failed`).
    settle(): runs once, after the first empty-draft read; when it waited (returns > 0 seconds) the
    idle wait, still_needed() and the draft read run again, since the pane may have changed.
    reopen(handle): a dead pane (listed `disconnected`, `no-agent`, or a failed send whose terminal
    is then listed `disconnected`) is closed and reopened once (`reopen_pane`); the new handle, or
    None (the attempt then ends `no-agent`).
    owner (Main: a person types there): each pass first waits until the pane printed nothing for ACTIVE_S
    (`_hold`, HOLD_MAX_S in all), and only a composer the screen read shows empty is typed into (no
    composer on screen: `nudge-failed`). The read stays the last call before the send.
    """
    started = time.monotonic()

    def done(state):
        return state, int(time.monotonic() - started)

    try:
        term = orca.find_terminal_by_title(session, timeout=CALL_S)
    except Exception as exc:  # noqa: BLE001 - an unreachable Orca is a failed nudge
        log.log("hooks", f"deliver: terminal list for {session}: {exc}")
        return done("nudge-failed")
    if term is None or not term.get("handle"):
        return done("no-pane")
    handle = str(term["handle"])

    def repair(old):
        nonlocal reopen
        fix, reopen = reopen, None
        return fix(old) if fix is not None else None
    if reopen is not None and orca.disconnected(term):
        handle = repair(handle)
        if handle is None:
            return done("no-agent")
    budget, fresh = HOLD_MAX_S, term
    while True:
        if owner:
            budget -= _hold(session, fresh, budget)
            fresh = None
        try:
            wait = _result(orca.terminal("wait", "--terminal", handle, "--for", "tui-idle", "--timeout-ms",
                                         str(int(wait_s * 1000)), timeout=wait_s + WAIT_SLACK_S), "wait")
        except orca.OrcaError as exc:
            if "timeout" not in exc.code:
                log.log("hooks", f"deliver: terminal wait for {session}: {exc}")
                return done("nudge-failed")
            wait = {"satisfied": False}
        if wait.get("blockedReason"):
            return done("dialog")
        if wait.get("status") is not None and wait.get("status") != "running":
            handle = repair(handle) if reopen is not None else None
            if handle is not None:
                continue
            return done("no-agent")
        busy = not wait.get("satisfied")
        if strict and busy:
            return done("busy")
        if not still_needed():
            return done("nothing-pending")
        try:
            shown = _result(orca.terminal("read", "--terminal", handle, "--screen", timeout=CALL_S), "terminal")
        except Exception as exc:  # noqa: BLE001 - an unread composer is never typed into
            log.log("hooks", f"deliver: terminal read for {session}: {exc}")
            return done("nudge-failed")
        draft = _composer(shown)
        if draft is None and owner and _wrapped(shown):
            log.log("hooks", f"deliver: {session} screen is wider than Orca's view (wrapped rows); not typing")
            _why[session] = "wrapped"
            return done("nudge-failed")
        if draft is None and owner:
            log.log("hooks", f"deliver: {session} shows no composer (source {shown.get('source')}); not typing")
            return done("nudge-failed")
        draft = draft or ""
        if draft and _stale(draft):
            # Exactly Orche's own line whose Enter never landed (no person's text): press Enter on it once, as a
            # person would. Submitted, it carries this delivery too (the prompt hook injects every pending
            # pointer), so `text` is not typed; the line is never typed again nor cleared.
            if before_send is not None:
                before_send()
            state = "nudged" if _press_enter(session, handle, draft) else "queued" if busy else "nudge-failed"
            break
        if draft:
            return done("user-typing")
        if settle is not None:
            settled, settle = settle(), None
            if settled:
                continue
        if before_send is not None:
            before_send()
        try:
            send = _result(orca.terminal("send", "--terminal", handle, "--text", text, *SEND,
                                              timeout=SUBMIT_WAIT_S + WAIT_SLACK_S), "send")
        except Exception as exc:  # noqa: BLE001 - never resend on silence
            log.log("hooks", f"deliver: terminal send to {session}: {exc}")
            state = "nudge-failed"
        else:
            state = _receipt(send)
            if state == "nudge-failed" and busy and _queued(send):
                state = "queued"    # typed into a working pane: Claude Code holds it for the next turn
            elif state == "nudge-failed":
                log.log("hooks", f"deliver: send to {session} not submitted: {send.get('prompt')}")
        if state == "nudge-failed" and reopen is not None and _dead(session, handle):
            handle = repair(handle)
            if handle is not None:
                continue
        break
    if state not in ("nudged", "queued") and on_fail is not None:
        on_fail()
    return done(state)


REOPEN_LOCK = ".reopen.lock"    # one reopen per pane at a time (a deliverer, a nudger, the heartbeat)
REOPEN_WAIT_S = 30              # for the reopened pane to be listed; the tui-idle wait covers its boot


def _listed(session):
    """`session`'s pane as `terminal list` shows it now, or None (also when Orca cannot list)."""
    try:
        return orca.find_terminal_by_title(session, timeout=CALL_S)
    except Exception:  # noqa: BLE001 - an unlisted pane is no pane
        return None


def _dead(session, handle) -> bool:
    term = _listed(session)
    return term is not None and str(term.get("handle")) == str(handle) and orca.disconnected(term)


def reopen_pane(reg, session, handle, done=None):
    """Close `session`'s dead pane `handle` and reopen it through the wake path (Main: `hr.project_pane`;
    a division or feature: `hr.wake`, which reopens an active unit's pane; a project's Staff that is not
    asleep: `staff.open_pane`, no switch), then wait for the new pane to be listed connected. The new
    handle, or None. Logs `reopen session=… state=reopened` and appends the time to `done`. A connected
    pane another process already reopened is taken as it is."""
    from . import hr
    m = roster.Roster(reg).member(session)
    key = staff.project_of(reg, session) if m is None else None
    if m is None and (key is None or staff.asleep(reg["projects"][key])):
        return None
    with _lock(session, REOPEN_LOCK, REOPEN_WAIT_S + CALL_S) as ok:
        now = _listed(session)
        if now is not None and now.get("handle") and str(now["handle"]) != str(handle) \
                and not orca.disconnected(now):
            return str(now["handle"])
        if not ok:
            return None
        try:
            orca.terminal("close", "--terminal", str(handle), timeout=CALL_S)
        except Exception as exc:  # noqa: BLE001 - a pane Orca already dropped is closed
            log.log("hooks", f"deliver: close {session} pane {handle}: {exc}")
        try:
            if m is None:
                staff.open_pane(key, reg["projects"][key], switch=False)
            elif m.kind == "main":
                hr.project_pane(m.project, reg["projects"][m.project], dry_run=False, switch=False)
            else:
                hr.wake(reg, m)
        except Exception as exc:  # noqa: BLE001 - the attempt ends no-agent; the heartbeat retries
            log.log("hooks", f"deliver: reopen {session}: {type(exc).__name__}: {exc}")
            return None
        log.log("events", f"reopen session={session} state=reopened")
        if done is not None:
            done.append(units.now().isoformat())
        end = time.monotonic() + REOPEN_WAIT_S
        while True:
            now = _listed(session)
            if now is not None and now.get("handle") and str(now["handle"]) != str(handle) \
                    and not orca.disconnected(now):
                return str(now["handle"])
            if time.monotonic() >= end:
                return None
            time.sleep(POLL_S)


REMIND_RE = re.compile(r"^\s*\[orche\] report due:")
BRIEF_LINE = re.compile(r"\[orche\] inbox: \S+ rev \d+")   # the line `orche deliver` types
PROMPT_ROW = re.compile(r"^\s*❯ ?(.*)$")          # Claude Code's composer row
RULE_ROW = re.compile(r"^\s*[─━-]{8,}(?:\s+\S.*\s+[─━-]+)?\s*$")   # its rules; a named session's top rule ends `─ main-<p> ─`
PLACEHOLDER = re.compile(r'^Try\s+["“]')           # its empty-composer hint


def _composer(shown):
    """The composer text of a `terminal read --screen` result ('' when empty), or None when no screen was
    rendered (`source` other than `screen`) or no composer is on it. Orca's `draft` when it parsed one;
    else (Orca parses none while the terminal cursor is hidden, Claude Code's default) the last `❯` row
    between two rules in the rendered tail, with the rows up to the lower rule (a footer row that starts
    with `❯` has no rule below it). The `Try "…"` hint is empty; other dim text cannot be told from typed
    text and counts as typed."""
    if not isinstance(shown, dict) or shown.get("source") != "screen":
        return None
    draft = str(shown.get("draft") or "").strip()
    if draft:
        return draft
    rows = [r for r in shown.get("tail") or [] if isinstance(r, str)]
    for i in range(len(rows) - 1, 0, -1):
        row = PROMPT_ROW.match(rows[i])
        if not row or not RULE_ROW.match(rows[i - 1]):
            continue
        end = next((j for j in range(i + 1, len(rows)) if RULE_ROW.match(rows[j])), None)
        if end is not None:
            text = "\n".join([row.group(1)] + rows[i + 1:end]).strip()
            return "" if PLACEHOLDER.match(text) else text
    return None


def _wrapped(shown) -> bool:
    """The screen is wider than Orca's view: among the bottom WRAP_ROWS rows of the rendered tail one is
    `wrapped: true` in `tailRows` (aligned with `tail`) at full width (its text plus `trailingSpaces` as wide as
    the widest row, give or take one). Claude Code's cursor-relative redraws then overwrite its composer row."""
    if not isinstance(shown, dict):
        return False
    tail, meta = shown.get("tail") or [], shown.get("tailRows") or []
    if not isinstance(tail, list) or not isinstance(meta, list) or len(tail) != len(meta):
        return False

    def width(i):
        m = meta[i] if isinstance(meta[i], dict) else {}
        spaces = m.get("trailingSpaces")
        return len(str(tail[i])) + (spaces if isinstance(spaces, int) and not isinstance(spaces, bool) else 0)
    full = max((width(i) for i in range(len(tail))), default=0)
    return full > 0 and any(isinstance(meta[i], dict) and meta[i].get("wrapped") is True and width(i) >= full - 1
                            for i in range(max(0, len(tail) - WRAP_ROWS), len(tail)))


def _reach(r, session, state) -> None:
    """Count `state` toward Main `session`'s unreachable record (reach.record); not a Main: nothing. Never
    raises."""
    why = _why.pop(session, None)
    try:
        if r is None:
            from . import registry
            r = roster.Roster(registry.load())
        m = r.member(session)
        if m is not None and m.kind == "main":
            reach.record(session, state, FAILED, why if state == "nudge-failed" else None)
    except Exception as exc:  # noqa: BLE001 - the count never fails a wake
        log.log("hooks", f"deliver: reach {session}: {type(exc).__name__}: {exc}")


def _hold(session, term, budget) -> float:
    """Main's activity hold: wait (polling `terminal list` every QUIET_POLL_S) until `session`'s pane last
    printed (`lastOutputAt`, epoch ms) at least ACTIVE_S ago, for at most `budget` seconds; `term` is a
    fresh listing to start from (None: list now). Returns the seconds waited. A pane that is not listed,
    or is listed without the field, is quiet."""
    started = time.monotonic()
    while True:
        if term is None:
            term = _listed(session)
        at = (term or {}).get("lastOutputAt")
        age = time.time() - at / 1000 if isinstance(at, (int, float)) else ACTIVE_S
        left = min(ACTIVE_S - max(0.0, age), budget - (time.monotonic() - started))
        if left <= 0:
            return time.monotonic() - started
        time.sleep(min(QUIET_POLL_S, left))
        term = None


def _stale(draft: str) -> bool:
    """The composer holds exactly Orche's own line whose Enter never submitted: the wake, a brief line (with
    nothing after it) or a reminder (long, it may wrap over the composer's rows)."""
    return draft == inbox.WAKE_TEXT or bool(BRIEF_LINE.fullmatch(draft)) or bool(REMIND_RE.match(draft))


def _press_enter(session, handle, draft) -> bool:
    """One bare Enter into `handle` (`terminal send --enter`, no text: the byte the Enter key sends), then the
    screen read every POLL_S for up to ENTER_WAIT_S: True once a rendered composer no longer holds `draft`
    (submitted). A send that raises is False and is never resent; an unread screen proves nothing."""
    try:
        orca.terminal("send", "--terminal", handle, "--enter", timeout=CALL_S)
    except Exception as exc:  # noqa: BLE001 - never resend on silence
        log.log("hooks", f"deliver: terminal send to {session}: {exc}")
        return False
    end = time.monotonic() + ENTER_WAIT_S
    while True:
        time.sleep(POLL_S)
        try:
            now = _composer(_result(orca.terminal("read", "--terminal", handle, "--screen", timeout=ENTER_WAIT_S),
                                    "terminal"))
        except Exception:  # noqa: BLE001 - read again until ENTER_WAIT_S
            now = None
        gone = now is not None and now != draft
        if gone or time.monotonic() >= end:
            log.log("hooks", f"deliver: {session} composer held a stale Orche line; pressed Enter "
                             f"({'submitted' if gone else 'still there'})")
            return gone


def lock_free(session, name=DELIVER_LOCK) -> bool:
    """Probe `inbox/<session>/<name>`: no process holds it. A missing file is free."""
    path = inbox.box(session) / name
    try:
        fh = open(path, "r")
    except OSError:
        return True
    with fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(fh, fcntl.LOCK_UN)
        return True


def _receipt(send: dict) -> str:
    """The state of a `terminal send` receipt: `refused`, `dialog`, `nudge-failed` or `nudged`.

    `accepted: false` → refused. The `prompt` object (Orca's agent-prompt receipt) decides the
    rest: `observation: permission` → dialog; `observation: incarnation_replaced` (the process was
    replaced) → nudge-failed; a provider other than `unsupported`/`old-host` whose `stages` lack
    `turn_started` → nudge-failed (the Enter may have been swallowed and the text sits as a draft).
    A receipt with no `prompt` object at all (an older host) counts as sent.
    """
    if send.get("accepted") is False:
        return "refused"
    prompt = send.get("prompt")
    if not isinstance(prompt, dict):
        return "nudged"
    if prompt.get("observation") == "permission":
        return "dialog"
    if prompt.get("observation") == "incarnation_replaced":
        return "nudge-failed"
    stages = prompt.get("stages")
    if prompt.get("provider") not in ("unsupported", "old-host") and (
            not isinstance(stages, list) or "turn_started" not in stages):
        return "nudge-failed"
    return "nudged"


def _queued(send: dict) -> bool:
    """An accepted send whose only shortfall is a missing `turn_started` (no dialog, same process).

    Into a busy pane (the non-strict wait ended unsatisfied) that is Claude Code queueing the typed
    line for its next turn, not a swallowed Enter: `_type` reports it as `queued`."""
    prompt = send.get("prompt")
    return (send.get("accepted") is True and isinstance(prompt, dict)
            and prompt.get("observation") not in ("permission", "incarnation_replaced"))


def _armed_before(row, armed_at) -> bool:
    """A `claude agents` row's process started before the WATCH record was written (`armed_at`, epoch
    seconds; the record keeps whole seconds, so ARMED_SLACK_S of slack), or the row has no `startedAt`. A
    process started later (the same session resumed elsewhere) never armed the watch it would answer for."""
    started = row.get("startedAt")
    if not isinstance(started, (int, float)) or isinstance(started, bool):
        return True
    return started / 1000 <= armed_at + ARMED_SLACK_S


def _agent_status(session_id, armed_at=None):
    """`status` of Claude session `session_id` in `claude agents --json` (`busy` or `waiting` when any of its
    rows says so), or None: not listed, or the call failed or timed out (AGENTS_S). With `armed_at` (when its
    WATCH record was written), only rows of a process that armed it count (_armed_before). Never raises."""
    try:
        res = shell.run([config.load().get("claude_bin") or "claude", "agents", "--json"], timeout=AGENTS_S)
        rows = json.loads(res.out) if res.ok else None
    except Exception:  # noqa: BLE001 - no listing: the wake waits for its evidence instead
        return None
    found = [r.get("status") for r in rows if isinstance(r, dict) and r.get("sessionId") == session_id
             and (armed_at is None or _armed_before(r, armed_at))] if isinstance(rows, list) else []
    return next((s for s in ("busy", "waiting") if s in found), found[0] if found else None)


def _by_file(session, taken, nudger=False):
    """Wake `session` through its wake file (lib/orche/watch.py) before any typing: (state, waited) or None
    (type instead). No WATCH record: None. Else (a nudger first writes its `.nudged` marker) the file is
    written and the Claude session the record names is looked up: `busy` or `waiting` of a process that wrote
    the record (_armed_before; a session that crashed is not listed) is `queued` (Claude Code delivers it at
    the next tool boundary; the Stop hook's rearm covers a turn that ends first). Idle, or not known:
    `nudged` once `taken()` (the pointer drained, or the prompt hook removed `.nudged`) within WAKE_WAIT_S;
    with no such evidence the WATCH record is removed (the next SessionStart or `cd` writes it again), a nudger's
    marker too, and None. One events line per decision: `wake session=<s> via=file|typing …`."""
    m = watch.marker(session)
    if m is None:
        log.log("events", f"wake session={session} via=typing reason=no-watch")
        return None
    started = time.monotonic()
    if nudger:
        _mark(session)
    watch.ring(session)
    at = units.parse_iso(m.get("at"))
    status = _agent_status(m["session_id"], at.timestamp() if at is not None else 0.0)
    if status in ("busy", "waiting"):
        log.log("events", f"wake session={session} via=file state=queued agent={status}")
        return "queued", 0
    while not taken():
        if time.monotonic() - started >= WAKE_WAIT_S:
            watch.disarm(session, m["session_id"])
            if nudger:
                _unmark(session)
            log.log("events", f"wake session={session} via=typing reason=no-evidence agent={status or '-'}")
            return None
        time.sleep(POLL_S / 5)
    waited = time.monotonic() - started
    log.log("events", f"wake session={session} via=file state=nudged agent={status or '-'} waited={waited:.1f}s")
    return "nudged", int(waited)


def _waking(session) -> int:
    return sum(1 for _x, p in inbox.pending(session) if inbox.wakes(p))


def _mark(session) -> None:
    (inbox.box(session) / inbox.NUDGED).write_text(util.now_iso() + "\n", encoding="utf-8")


def _marked(session) -> bool:
    """`.nudged` is still there (the prompt hook removes it when any prompt arrives)."""
    return (inbox.box(session) / inbox.NUDGED).exists()


def _unmark(session) -> None:
    """Remove the `.nudged` marker after a failed send; never raises (the state stays the send's)."""
    try:
        (inbox.box(session) / inbox.NUDGED).unlink(missing_ok=True)
    except (OSError, ValueError) as exc:
        log.log("hooks", f"deliver: cannot remove {session}'s wake marker: {exc}")


def _event(session, state, pending, waited, quiet=0) -> None:
    log.log("events", f"nudge session={session} state={state} pending={pending} waited={waited}s quiet={quiet}s")


def _quiet(session, cfg) -> int:
    """The quiet window: wait (polling every QUIET_POLL_S) while the newest waking pointer is younger
    than `quiet_s` and none is urgent, for at most `quiet_max_s`; returns the seconds waited. A Staff has
    none (0): its errand results are few and the owner waits for each."""
    if staff.is_staff(session):
        return 0
    quiet_s, cap = float(cfg.get("quiet_s", 90)), float(cfg.get("quiet_max_s", 240))
    started = time.monotonic()
    while True:
        items = [(x, p) for x, p in inbox.pending(session) if inbox.wakes(p)]
        if not items or any(inbox.is_urgent(p) for _x, p in items):
            break
        stamps = [t.timestamp() for t in (inbox.pointer_time(x, p) for x, p in items) if t is not None]
        age = time.time() - max(stamps) if stamps else quiet_s
        left = min(quiet_s - age, cap - (time.monotonic() - started))
        if left <= 0:
            break
        time.sleep(min(QUIET_POLL_S, left))
    return int(time.monotonic() - started)


def _owner_pane(r, session) -> bool:
    """`session` is a project's Main in roster `r`, or a project's Staff: a person types in its pane
    (`_type`'s owner)."""
    m = r.member(session)
    return (m is not None and m.kind == "main") or (m is None and staff.project_of(r.reg, session) is not None)


def _staff_closed(session) -> str:
    """A Staff `session` whose pane the typing fallback did not find (`no-pane`): asleep, its pending items
    go to Main quietly (`errand.forward`, `asleep`); else its pane is opened again (`staff.open_pane`, no
    switch: it resumes its conversation and its SessionStart arms the wake file) and the wake typed once;
    when that fails the items go to Main and wake it (`undelivered`). The owner typing in the reopened
    pane keeps them (his next prompt shows them). `nudged`, `queued`, `user-typing`, `nothing-pending`,
    `forwarded`, or `no-pane` (no registered project's Staff). One events line `wake session=<s>
    via=reopen state=<state>`. An Orca failure is logged, never raised."""
    from . import errand, registry
    reg = registry.load()
    key = staff.project_of(reg, session)
    if key is None:
        return "no-pane"
    proj = reg["projects"][key]
    state, reason = "forwarded", "asleep"
    if not staff.asleep(proj):
        reason, state = "undelivered", "nudge-failed"
        try:
            staff.open_pane(key, proj, switch=False)
            end = time.monotonic() + REOPEN_WAIT_S
            while _listed(session) is None and time.monotonic() < end:
                time.sleep(POLL_S)
            state, _waited = _type(session, inbox.WAKE_TEXT, strict=True, wait_s=IDLE_WAIT_S,
                                   still_needed=lambda: _waking(session) > 0, before_send=lambda: _mark(session),
                                   on_fail=lambda: _unmark(session), owner=True)
        except Exception as exc:  # noqa: BLE001 - Orca down: the items go to Main instead
            log.log("hooks", f"deliver: reopen {session}: {type(exc).__name__}: {exc}")
    if state not in ("nudged", "queued", "nothing-pending", "user-typing"):
        errand.forward(reg, key, inbox.pending(session), reason)
        state = "forwarded"
    log.log("events", f"wake session={session} via=reopen state={state}" + (f" reason={reason}"
                                                                           if state == "forwarded" else ""))
    return state


def _reopener(session):
    """nudge's reopen callback (reopen_pane with the registry read when a pane is found dead)."""
    def fix(handle):
        from . import registry
        return reopen_pane(registry.load(), session, handle)
    return fix


def mark_unread(session, read=False) -> str:
    """Mark Main's Orca workspace unread in the sidebar (`orca worktree set --worktree id:<repo_id>::<path>
    --unread`, the workspace hr.project_pane opens Main in), or a project's Staff workspace (the worktree
    named staff.WORKTREE that `orca worktree list` shows; none listed: `mark-failed`): `marked`, `not-main`
    (only Main and Staff are marked) or `mark-failed`. Main's mark is remembered (unseen.mark): later, a dot that
    is gone means the owner looked. `read` clears Main's dot instead and forgets the mark (`--read`, `cleared`): the
    owner wrote there, and Orca leaves a dot Orche set on the workspace they are already in. Never raises; one
    events line `unread session=<s> state=<state>`."""
    from . import registry
    from .flow import unseen
    from .hr import onboarding
    state = "mark-failed"
    try:
        reg = registry.load()
        m = roster.Roster(reg).member(session)
        key = staff.project_of(reg, session) if m is None and not read else None
        if key is not None:
            found = onboarding.listed_worktree(orca.worktree("list", timeout=CALL_S),
                                               reg["projects"][key]["repo_id"], staff.WORKTREE)
            if found:
                orca.worktree("set", "--worktree", f"id:{found[0]}", "--unread", timeout=CALL_S)
                state = "marked"
        elif m is None or m.kind != "main":
            state = "not-main"
        else:
            proj = reg["projects"][m.project]
            orca.worktree("set", "--worktree", f"id:{proj['repo_id']}::{proj['path']}",
                          "--read" if read else "--unread", timeout=CALL_S)
            state = "cleared" if read else "marked"
            (unseen.unmark if read else unseen.mark)(m.project)
    except Exception as exc:  # noqa: BLE001 - the mark is best-effort; the turn's reply is on screen
        log.log("hooks", f"deliver: mark {session} {'read' if read else 'unread'}: {type(exc).__name__}: {exc}")
    log.log("events", f"unread session={session} state={state}")
    return state


def nudge(session, unread=False, read=False) -> tuple:
    """`orche nudge [--unread | --read] <session>`: (exit code, state). Raises ValueError for an unsafe
    session name (before anything is touched); every other failure is a state. `unread`: mark_unread
    first; with no waking pointer pending that is all, and its state is the run's. `read`: only clear Main's
    dot; nothing is woken."""
    inbox.box(session)
    if read:
        state = mark_unread(session, read=True)
        return (0 if state == "cleared" else 1), state
    if unread:
        state = mark_unread(session)
        if not _waking(session):
            return (0 if state == "marked" else 1), state
    started, state, waited, quiet = time.monotonic(), "nudge-failed", 0, [0]

    def settle():
        quiet[0] = _quiet(session, config.load()["inbox"])
        return quiet[0]
    try:
        with _lock(session, WAKE_LOCK, wake_wait_s(config.load()["inbox"])) as ok:
            if not ok:
                state, waited = "locked", int(time.monotonic() - started)
            else:
                try:
                    if inbox.nudged(session):
                        state = "already-nudged"
                    elif not _waking(session):
                        state = "nothing-pending"
                    else:
                        from . import registry
                        if watch.marker(session) is None:
                            filed, again = _by_file(session, None), settle      # logs `via=typing reason=no-watch`
                        else:
                            settle()             # the quiet window first, then the wake file
                            filed = _by_file(session, lambda: not _waking(session) or not _marked(session),
                                             nudger=True) if _waking(session) else ("nothing-pending", 0)
                            again = None         # a fallback types at once: the quiet window has run
                        if filed is not None:
                            state, waited = filed
                        else:
                            state, waited = _type(session, inbox.WAKE_TEXT, strict=True,
                                                  wait_s=IDLE_WAIT_S, still_needed=lambda: _waking(session) > 0,
                                                  before_send=lambda: _mark(session), on_fail=lambda: _unmark(session),
                                                  settle=again, reopen=_reopener(session),
                                                  owner=_owner_pane(roster.Roster(registry.load()), session))
                            if state == "no-pane" and staff.is_staff(session):
                                state = _staff_closed(session)
                except Exception as exc:  # noqa: BLE001 - recorded below, under the lock
                    log.log("hooks", f"deliver: nudge {session}: {type(exc).__name__}: {exc}")
                    state, waited = "nudge-failed", int(time.monotonic() - started)
                _record_nudge(session, state)      # under the lock; a `locked` nudger records nothing
    except Exception as exc:  # noqa: BLE001 - the events line is always written
        log.log("hooks", f"deliver: nudge {session}: {type(exc).__name__}: {exc}")
        state, waited = "nudge-failed", int(time.monotonic() - started)
    finally:
        try:
            pending = _waking(session)
        except Exception:  # noqa: BLE001
            pending = 0
        _event(session, state, pending, waited, quiet[0])
        _reach(None, session, state)
    return (0 if state in OK_STATES else 1), state


def _record_nudge(session, state) -> None:
    try:
        util.write_json(inbox.box(session) / LAST_NUDGE, {"state": state, "at": util.now_iso()})
    except (OSError, ValueError) as exc:
        log.log("hooks", f"deliver: cannot record {session}'s last nudge: {exc}")


# ---- `orche deliver <unit>` (J1) ---------------------------------------

def wake_state(r, session: str) -> str:
    """The state of a target without a pane (nothing here creates panes): `wake-requested` when the
    member asks to be woken on a dispatch (default: Main and Build), `needs-wake` when it sleeps."""
    m = r.member(session)
    entry = (m.entry if m else None) or {}
    default = bool(m and (m.kind == "main" or (m.kind == "div" and m.name == "build")))
    if entry.get("wake_on_dispatch", default):
        return "wake-requested"
    if entry.get("status") in ("dormant", "paused"):
        return "needs-wake"
    return "no-pane"


def runner_wanted(r, to, cfg) -> bool:
    """A unit for a division/feature goes through the runner unless config `delivery` is `pane`;
    Main targets keep the pane (a human reads them). A Codex target always takes the runner (no pane)."""
    m = r.member(to)
    if m is not None and vendors.vendor_of(vendors.of(r.reg, m)) == vendors.CODEX:
        return True
    if cfg.get("delivery", "runner") != "runner":
        return False
    return m is not None and m.owns_worktree


def spawn(unit, retry=False) -> None:
    """Start `orche deliver [--retry] <unit>` detached (logs/deliver.log); never waits. Raises what
    Popen raises. `retry` (reconcile's attempts): a failure posts no pointer of its own."""
    procs.spawn_orche(["deliver"] + (["--retry"] if retry else []) + ["--", unit],
                      paths.orche_home() / "logs" / "deliver.log")


def drain_dispatch(to, unit, rev) -> int:
    """Drain the pending `via: dispatch` pointers for `unit` at brief_rev <= `rev` in `to`'s inbox
    (the unit is settled or running: nothing is left to deliver). Returns how many moved."""
    stale = [path for path, p in inbox.pending(to) if p.get("via") == "dispatch" and p.get("unit") == unit
             and pointer_rev(p) <= rev]
    inbox.drain(stale)
    return len(stale)


def pointer_rev(ptr) -> int:
    try:
        return int(ptr.get("brief_rev") or 1)
    except (TypeError, ValueError):
        return 1


REPORTS = ("done", "failed", "blocked", "question", "stop")


def _reported(b, to) -> bool:
    """`to` already filed a report (done, failed, blocked, question, stop) on this revision of `b` to
    its sender (pending or drained); a dispatch pointer is never one."""
    if not b.sender:
        return False
    try:
        return any(pointer_rev(p) == b.rev and p.get("via") != "dispatch" and p.get("status") in REPORTS
                   for _x, p in inbox.about(b.sender, b.unit, frm=to))
    except ValueError:
        return False


def _live_at(b, rec) -> bool:
    """`rec` (runs.running) is a live run of this very revision of `b` (the lock's `rev`)."""
    return rec is not None and units.num(rec.get("rev")) == b.rev


def settled(b, to) -> bool:
    """Nothing is left to deliver for this revision: it ran (_ran), runs (a live lock of this rev) or
    was reported on (_reported). A run or report of an older revision never settles a newer one."""
    return _ran(b) or _live_at(b, runs.running(b.project, b.unit)) or _reported(b, to)


def _ran(b) -> bool:
    """RUN.json records a run that started at or after BRIEF.md's mtime: this revision already ran.
    `started` is whole seconds, so a start in BRIEF.md's own second counts. REPORT.md is no proof:
    it carries no revision (a run of rev N may write it after an AMEND rewrote BRIEF.md)."""
    try:
        since = _dt.datetime.fromtimestamp(int(b.path.stat().st_mtime), _dt.timezone.utc)
    except OSError:
        return False
    return runs.ran_since(b.folder, since)


def drain_now(to, unit, rev) -> bool:
    """drain_dispatch under `to`'s `.deliver.lock`, taken non-blocking: a deliverer that
    holds it re-checks and drains, or types, itself. True when drained."""
    with _lock(to, DELIVER_LOCK, 0) as ok:
        if ok:
            drain_dispatch(to, unit, rev)
        return ok


def dispatched(to, unit):
    """The newest pending `via: dispatch` pointer for `unit` in `to`'s inbox: (path, pointer) or None."""
    found = [(p, x) for p, x in inbox.pending(to) if x.get("via") == "dispatch" and x.get("unit") == unit]
    return found[-1] if found else None


def undelivered_hint(r, to, unit, state) -> str:
    again = f"`orche deliver {unit}`"
    m = r.member(to)
    if state in ("no-pane", "needs-wake", "wake-requested") and m is not None and m.owns_worktree:
        return f"target has no pane: run `orche wake {to}`, then {again}"
    if state == "needs-wake":
        return f"target is asleep: run `orche wake {to}`, then {again}"
    if state == "wake-requested":
        return ""
    if state == "dialog":
        return f"the pane shows a dialog; answer or STOP it, then {again}"
    return f"retry with {again}"


def _not_delivered(r, unit, to, rev, state, sender) -> None:
    """The urgent `info` from orche to the brief's sender (posting it wakes the sender's pane); not filed
    again while the same failure is still pending in the sender's inbox."""
    hint = undelivered_hint(r, to, unit, state)
    summary = f"not delivered: {unit} → {to} rev {rev} ({state})" + (f" — {hint}" if hint else "")
    try:
        if any(x.get("from") == "orche" and x.get("summary") == summary for _p, x in inbox.pending(sender)):
            return
        inbox.post(inbox.make(unit, "orche", sender, "info", brief_rev=rev, urgent=True, summary=summary))
    except (ValueError, OSError) as exc:
        log.log("hooks", f"deliver: cannot file the failure for {sender!r}: {exc}")


def _runner(r, b, to) -> str:
    """A runner unit's brief (the heartbeat's retry of a deferred dispatch, or a manual deliver):
    `running` while a run of this revision is live, `already-ran` when it ran; a STOP written after
    this revision was requested (_requested) drains its dispatch pointers (`stopped`); a live run of
    an older revision (an AMEND deferred from a Codex sandbox) is stopped and a fresh one started
    (`runner-started`); `runner-deferred` inside a Codex sandbox (runs.defer)."""
    live = runs.running(b.project, b.unit)
    if _live_at(b, live):
        return "running"
    if _ran(b):
        return "already-ran"          # never re-runs finished work: `orche run <unit>` does that on purpose
    if runs.stop_requested(b.project, b.unit, since=_requested(b, to)):
        drain_now(to, b.unit, b.rev)
        return "stopped"
    try:
        if live is not None:
            runs.stop(b.project, b.unit, reg=r.reg)     # runs.restart: the marker is older than the new start
        if not runs.start(b.unit):
            return runs.DEFERRED
    except Exception as exc:  # noqa: BLE001 - reported as a state
        log.log("hooks", f"deliver: runner for {b.unit} did not start: {exc}")
        return "runner-failed"
    return "runner-started"


def _requested(b, to) -> int:
    """When this revision's run was requested (ns): BRIEF.md's mtime, or the pending dispatch
    pointer's `since_ns` (a deferred dispatch, dated after an AMEND's own stop) when later."""
    try:
        since = b.path.stat().st_mtime_ns
    except OSError:
        since = 0
    found = dispatched(to, b.unit)
    try:
        return max(since, int(found[1].get("since_ns") or 0) if found else 0)
    except (TypeError, ValueError):
        return since


def _stop_run(r, b, to, locked) -> str:
    """A STOP while a run of the unit is live: runs.stop (the marker, SIGTERM for a verified pid; the
    run files `info` "stopped by Main"), then the unit's dispatch pointers are drained (`stopped`)."""
    runs.stop(b.project, b.unit, reg=r.reg)
    if locked:
        drain_dispatch(to, b.unit, b.rev)
    else:
        drain_now(to, b.unit, b.rev)
    return "stopped"


def _pane(r, b, to, sent, reopened=None):
    """Steps 3-7: (state, waited). `sent` receives the pending pointer once found.

    A STOP pointer stops a live run of the unit (`stopped`), is drained when the target has no pane
    and nothing runs (`stop-idle`, never a headless run), and is otherwise typed like a brief (also
    after a report at that rev). Any other pointer of a settled revision is drained (`already-ran`),
    also when the unit settled while this deliverer waited for the lock (R12)."""
    found = dispatched(to, b.unit)
    if found is None:
        return "picked-up", 0
    sent.append(found[1])
    path, stop = found[0], found[1].get("status") == "stop"
    started = time.monotonic()
    if stop and runs.running(b.project, b.unit) is not None:
        return _stop_run(r, b, to, locked=False), 0
    if not stop and settled(b, to):
        drain_now(to, b.unit, b.rev)
        return "already-ran", 0
    with _lock(to, DELIVER_LOCK, LOCK_WAIT_S) as ok:
        if not ok:
            return "locked", int(time.monotonic() - started)
        if not path.exists():
            return "picked-up", int(time.monotonic() - started)
        if stop and runs.running(b.project, b.unit) is not None:
            return _stop_run(r, b, to, locked=True), int(time.monotonic() - started)
        if not stop and settled(b, to):
            drain_dispatch(to, b.unit, b.rev)
            return "already-ran", int(time.monotonic() - started)
        filed = _by_file(to, lambda: not path.exists())
        if filed is not None:
            state, waited = filed
        else:
            state, waited = _type(to, watch.brief_line(b.unit, b.rev), strict=False, wait_s=DELIVER_WAIT_S,
                                  still_needed=path.exists, reopen=lambda h: reopen_pane(r.reg, to, h, reopened),
                                  owner=_owner_pane(r, to))
        if stop and state == "no-pane":
            drain_dispatch(to, b.unit, b.rev)
            return "stop-idle", waited
    if state == "nothing-pending":
        state = "picked-up"
    elif state == "no-pane":
        state = wake_state(r, to)
    return state, waited


def _fallback(r, b, to, state) -> str:
    """A division/feature target without a pane (no-pane, needs-wake, wake-requested): start the
    headless run instead (`runner-fallback`; a live run of an older revision is restarted on this
    one, as an AMEND to a runner unit), or `already-ran` when this revision ran or runs. Main keeps
    the state."""
    m = r.member(to)
    if state not in ("no-pane", "needs-wake", "wake-requested") or m is None or not m.owns_worktree:
        return state
    live = runs.running(b.project, b.unit)
    if _live_at(b, live) or _ran(b):
        drain_now(to, b.unit, b.rev)
        return "already-ran"
    try:
        if live is not None:
            runs.restart(b.project, b.unit, reg=r.reg)
        elif not runs.start(b.unit):
            return runs.DEFERRED
        if runs.in_sandbox():
            return runs.DEFERRED
    except Exception as exc:  # noqa: BLE001 - reported as the pane state
        log.log("hooks", f"deliver: runner fallback for {b.unit} did not start: {exc}")
        return state
    return "runner-fallback"


def deliver_unit(reg, unit, cfg=None, retry=False) -> tuple:
    """`orche deliver <unit>`: (exit code, state). Exit 2 (`no-brief`, `unknown-target`,
    `retired-target`) touches nothing; else one events line, and a failure (FAILED, exit 1) posts an
    urgent `info` to the pending pointer's sender. `user-typing` and `queued` (typed into a busy pane,
    accepted with no turn start yet) are exit 0: the pane's next prompt injects the pointer."""
    r = roster.Roster(reg)
    b = brief.find(reg, unit)
    if b is None or b.rev == 0:
        return 2, "no-brief"
    t = r.resolve_to(b.to, b.project)
    if t is None:
        return 2, "unknown-target"
    if t.status == "retired":
        return 2, "retired-target"
    to, state, waited, sent, reopened = t.session, "nudge-failed", 0, [], []
    started = time.monotonic()
    try:
        try:
            if runner_wanted(r, to, config.load() if cfg is None else cfg):
                state = _runner(r, b, to)
            else:
                state, waited = _pane(r, b, to, sent, reopened)
                state = _fallback(r, b, to, state)
        except Exception as exc:  # noqa: BLE001 - the events line is always written
            log.log("hooks", f"deliver: {unit}: {type(exc).__name__}: {exc}")
            state, waited = "nudge-failed", int(time.monotonic() - started)
        if state in FAILED and sent and not retry:
            _not_delivered(r, unit, to, b.rev, state, str(sent[0].get("from") or ""))
    finally:        # last: once it is written, this deliverer touches nothing more
        if state != "locked":
            _record_delivery(to, unit, b.rev, state, reopened[-1] if reopened else None)
        if reopened:            # deliver.log: the pane was dead and was reopened before the brief was typed
            log.log("deliver", f"deliver unit={unit} rev={b.rev} to={to} state=reopened")
        log.log("events", f"deliver unit={unit} rev={b.rev} to={to} state={state} waited={waited}s")
        _reach(r, to, state)
    return (1 if state in FAILED or state == "runner-failed" else 0), state


LAST_DELIVER = ".last-deliver-"   # + unit: {state, rev, at[, reopened]} of the unit's newest deliverer (reconcile's escalation)


def _record_delivery(to, unit, rev, state, reopened=None) -> None:
    rec = {"state": state, "rev": rev, "at": util.now_iso()} | ({"reopened": reopened} if reopened else {})
    try:
        util.write_json(inbox.box(to) / f"{LAST_DELIVER}{unit}", rec)
    except (OSError, ValueError) as exc:
        log.log("hooks", f"deliver: cannot record {unit}'s last delivery: {exc}")


def last_delivery(to, unit):
    """The unit's newest recorded deliverer state in `to`'s inbox ({state, rev, at}), or None."""
    try:
        last = util.read_json(inbox.box(to) / f"{LAST_DELIVER}{unit}", default=None)
    except (OSError, ValueError, util.JsonError):
        return None
    return last if isinstance(last, dict) else None


# ---- `orche deliver --remind <unit>` (reconcile's silent pane unit) --------------

REMIND_OK = ("nudged", "queued", "user-typing", "already-reported")
REMIND_REASON = re.compile(r"idle \d{1,4} min|TIMEBOX \d{1,2}h\d{1,2}m passed")   # the only reasons (fullmatch)


def remind_text(unit, rev, reason) -> str:
    return (f"[orche] report due: {unit} rev {rev} — {reason}; file your report now with what you have "
            f"(orche report …), then stop at a safe boundary. Already reported? Ignore this line.")


def remind(reg, unit, reason) -> tuple:
    """Type the report-due line into the unit's target pane once: (exit code, state). Exit 2 as
    deliver_unit, and `bad-reason` for a reason that is not REMIND_REASON; `already-reported` (exit 0)
    when the report arrived before the send."""
    if not REMIND_REASON.fullmatch(str(reason or "")):
        return 2, "bad-reason"
    r = roster.Roster(reg)
    b = brief.find(reg, unit)
    if b is None or b.rev == 0:
        return 2, "no-brief"
    t = r.resolve_to(b.to, b.project)
    if t is None:
        return 2, "unknown-target"
    if t.status == "retired":
        return 2, "retired-target"
    to, state, waited = t.session, "nudge-failed", 0

    def needed():
        return not _reported(b, to)
    started = time.monotonic()
    try:
        if not needed():
            state = "already-reported"
        else:
            with _lock(to, DELIVER_LOCK, LOCK_WAIT_S) as ok:
                if not ok:
                    state, waited = "locked", int(time.monotonic() - started)
                else:
                    state, waited = _type(to, remind_text(unit, b.rev, reason), strict=False,
                                          wait_s=DELIVER_WAIT_S, still_needed=needed, owner=_owner_pane(r, to))
            if state == "nothing-pending":
                state = "already-reported"
    except Exception as exc:  # noqa: BLE001 - the events line is always written
        log.log("hooks", f"deliver: remind {unit}: {type(exc).__name__}: {exc}")
        state, waited = "nudge-failed", int(time.monotonic() - started)
    finally:
        log.log("events", f"remind unit={unit} rev={b.rev} to={to} state={state} waited={waited}s")
    return (0 if state in REMIND_OK else 1), state
