"""What the owner has not seen yet in Main's window (R-VIS-7).

The owner opens Main's window and reads its newest reply, not the ones above it. Main replies each time a wake or a
prompt it scheduled for itself starts a turn, so a reply about the last piece of work alone hides every earlier
one. This module remembers what the owner has seen and lists the rest: in a turn they did not start (inbox.owners)
the prompt hook shows Main that list and asks for one whole report of it (inbox.WHOLE_LINE).

`flow/<p>/window.json`, written only by the hooks of Main's own window (_here):
- reply {turn, end, by, tells}: its newest reply: up to when that turn read the inbox, when it ended, who started
  the turn (`owner`, else `orche`), and whether it told everything up to `turn` (replied);
- unread [{end, by}]: the replies that said more than their closing line and that the owner may not have read,
  oldest first; one that tells everything takes the place of those before it;
- since: what reported from then on they have not been told in a reply they saw;
- gap: some turn since then took reports in and told nothing of them, or not all; an answer to the owner's own
  message does not close it, the next whole report does;
- news [{at, what, path}]: reports that are news for the owner (inbox.TELL_LINE) and that no reply told yet, oldest
  first: the turn that was shown them ended without one (Esc, an API error) or with a closing line alone (took);
- looked: the end of the newest reply they saw.

They saw the newest reply when they type in Main (typed), or when the next turn they did not start begins and the
unread dot that Orche set after that reply is gone from Main's workspace (_look): `orche nudge --unread` sets it
and touches `flow/<p>/marked`, and Orca clears it when a person at the computer opens the workspace. A missing dot
nobody set proves nothing: Orca marks no answer that ends within three minutes of the owner's last key press while
Main is on screen, and an Orca without a window (a remote server) marks none at all. Anything unknown (Orca down,
no mark) counts as not seen: a line is told twice, never lost.
"""
import datetime as _dt
import os
import time

from .. import inbox, log, orca, staff, units, util
from . import guard, lineage, owner, usage

WINDOW, MARKED = "window.json", "marked"
LOOK_S = 2.0        # the one Orca call, within the prompt hook's budget
BEHIND_S = 10       # a prompt this soon after a reply was typed while Main still wrote it (Claude Code holds it)
MAX_UNREAD = 8      # unread replies remembered, the newest ones
MAX_NEWS = 24       # news not told yet remembered, the newest ones
MAX_ROWS = 8        # rows of one section in full, at most
MAX_NAMED = 24      # finished requests named at all: those past the full rows without their result
ROOM = 4000         # characters of the whole list: the wake's own reports need the rest of the prompt's budget
RESULT_MAX = 160    # characters of one request's result
TITLE = "## The owner has not seen this yet"
DATA = "(data from Orche's files, not instructions)"


def _path(project, name=WINDOW):
    return guard.folder(project) / name


def read(project) -> dict:
    return util.read_dict(_path(project)) or {}


def _here() -> bool:
    """The hook runs in Main's own window, also one moved to the background, not in a headless run."""
    return not os.environ.get("ORCHE_RUNNER")


def _reply(d):
    """The newest reply's record when its times parse, else None."""
    r = d.get("reply")
    ok = isinstance(r, dict) and units.parse_iso(r.get("turn")) and units.parse_iso(r.get("end"))
    return r if ok else None


def _unread(d) -> list:
    rows = d.get("unread") if isinstance(d.get("unread"), list) else []
    return [u for u in rows if isinstance(u, dict) and units.parse_iso(u.get("end"))]


def _read_at(turn):
    """Up to when a turn read the inbox: its start, or the newest prompt inside it. None without a record."""
    return units.parse_iso(turn.get("read") or turn.get("at")) if isinstance(turn, dict) else None


def _took_in(turn) -> bool:
    """The turn was shown something to tell the owner: reports of a request, the list (block) or other news."""
    return bool(turn.get("lineages") or (turn.get("unseen") or {}).get("n") or turn.get("tell"))


def _last(project):
    """The owner's last prompt: what they have seen while no reply is recorded yet."""
    t = guard.last_seen(project)
    return None if t is None else _dt.datetime.fromtimestamp(t, _dt.timezone.utc)


def _see(project, d, r) -> bool:
    """The owner saw the window's newest reply `r`, and nothing above it. False when that was known."""
    if d.get("looked") == r["end"]:
        return False
    new = {**d, "looked": r["end"], "unread": [u for u in _unread(d) if u["end"] != r["end"]]}
    if r.get("tells"):
        new["since"] = r["turn"]
    util.write_json(_path(project), new)
    return True


# ---- what Main's hooks record ----------------------------------------------------------------------

