"""The standing orders a worker's prompt carries: a long list is cut to what its task needs (R-PROMPT-2).

A project's orders pile up (206 of them, 156 KB, in the longest list measured) while a task needs a few, and a worker
pays for every one at its start and again in each turn. So from LARGE bytes of numbered orders on, one small call
before the worker starts reads the task and the whole list and answers with the numbers the worker could break or
needs to know. Its prompt then carries those orders, everything in the list that is no numbered order, and a line
that says where the others are (NOTE). STANDING.md and BRIEF.md keep every order.

The list is the call's system text, the same for every task of the project, so that the next pick within the hour reads
it from the prompt cache. Any failure (no answer, no known number in it) leaves the whole list. A unit that goes on in
its conversation (resume.py) is told only what the conversation lacks: Job.orders holds the numbers it has.
"""
import json
import re
import time

from .. import brief, headless, log, util, vendors
from . import history

KIND = "orders"             # the call's `kind` in the run history: spend (G4), not a run (G5)
LARGE = 12_000              # below this a pick costs about what the list does
MODEL, EFFORT, TIMEOUT_S = vendors.ALIASES["opus"], "low", 90
ASK = """You choose which standing orders of a software project a worker gets together with its task. The worker \
sees only the orders you pick. Pick every order it could break, or needs to know, while it does this task: rules for \
all work (git, tests, checks, reports), rules about the area, screen, asset, system or tool the task touches, and the \
owner's decisions about it. Leave out orders about other areas, orders a later one replaces, and orders that only tell \
the lead when to start work or how to report to the owner. When you are not sure, pick it. Answer with the numbers \
only, as one JSON list, nothing else.

STANDING ORDERS
"""
NOTE = ("{kept} of the project's {all} standing orders were picked for this task. Every order is in {brief}: read the "
        "others there before you touch something your brief does not name.")
_ORDER = re.compile(r"(\d+)\.\s")
_ADDONS = "\n## Add-on: "    # what follows is the add-ons' own text (dispatch.standing_text): its steps are no orders


def _lines(text):
    """(number, line) of each line of a list: the number of the order it belongs to (`<n>. ` at its start, or an
    indented line right under such a one), else None."""
    n = None
    for ln in text.partition(_ADDONS)[0].splitlines(keepends=True):
        m = _ORDER.match(ln)
        n = int(m.group(1)) if m else n if ln[0].isspace() and ln.strip() else None
        yield n, ln


def numbers(text) -> set:
    """The numbers of the orders in `text`."""
    return {n for n, _ln in _lines(text) if n is not None}


def cut(text, keep) -> str:
    """`text` without the orders whose number is not in `keep` (None: all of it)."""
    if keep is None:
        return text
    return "".join(ln for n, ln in _lines(text) if n is None or n in keep) + "".join(text.partition(_ADDONS)[1:])


def had(job, was) -> str:
    """The standing orders the conversation `was` of `job`'s unit was given."""
    return cut(brief.standing(brief.revision(job.unit_dir, was.rev)), was.orders)


def pick(job, cfg, was=None, **ends) -> None:
    """Cut the standing orders in `job.text` to the ones its task needs, with those the conversation `was` has, and set
    `job.orders` (their numbers) and `job.orders_note`; a short list, or a pick that failed, changes nothing. A revision
    the conversation has already had asks nothing. `ends`: what stops the call (headless.run)."""
    whole = brief.standing(job.text)
    if was is not None and was.rev == job.rev:
        keep = was.orders
    else:
        try:
            keep = _asked(job, whole, cfg, ends)
        except Exception as exc:  # noqa: BLE001 - the list is there without a pick
            keep = _all(job, f"{type(exc).__name__}: {exc}")
        if keep is not None and was is not None:
            keep |= numbers(had(job, was))
    if keep is None:
        return
    text = cut(whole, keep)
    job.orders, job.text = sorted(keep), job.text.replace(whole, text, 1)
    job.orders_note = NOTE.format(kept=len(numbers(text)), all=len(numbers(whole)), brief=job.brief)


def _all(job, why) -> None:
    log.log("hooks", f"runner: {job.unit}: no standing orders picked ({why}); the worker gets every one")


def _asked(job, whole, cfg, ends):
    """The numbers one small call picks from `whole` for `job`'s brief; None for a short list or without an answer."""
    known = numbers(whole)
    text = "".join(ln for n, ln in _lines(whole) if n is not None)
    if len(text.encode()) < LARGE:
        return None
    call = headless.Call("blank", MODEL, 1, TIMEOUT_S, effort=EFFORT, system=ASK + text)
    started, t = util.now_iso(), time.monotonic()
    res = headless.run(call, f"TASK for {job.to}\n{brief.body(job.text).strip()}\n", cfg, **ends)
    found = set() if res.problem else known & _numbers_in(res.text)
    history.attempt(job.project, job.rev, unit=job.unit, to=job.to, model=MODEL, effort=EFFORT, res=res,
                    started=started, finished=util.now_iso(), status="done" if found else "failed", kind=KIND, cfg=cfg)
    if not found:
        return _all(job, res.problem or "no number of an order in the answer")
    log.log("events", f"orders picked unit={job.unit} kept={len(found)} of={len(known)} usd={res.cost_usd or 0:g} "
                      f"s={time.monotonic() - t:.0f}")
    return found


def _numbers_in(text) -> set:
    """The whole numbers of the JSON list in `text` (words around it, numbers as strings: fine)."""
    text = str(text or "")
    try:
        got = json.loads(text[text.index("["):text.rindex("]") + 1])
    except ValueError:
        return set()
    return {int(x) for x in got if str(x).isdigit()}
