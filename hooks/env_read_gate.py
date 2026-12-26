#!/usr/bin/env python3
"""PreToolUse gate: deny direct reads of secrets (`.env` files, keys, `secrets/` dirs, environment
dumps, secret managers; rules and gaps in `lib/orche/envgate.py`) and of the stored Jev key
(keychain value lookups, ORCHE_HOME/secrets/jev.key, orche's key API, keys fed to orche's stdin
flags; `lib/orche/jevgate.py`). Both rule sets look at command words and tool paths, never at text
that merely mentions a secret (a Markdown file about `.env`, a commit message, a search pattern),
except the Jev key file's full ORCHE_HOME path, which is refused anywhere in a command.

A third rule keeps context small: a Read or Grep path, or a Bash command word, naming a Claude Code
transcript (a path through `/.claude/projects/` or `/claude-profiles/` ending in `.jsonl`) is
refused, because one transcript refills the context and forces a compaction. `orche metrics` reads
transcripts as a CLI, outside the model, and is not affected.

A fourth rule keeps Main's turns few: for Main (ORCHE_SESSION `main-<project>`) the Monitor tool,
a Bash, Agent or Task call with `run_in_background: true`, and a foreground Bash wait loop (`sleep`
in a `while`/`until`/`for` loop, `gh pr checks --watch`, `gh run watch`) are refused. Each finished
background task starts a Main turn that re-reads the whole context, while units report and the
merge queue lands or fails into Main's inbox and Orche wakes Main once per lineage. Main's own
foreground subagent is refused for heavy work too (a Fable or Mythos model, effort high or above, an
execution or deep-reasoning agent): it would hold Main's turn while the owner's next request waits, so
that work goes to a unit with the model as MODEL in the brief. Quick lookups keep every other subagent.

A fifth rule keeps the CEO Staff read-only: for ORCHE_SESSION `staff-<project>` a Bash command that runs
`orche dispatch`, a queue action, an HR change, `git commit|push` or `gh pr merge|create` is refused
(`lib/orche/staff.py`; the scope gate refuses its file edits).

A sixth rule keeps every program that an Orche session did not start alive: a command that would end one, by
name, pattern, port or all at once, is refused, and so is one that stops the machine (`lib/orche/killgate.py`).

Denies only on a positive match; prints nothing otherwise (no auto-allow). Internal error -> allow +
log, except that the secret rules ("too complex") and the kill gate refuse a command they cannot finish checking.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))

from orche import pyguard  # noqa: E402  (before any other orche module)

# This gate is self-contained stdlib code that also runs on old interpreters, so an old Python
# is logged but the gate keeps denying positive matches (stronger than allowing everything).
pyguard.check_hook("env_read_gate")

from orche import envgate, jevgate, killgate, staff  # noqa: E402  (stdlib only, old-interpreter safe like this file)

REASON = envgate.REASON
JEV_REASON = jevgate.REASON
TRANSCRIPT_REASON = ("[orche] transcripts are never read into a session: one refills the context and forces a "
                     "compaction. orche metrics summarizes them; orche status carries the state.")
TRANSCRIPT = re.compile(r"/(?:\.claude/projects|claude-profiles)/\S*\.jsonl")
WAIT_REASON = ("[orche] Main does not wait or watch: units report and the merge queue lands or fails into your "
               "inbox, and Orche wakes you once per lineage. Dispatch the work (orche dispatch), ask a project "
               "(orche ask), or end the turn.")
HEAVY_REASON = ("[orche] Main stays free for the owner's next request: heavy work (a Fable or Mythos model, effort "
                "high or above, an execution or deep-reasoning agent) goes to a unit by orche dispatch, with the "
                "model as MODEL in the brief, where it runs without limits. Main's own subagents are quick lookups.")
HEAVY_AGENTS = ("deep-reasoner", "exec", "fork")
HEAVY_MODEL = re.compile(r"fable|mythos", re.IGNORECASE)
HEAVY_EFFORT = ("high", "xhigh", "max")
_WORD = r"(?:^|[;&|(){}\n]|\bdo|\bthen|\belse)\s*"   # a command word's start
LOOP = re.compile(_WORD + r"(?:while|until|for)\b")
SLEEP = re.compile(_WORD + r"sleep\b")
WATCH = re.compile(r"\bgh\s+(?:pr\s+checks\b[^;&|\n]*\s--watch\b|run\s+watch\b)")


def jev_denied(tool, tool_input):
    """True when the call would read the stored Jev key or hand one to orche (or cannot be checked)."""
    return jevgate.reason(tool, tool_input) is not None


def denied(tool, tool_input):
    """True when the call would read a secret file or the environment (or cannot be checked)."""
    return envgate.reason(tool, tool_input) is not None


def transcript_reason(tool, tool_input):
    """TRANSCRIPT_REASON when a Read or Grep path, or a Bash command word, names a transcript; None."""
    if tool == "Read":
        target = tool_input.get("file_path")
    elif tool == "Grep":
        target = tool_input.get("path")
    elif tool == "Bash":
        target = tool_input.get("command")
    else:
        return None
    return TRANSCRIPT_REASON if TRANSCRIPT.search(str(target or "")) else None


def wait_reason(tool, tool_input, session):
    """WAIT_REASON when Main (`main-<project>`) would watch or wait in the background or in a foreground
    wait loop; None for every other call and every other session."""
    if not str(session or "").startswith("main-"):
        return None
    if tool == "Monitor":
        return WAIT_REASON
    if tool in ("Bash", "Agent", "Task") and tool_input.get("run_in_background") is True:
        return WAIT_REASON
    if tool == "Bash":
        command = str(tool_input.get("command") or "")
        if (LOOP.search(command) and SLEEP.search(command)) or WATCH.search(command):
            return WAIT_REASON
    return None


def heavy_reason(tool, tool_input, session):
    """HEAVY_REASON when Main (`main-<project>`) would run heavy work in its own foreground subagent: a Fable or
    Mythos model, effort high or above, or an execution or deep-reasoning agent type; None for every other
    call and every other session."""
    if tool not in ("Agent", "Task") or not str(session or "").startswith("main-"):
        return None
    kind = str(tool_input.get("subagent_type") or "")
    if (HEAVY_MODEL.search(str(tool_input.get("model") or ""))
            or str(tool_input.get("effort") or "").lower() in HEAVY_EFFORT
            or kind in HEAVY_AGENTS or kind.startswith("codex:")):
        return HEAVY_REASON
    return None


def staff_reason(tool, tool_input, session):
    """staff.DENY when a CEO Staff's (`staff-<project>`) Bash command would change something; None for every
    other session."""
    if tool != "Bash" or not staff.is_staff(session):
        return None
    return staff.reason(tool, tool_input)


def _session(payload):
    """ORCHE_SESSION, for the role rules: in a session that Claude Code's background service hosts, which has the
    environment of another window, its own first (roster.own_env)."""
    if os.environ.get("CLAUDE_JOB_DIR"):
        from orche import roster
        roster.own_env(payload)
    return os.environ.get("ORCHE_SESSION")


def _log_denial(tool, reason):
    """One events line per denial: the gate, the session, the tool and the reason's first 160 characters
    (the reason names only the matched token or path; never file contents or the command). Best-effort."""
    try:
        from orche import log
        what = " ".join(str(reason).split())[:160]
        log.log("events", f"gate=env_read session={os.environ.get('ORCHE_SESSION') or '-'} tool={tool or '-'} "
                f"what={what}")
    except Exception:  # noqa: BLE001 - logging never changes the decision
        pass


def main():
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or os.environ.get("ORCHE_KEYMASTER") == "1":
            return 0
        tool, tool_input = payload.get("tool_name"), payload.get("tool_input") or {}
        reason = (jevgate.reason(tool, tool_input) or envgate.reason(tool, tool_input)
                  or transcript_reason(tool, tool_input))
        if reason is None:
            me = _session(payload)
            reason = (wait_reason(tool, tool_input, me) or heavy_reason(tool, tool_input, me)
                      or staff_reason(tool, tool_input, me) or killgate.reason(tool, tool_input, me))
        if reason is None:
            return 0
    except Exception as exc:  # noqa: BLE001 - gates allow on internal error
        try:
            from orche import log
            log.log("hooks", f"env_read_gate: {type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass
        return 0
    _log_denial(tool, reason)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