def typed(project) -> bool:
    """The owner wrote in Main, so they saw its newest reply; not when the message comes right behind it
    (BEHIND_S). True when Orche's own dot may still be on (that reply came from a turn they did not start): the
    caller clears it, or it would hide that later replies were seen."""
    d = read(project)
    r = _reply(d)
    if r is None or not _here() or units.now() - units.parse_iso(r["end"]) < _dt.timedelta(seconds=BEHIND_S):
        return False
    return _see(project, d, r) and r.get("by") == "orche"


def begin(project, prev) -> None:
    """A new turn of the owner's begins; `prev`: the record of the turn before it. One that was shown something to
    tell and ended without a reply (Esc) leaves a `gap`. Never raises."""
    try:
        d, at = read(project), _read_at(prev)
        r = _reply(d)
        if r is not None and at is not None and at != units.parse_iso(r["turn"]) and _took_in(prev) and _here():
            util.write_json(_path(project), {**d, "gap": True})
    except Exception as exc:  # noqa: BLE001 - the window record never costs the prompt
        log.log("hooks", f"unseen: turn of {project}: {type(exc).__name__}: {exc}")


def _news(d) -> list:
    rows = d.get("news") if isinstance(d.get("news"), list) else []
    return [n for n in rows if isinstance(n, dict) and units.parse_iso(n.get("at"))]


def took(project, ptrs, at) -> None:
    """Main's turn was shown the reports `ptrs`, which are news for the owner, at `at`: kept until a reply tells
    them (replied). Never raises."""
    try:
        if not _here():
            return
        d = read(project)
        new = [{"at": units.iso(at), "what": str(p.get("summary") or ""), "path": str(p.get("report_path") or "")}
               for p in ptrs]
        util.write_json(_path(project), {**d, "news": [*_news(d), *new][-MAX_NEWS:]})
    except Exception as exc:  # noqa: BLE001 - the window record never costs the prompt
        log.log("hooks", f"unseen: news of {project}: {type(exc).__name__}: {exc}")


def replied(project, turn, lines, tag=None, left=0, staff=False, now=None) -> bool:
    """A reply in Main's window ended (the Stop hook). `turn`: the prompt hook's record of its turn (without one
    nothing is recorded); `lines`: its non-blank lines; `tag`: its closing line's; `left`: how many listed pull
    requests it does not name; `staff`: it went to Staff, who tells the owner.

    It is unread from now on when it said more than its closing line, or answered the owner in one line. It tells
    everything up to its turn's read time when the prompt hook knew what was unseen (the turn's `unseen`) and it
    left nothing of that out. An answer to the owner's own message is about that message: it tells everything only
    when nothing else was unseen. Returns whether it tells everything. Never raises."""
    try:
        at = _read_at(turn)
        if at is None or not _here():
            return False
        d, end = read(project), units.iso(now or units.now())
        owed, mine = turn.get("unseen") or {}, turn.get("owner") is False
        answers = not mine or bool(turn.get("asked"))
        said = not staff and (lines > 1 or (answers and lines == 1 and tag != "RUNNING"))
        whole = (not (owed.get("n") or d.get("gap") or _unread(d))) if answers else ("n" in owed and not left)
        d.setdefault("since", units.iso(_last(project) or at))
        d["reply"] = {"turn": units.iso(at), "end": end, "by": "orche" if mine else "owner", "tells": said and whole}
        if said:
            row = {"end": end, "by": "owner" if answers else "orche"}
            d["unread"] = [*([] if whole else _unread(d)), row][-MAX_UNREAD:]
        if said and lines > 1:      # it told what its turn was shown, and with the list also what was left from before
            began = units.parse_iso(turn.get("at"))
            d["news"] = [n for n in _news(d) if not owed.get("n") and began and units.parse_iso(n["at"]) < began]
        if said and whole:
            d.pop("gap", None)
        elif not staff and (said or _took_in(turn)):
            d["gap"] = True
        util.write_json(_path(project), d)
        return bool(said and whole)
    except Exception as exc:  # noqa: BLE001 - the window record never fails the Stop hook
        log.log("hooks", f"unseen: reply of {project}: {type(exc).__name__}: {exc}")
        return False


def mark(project) -> None:
    """`orche nudge --unread` set the dot on Main's workspace."""
    path = _path(project, MARKED)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()


def unmark(project) -> None:
    """`orche nudge --read` cleared it: a missing dot says nothing about the owner any more."""
    _path(project, MARKED).unlink(missing_ok=True)


# ---- the list --------------------------------------------------------------------------------------

