#!/usr/bin/env python3
"""UserPromptSubmit hook: triage a Main prompt, then inject the session's pending pointers.

Triage (lib/orche/triage.py, off unless `triage.enabled`) may route a simple prompt straight to a
division and print `{"decision": "block", ...}` so Main spends no turn; otherwise the prompt reaches
Main and the inbox text (plus any triage note) is printed and injected, within inbox.BUDGET characters
(Claude Code caps hook stdout at 10,000). A project's CEO Staff (ORCHE_SESSION `staff-<project>`) gets no
triage: its turn record is written, then its current rules when the session was given another version, its
pending errand results and Main's replies (drained), and the exchanges between the owner and that project's
Main since its last prompt (staff.prompt_text), within the same budget. A Main's terminal is recorded for the bell; a Main identified
without ORCHE_SESSION is marked for the heartbeat, and Main's own pane clears the mark (roster.note_pane).
A pane that lost its session name (`/branch`, `/clear <name>`) gets it back: the same text goes out as JSON
with `sessionTitle` (_emit). Fail-open.
"""
import json
import os
import sys
import time

STARTED = time.monotonic()

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))

from orche import pyguard  # noqa: E402  (before any other orche module)

if not pyguard.check_hook("report_inject"):
    sys.exit(0)  # fail-open: the hook does nothing, a gate allows


def _kick():
    """Start a reconcile pass when the heartbeat is stale (reconcile.kick); never fails the hook."""
    try:
        from orche import reconcile
        reconcile.kick()
    except Exception as exc:  # noqa: BLE001 - fail-open
        try:
            from orche import log
            log.log("hooks", f"reconcile kick: {type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass


def _emit(text, who, payload):
    """Print the text to inject; as JSON with `sessionTitle` when this pane lost its name (roster.lost_name)."""
    from orche import roster
    name = roster.lost_name(who, payload.get("session_title"))
    if name:
        out = {"hookEventName": "UserPromptSubmit", "sessionTitle": name}
        print(json.dumps({"hookSpecificOutput": out | ({"additionalContext": text} if text else {})},
                         ensure_ascii=False))
    elif text:
        print(text)


BARE_DRAIN = r"\s*(\[drain\]|/drain)\s*"


def _owner_seen(payload, who):
    """The owner typed in Main: restart the project's autonomy window (lib/orche/flow/guard.py), answer the
    project's open ask (lib/orche/flow/owner.py: no more re-notifications) and take Main's newest reply as seen
    (lib/orche/flow/unseen.py; the unread dot Orche set on its workspace goes). A prompt the owner did not write
    (inbox.owners: Orche's lines, a finished background task, one Main scheduled for itself) and a bare drain do
    not count."""
    try:
        import re
        from orche import inbox
        from orche.flow import guard, owner, unseen
        m = who.member
        prompt = str(payload.get("prompt") or "")
        if (m is None or m.kind != "main" or not inbox.owners(payload)
                or re.fullmatch(BARE_DRAIN, prompt, re.IGNORECASE)):
            return
        guard.owner_seen(m.project)
        owner.answer(m.project)
        if unseen.typed(m.project):
            inbox.wake(m.session, read=True)
    except Exception as exc:  # noqa: BLE001 - fail-open
        from orche import log
        log.log("hooks", f"report_inject: owner-seen: {type(exc).__name__}: {exc}")


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or payload.get("agent_id"):
            return 0
        from orche import inbox, registry, roster, triage
        r = roster.Roster(registry.load())
        who = r.identify(payload.get("cwd") or os.getcwd(), transcript=payload.get("transcript_path"))
        roster.note_pane(who)   # Main's terminal for the bell; a Main outside Orche's pane command is marked
        from orche import staff
        if staff.is_staff(who.session):
            if os.environ.get("ORCHE_RUNNER"):   # an errand's own prompt: never Staff's turn, items or exchanges
                return 0
            key = staff.project_of(r.reg, who.session)
            text = staff.prompt_text(r.reg, key, inbox.BUDGET, payload) if key is not None else ""
            _emit(text, who, payload)
            _kick()
            return 0
        _owner_seen(payload, who)          # before triage: a routed prompt is still the owner's word
        outcome = triage.handle(payload, STARTED, r, who)   # never raises
        if outcome.block is not None:
            print(json.dumps(outcome.block, ensure_ascii=False))
            if who.session:
                inbox.unmark(who.session)  # every prompt removes the wake marker
                inbox.rearm(who.session)   # Main spends no turn: pending reports still need their wake
            _kick()
            return 0
        # The hook budget runs from STARTED, less the time a classifier call was in flight; the whole
        # stdout (note included) stays within inbox.BUDGET, under Claude Code's 10,000 characters.
        note = outcome.note or ""
        text = inbox.handle_prompt(payload, STARTED + outcome.model_s, r, who,
                                   budget=max(0, inbox.BUDGET - len(note) - 2) if note else inbox.BUDGET)
        text = "\n\n".join(t for t in (outcome.note, text) if t)
        _kick()
        _emit(text, who, payload)
    except Exception as exc:  # noqa: BLE001 - fail-open
        try:
            from orche import log
            log.log("hooks", f"report_inject: {type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
