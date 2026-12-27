"""A unit goes on instead of starting over: every later run of a unit resumes the conversation its last Claude
run kept (`claude --resume`), whatever ended that run: a changed brief (AMEND stops the worker, the next run
starts seconds later), its TIMEBOX, a usage limit, a runner that died, or the worker's own word (blocked, failed,
done). It knows the files it opened and what it tried, so the new run costs what is new.

What it needs is in the unit's PROGRESS.json, key `session` (runs/progress.py): `id`, `root` (the transcript root
of the Claude config dir it ran under: a heartbeat's run may have another), `model`, `to`, `worktree`, `rev`,
`base` and `head` (HEAD where its work began and where its last run ended), `orders` (the numbers of the standing
orders it was given; null: all), `spent` (the conversation's dollars: a resumed result reports the whole conversation's
total) and `end`. past() is None, and the run starts fresh,
without them, for another model, target or worktree, without the conversation's file (Claude Code keeps one 30 days),
and for a revision that is done. A Codex run keeps no record here and always starts fresh.
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .. import brief, pictures, templates
from . import orders, progress

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")


@dataclass(frozen=True)
class Past:
    """The conversation a unit's next run goes on with."""
    file: Path          # its transcript: `--resume` takes the path from any folder and any config dir
    id: str
    rev: int            # the brief revision it was given last
    base: str | None    # HEAD where its unfinished work began, when that work holds commits
    head: str | None    # HEAD where its last run ended
    spent: float        # its dollars so far
    end: str            # the status its last run filed, or lost
    orders: list | None = None      # the numbers of the standing orders it was given (runs/orders.py); None: all

    def began(self, head, head_before):
        """HEAD where the unit's work began, for a run that starts at `head`: its commits before a time-out or a stop
        are its own still. `head_before` when it has none, or when somebody else moved the worktree since."""
        return self.base if self.base and self.head == head else head_before


def facts(job, head_before, was=None) -> dict:
    """The `session` facts of a run that starts now (progress.Recorder adds the rest)."""
    from .. import metrics
    return {"root": str(was.file.parent.parent if was is not None else metrics.default_root()), "to": job.to,
            "worktree": str(job.worktree), "rev": job.rev, "base": head_before, "orders": job.orders}


def past(job, model) -> Past | None:
    """The conversation `job`'s run on `model` goes on with, from the unit's last progress record; else None."""
    rec = (progress.read(job.unit_dir / progress.FILE) or {}).get("session")
    if not isinstance(rec, dict) or not isinstance(rec.get("id"), str) or not _ID.fullmatch(rec["id"]):
        return None
    if (rec.get("model"), rec.get("to"), rec.get("worktree")) != (model, job.to, str(job.worktree)):
        return None
    done, rev = rec.get("end") == "done", rec.get("rev")
    if not isinstance(rev, int) or done and rev >= job.rev:
        return None
    try:
        file = next(Path(str(rec.get("root") or os.devnull)).glob(f"*/{rec['id']}.jsonl"), None)
    except OSError:
        return None
    if file is None:
        return None
    spent, base, head, told = rec.get("spent"), rec.get("base"), rec.get("head"), rec.get("orders")
    return Past(file, rec["id"], rev, None if done or base == head else base, head,
                float(spent) if isinstance(spent, (int, float)) and not isinstance(spent, bool) else 0.0,
                rec.get("end") or "lost", told if isinstance(told, list) else None)


def prompt(job, was, footer) -> str:
    """The stdin of a run that goes on with `was`: what changed since the revision the conversation has (the
    notes, new pictures and standing orders, the whole `## Brief` section), or that nothing did; the sync note;
    `footer`."""
    news, parts = f"Your brief (rev {job.rev}) has not changed: finish what is left.", []
    if job.rev > was.rev:
        news = f"Your brief is now rev {job.rev}; it replaces the rev {was.rev} you had."
        notes = "\n".join(f"- rev {n}: {note}".replace("\n", "\n  ") for n, note in brief.notes(job.unit_dir).items()
                          if n > was.rev)
        shown = pictures.new(job.unit_dir, was.rev)
        notes += "\n- pictures the owner sent with it: " + ", ".join(map(str, shown)) if shown else ""
        had = orders.had(job, was).splitlines()
        new = [ln for ln in brief.standing(job.text).splitlines() if ln.strip() and ln not in had]
        parts = [f"## What changed\n{notes}", "\n".join(["## New standing orders", *new]) if new else "",
                 f"## Brief {job.unit}\n{brief.body(job.text).strip()}"]
    text = templates.load("run/resume.md", NEWS=news, BRIEF=job.brief).rstrip("\n")
    return "\n\n".join(x for x in (text, *parts, job.sync_note, footer) if x)