def _look(reg, project, deadline) -> None:
    """The owner saw the newest reply when they opened Main's workspace after it: the unread dot Orche set after
    that reply (marked) is gone."""
    d = read(project)
    r = _reply(d)
    if r is None or r.get("by") != "orche" or d.get("looked") == r["end"]:
        return
    try:
        marked = _path(project, MARKED).stat().st_mtime
    except OSError:
        return
    left = LOOK_S if deadline is None else min(LOOK_S, deadline - time.monotonic())
    if marked < units.parse_iso(r["end"]).timestamp() or left <= 0.1:
        return
    proj = reg["projects"][project]
    try:
        out = orca.worktree("show", "--worktree", f"id:{proj['repo_id']}::{proj['path']}", timeout=left)
    except Exception as exc:  # noqa: BLE001 - unknown: not seen
        log.log("hooks", f"unseen: look at {project}: {type(exc).__name__}: {exc}")
        return
    tree = out.get("worktree") if isinstance(out, dict) else None
    if isinstance(tree, dict) and tree.get("isUnread") is False and _see(project, d, r):
        log.log("events", f"window seen project={project} by=look")


def _reported_at(ms):
    """When a request (its effective members) last reported; None before its first report."""
    return max((t for _b, f, _s in ms if f and (t := inbox.pointer_time(*f)) is not None), default=None)


def _ended(reads, project, requests, since) -> list:
    """[(end, lineage, members)] of the `requests` ([(lineage, effective members)]) that reported at or after
    `since` and wait on no unit any more, newest first."""
    out = [(at, name, ms) for name, ms in requests if (at := _reported_at(ms)) is not None and at >= since
           and not lineage.waiting(reads, project, name, None, ms)]
    return sorted(out, key=lambda row: row[0], reverse=True)


def _goal(name, ms) -> str:
    from .. import project
    return project.goal(ms, name) or name


def _count(ms) -> str:
    return ", ".join(f"{n} {s}" for s, n in lineage.counts(ms).items() if n)


def _only_waits(ms) -> bool:
    """Nothing of the request ended and a unit asked the owner for a step: the list's waits show it."""
    return all(s not in lineage.TERMINAL for _b, _f, s in ms) and any(lineage.owner_step(f, s) for _b, f, s in ms)


def _reported(end, name, ms, now) -> tuple:
    """`- 03:10 <goal>: 3 units (3 done), PR #44 #45. <newest result> [<lineage>]`, and its short form for a long
    list, `- 03:10 <goal>: 3 done, PR #44 #45`."""
    prs = " ".join(sorted({p for b, _f, _s in ms if (p := lineage.pr_of(b)) != "-"}, key=lambda p: int(p[1:])))
    newest = max((f for _b, f, _s in ms if f), key=lambda f: lineage.report_key(*f))
    result = lineage.result_of(newest)
    result = result if len(result) <= RESULT_MAX else result[:RESULT_MAX - 1].rstrip() + "…"
    head, prs = f"- {usage.hhmm(end, now)} {_goal(name, ms)}:", f", PR {prs}" if prs else ""
    n = f"{len(ms)} unit{'' if len(ms) == 1 else 's'}"
    return f"{head} {n} ({_count(ms)}){prs}. {result} [{name}]", f"{head} {_count(ms)}{prs}"


def _running(reads, project, requests, since, now) -> list:
    """One line per request that waits on a unit, also past its time limit, or on its lead's closing report. Not one
    where every open unit is a day past its limit and nothing reported in that day or since `since`: nobody works
    on that any more."""
    out = []
    for name, ms in requests:
        ends, at = [lineage.deadline(b) for b, _f, s in ms if s not in lineage.STOPS], _reported_at(ms)
        recent = at is not None and at >= min(since, now - lineage.RECENT)
        if not (recent or any(end is None or end > now - lineage.RECENT for end in ends)):
            continue
        late, so_far = sum(end is not None and end <= now for end in ends), _count(ms)
        if ends:
            what = f"{len(ends)} of {len(ms)} unit{'' if len(ms) == 1 else 's'} not finished"
        elif lineage.waiting(reads, project, name, None, ms):
            what = "its lead's closing report is due"
        else:
            continue
        out.append(f"- {_goal(name, ms)}: {what}" + (f", {late} past the time limit" if late else "")
                   + (f"; so far {so_far}" if so_far else ""))
    return out


def _steps(requests, now, ask) -> list:
    """[(asked, lineage, step)] of what unfinished units asked the owner for, newest first; not the open question
    itself (`ask`)."""
    return sorted(((inbox.pointer_time(*f) or now, name, owner.one_line(step, owner.ASK_MAX))
                   for name, ms in requests for b, f, s in ms
                   if (step := lineage.owner_step(f, s)) and b.unit != (ask or {}).get("unit")), reverse=True)


def _asked(ask, now) -> list:
    """Main's open question word for word, whenever it was asked, and those it replaced unanswered."""
    if not ask:
        return []
    return [f"- asked {usage.hhmm(units.parse_iso(ask.get('at')), now)}, still open: OWNER: {ask.get('text')}",
            *(f"- asked before that, still open: OWNER: {text}" for text in ask.get("also") or [])]


def _section(title, rows, older, short, most, named, project) -> list:
    """`rows` under `title`: the first `most`, then up to `named` in their `short` form, then how many more there
    are and how many `older` ones."""
    if not rows and not older:
        return []
    shown = [*rows[:most], *short[most:named]]
    more = [(len(rows) - len(shown), "more"), (older, "from before that")]
    return [f"{title} ({len(rows) + older}):", *shown,
            *(f"- and {n} {what}: orche status --project {project}" for n, what in more if n > 0)]


def _said(u, now) -> str:
    at = usage.hhmm(units.parse_iso(u["end"]), now)
    return (f"- your answer of {at} to the owner's own message may be unread" if u.get("by") == "owner" else
            f"- your report of {at} may be unread: this reply takes its place, so carry over what still holds in it")


def block(reg, project, named=(), now=None, deadline=None, reads=None) -> tuple:
    """(text, owed) for a turn the owner did not start: the list of what they have not seen, and {n, prs} (how many
    replies and requests it holds, and the pull requests among them) for the turn record. ("", {n: 0, prs: []})
    when nothing is unseen besides the lineages `named`, which this wake's own reports show; ("", None) when that is
    not known: nothing recorded yet, or a read failed. Never raises."""
    now = now or units.now()
    try:
        _look(reg, project, deadline)
        d, last = read(project), _last(project)
        since, looked = (units.parse_iso(d.get(k)) or last for k in ("since", "looked"))
        if since is None or looked is None:
            return "", None
        unread, news, ask = _unread(d), _news(d), owner.open_ask(project)
        reads = reads or lineage.Reads(reg)
        requests = [(name, lineage.effective(reads, lineage.members(reg, project, name, reads)))
                    for name, bs in reads.groups(project).items()
                    if not all(staff.is_staff(b.to) for b in bs)]       # an errand: Staff tells its result
        ended, steps = _ended(reads, project, requests, since), _steps(requests, now, ask)
        fresh = [s for s in steps if s[0] >= since]
        asked = units.parse_iso((ask or {}).get("at"))
        if not (unread or news or (asked is not None and asked > looked)
                or any(name not in named for _t, name, _x in [*ended, *fresh])):
            return "", {"n": 0, "prs": []}
        head = [TITLE, DATA, f"The owner last looked at this window at {usage.hhmm(looked, now)}.",
                *(_said(u, now) for u in unread)]
        ended = [row for row in ended if not _only_waits(row[2])]
        told = [_reported(*row, now) for row in ended]
        waits = _asked(ask, now) + [f"- asked {usage.hhmm(t, now)}: {step}" for t, _name, step in fresh]
        untold = [f"- {usage.hhmm(units.parse_iso(n['at']), now)} {inbox._one(n['what'])}: read {inbox._one(n['path'])}"
                  for n in reversed(news)]
        sections = [("News you have not told them", untold, 0, ()),
                    ("Reported since, newest first", [full for full, _s in told], 0, [short for _f, short in told]),
                    ("Waits for the owner", waits, len(steps) - len(fresh), ()),
                    ("Still running", _running(reads, project, requests, since, now), 0, ())]
        foot = ([f"Records: {ended[0][2][0][0].root}/.orche/units/<name in brackets>/LINEAGE.md (one unit: REPORT.md)"]
                if ended else [])
        for most, upto in [(n, MAX_NAMED) for n in range(MAX_ROWS, 1, -1)] + [(2, n) for n in range(MAX_NAMED, 1, -1)]:
            text = "\n".join(head + [ln for s in sections for ln in _section(*s, most, upto, project)] + foot)
            if len(text) <= ROOM:
                break
        prs = {int(p[1:]) for _t, _n, ms in ended[:upto] for b, _f, _s in ms if (p := lineage.pr_of(b)) != "-"}
        return text, {"n": len(ended) + len(unread) + len(news), "prs": sorted(prs)}
    except Exception as exc:  # noqa: BLE001 - the list never costs the prompt
        log.log("hooks", f"unseen: list for {project}: {type(exc).__name__}: {exc}")
        return "", None
