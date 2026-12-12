"""The done gate (SPEC §14.11): what a message claims, and whether a completion claim is proven.

One claim grammar for every reader. Three callers, each with its own SPEC rule set: the Stop hook
(`may_stop`: may this session stop?), `orche report` (`for_report`: may this pointer say done?) and
the runner (`after_run`: did this run prove its claim?). Only ledger-gated members (the Build
division, feature agents) need proof. Missing proof is returned in `Proof.missing`, never raised.
"""
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import ledger, shell, transcript, units

DONE_WORDS = ("done", "release-ready")            # completion claims; release-ready is filed as done (R-INBOX-1)
_MINIMUM = {"done": "type-check-only", "release-ready": "unit-test-verified"}
_PREFIX = "[orche] completion blocked: missing "
_SUFFIX = ". Record the verdict / update STATUS.md, then report again."
_EMPH = r"(?:\*\*|__|[*_`])*"                     # emphasis markers around STATUS and the word
_WORDS = r"(?:release-ready|done|blocked|failed|stop)(?![^\W_]|-)"    # never run on: done-ish, doneness
_LINE = re.compile(
    r"(?:(?![^\W_]).|\d+[.)])*?"                  # before STATUS: no letter or digit, except a list number
    r"STATUS" + _EMPH + r"[ \t]*:[ \t]*" + _EMPH + r"[ \t]*"
    r"(" + _WORDS + r")"                           # the status word
    r"(?!" + _EMPH + r"[ \t]*\|[ \t]*" + _EMPH + _WORDS + r")",      # `done|blocked|failed`: a template echo
    re.IGNORECASE)


@dataclass(frozen=True)
class Claim:
    """The message's STATUS line: `word` lower-case, `line` stripped, `index` in splitlines()."""
    word: str
    line: str
    index: int


@dataclass(frozen=True)
class Proof:
    """The evidence read for a claim: HEAD (None: unreadable), its ledger row, and what is missing."""
    head: str | None
    row: dict | None
    missing: tuple = ()

    @property
    def message(self) -> str:
        return _PREFIX + "; ".join(self.missing) + _SUFFIX if self.missing else ""


def claim(text) -> Claim | None:
    """The last line of `text` that states a status (SPEC §14.11), or None."""
    found = None
    for i, line in enumerate(str(text or "").splitlines()):
        m = _LINE.match(line)
        if m:
            found = (i, line.strip(), m.group(1).lower())
    if found is None:
        return None
    i, line, word = found
    return Claim(word, line, i)


def gated(m) -> bool:
    """Ledger-gated members: the Build division and feature agents."""
    return m is not None and (m.kind == "feat" or (m.kind == "div" and m.name == "build"))


def member_root(m, cwd) -> Path:
    """Where a member's claim is checked: its recorded worktree, else the cwd (realpath)."""
    return Path(os.path.realpath((m.worktree if m is not None else None) or cwd))


def _ledger_gaps(project, head, row, minimum, root) -> list:
    if head is None:
        return [f"LEDGER row (cannot read git HEAD of {root})"]
    if row is None:
        return [f"LEDGER row for HEAD {head[:12]} in ORCHE_HOME/ledger/{project}.tsv (verdict >= {minimum})"]
    if not ledger.satisfies(row.get("verdict", ""), minimum):
        return [f"LEDGER row for HEAD {head[:12]} has verdict {row.get('verdict')!r}; need >= {minimum}"]
    return []


def _status_md(m, root, transcript_path) -> list:
    rel = Path(".orche") / m.kind / m.name / "STATUS.md"
    path = root / rel
    if not path.is_file():
        return [f"{rel} (missing)"]
    started = transcript.first_timestamp(transcript_path) if transcript_path else None
    if started is not None and path.stat().st_mtime < started.timestamp():
        return [f"{rel} update in this session (last written before the session started)"]
    return []


def _stop_proof(c, m, cwd, transcript_path, deadline) -> Proof:
    if c is None or c.word not in DONE_WORDS or not gated(m):
        return Proof(None, None)
    root = member_root(m, cwd)

    def left():
        return min(2, max((deadline - time.monotonic()) if deadline is not None else 2, 0.2))
    head = shell.git_head(root, timeout=left())
    row = ledger.row_for_head(m.project, root, head, timeout=left()) if head else None
    missing = _ledger_gaps(m.project, head, row, _MINIMUM[c.word], root)
    if not missing and c.word == "release-ready" and row.get("verifier") == m.session:
        missing.append(f"independent verifier for HEAD {head[:12]} (LEDGER row verifier is "
                       f"{row.get('verifier')}; writer != judge)")
    return Proof(head, row, tuple(missing + _status_md(m, root, transcript_path)))


def _night(root, session) -> tuple:
    """(ok, message) of `<root>/.orche/night/<session>.predicate.sh`; missing or not executable -> ok."""
    path = Path(root) / ".orche" / "night" / f"{session}.predicate.sh"
    if not path.is_file() or not os.access(path, os.X_OK):
        return True, ""
    res = shell.run([str(path)], timeout=10)
    if res.ok:
        return True, ""
    return False, res.out.strip() or f"[orche] night predicate {path.name} not satisfied (exit {res.code})."


def may_stop(text, r, who, cwd, transcript_path=None, deadline=None, stop_hook_active=False) -> tuple:
    """(exit code, stderr message) for the Stop hook: 0 lets the session stop, 2 makes it continue.

    Under stop_hook_active nothing is enforced (no loop). Else a completion claim from a gated member
    (`who.member`, the identity) needs a ledger row for HEAD of its worktree (release-ready: >=
    unit-test-verified from a verifier other than the claimant) and STATUS.md written this session;
    then the session's night predicate, if any (R-NIGHT-4), must pass.
    """
    if stop_hook_active:
        return 0, ""
    p = _stop_proof(claim(text), who.member, cwd, transcript_path, deadline)
    if p.missing:
        return 2, p.message
    if not who.session:
        return 0, ""
    unit, proj = who.place.unit, who.place.project
    root = (unit.worktree if unit else None) or (units.project_root(r.reg, proj) if proj else None) or cwd
    ok, message = _night(root, who.session)
    return (0, "") if ok else (2, message)


def for_report(member, cwd, status) -> Proof:
    """`orche report`: HEAD of the member's worktree (else the cwd) and its ledger row; `done` from a
    gated member is missing a row >= type-check-only unless the ledger has one."""
    root = member_root(member, cwd)
    head = shell.git_head(root)
    row = ledger.row_for_head(member.project, root, head) if (member is not None and head) else None
    if status != "done" or not gated(member):
        return Proof(head, row)
    return Proof(head, row, tuple(_ledger_gaps(member.project, head, row, _MINIMUM["done"], root)))


def _commit_gap(worktree, head_before, head):
    if not head or head == head_before:
        return "no commit"
    if not head_before:
        return "history rewritten (HEAD before the run unknown)"
    res = shell.git(worktree, "merge-base", "--is-ancestor", head_before, head, timeout=30)
    return None if res.ok else f"history rewritten ({head_before[:7]} is not an ancestor of HEAD)"


def _worktrees(worktree) -> set:
    """The realpaths `git worktree list --porcelain` names in `worktree` (a head's `.wt-<topic>` nested in it)."""
    res = shell.git(worktree, "worktree", "list", "--porcelain", timeout=30)
    return {os.path.realpath(ln[len("worktree "):]) for ln in res.out.splitlines()
            if ln.startswith("worktree ")} if res.ok else set()


def _tree_gap(worktree, session):
    """Uncommitted work: a porcelain line other than Orche's own untracked files and an untracked worktree of
    the same repository nested in this one."""
    res = shell.git(worktree, "status", "--porcelain", "--untracked-files=all", timeout=30)
    if not res.ok:
        return "uncommitted changes"
    foreign = [ln for ln in res.out.splitlines()
               if ln.strip() and not (ln.startswith("??") and units.orche_owned(units.porcelain_path(ln), session))]
    if any(ln.startswith("??") for ln in foreign):
        nested = _worktrees(worktree)
        foreign = [ln for ln in foreign if not (ln.startswith("??") and os.path.realpath(
            Path(worktree) / units.porcelain_path(ln)) in nested)]
    return "uncommitted changes" if foreign else None


def _row_gap(word, head, row, session):
    if row is None:
        return f"no ledger row for {head[:7]}"
    if not ledger.satisfies(row.get("verdict", ""), _MINIMUM[word]):
        return f"ledger verdict {row.get('verdict')} for {head[:7]}"
    if word == "release-ready" and row.get("verifier") == session:
        return f"ledger verifier {row.get('verifier')} is the claimant for {head[:7]}"
    return None


def _queue_gaps(worktree, head, base_ref, tier, cfg):
    """K3: what the merge queue would refuse, checked before done: a head commit carrying [skip ci] on a change
    that touches code, then a deep change (review.deep) with no test in the branch (review.proves). None without
    a base."""
    if not base_ref or not head:
        return None
    from . import queue
    from .queue import facts, repo
    from .review import deep, proves
    if facts.skip_ci(worktree, base_ref, head, queue.DOCS_PATHS) == "code":
        return facts.SKIP_CI_CODE.format(h7=head[:7])
    changed = repo.changed(worktree, base_ref, head)
    why = deep(cfg, changed, tier) if cfg is not None else ""
    if why and not proves(changed):
        return f"{why}: no test in this branch exercises the fact it is safe because of: add one and a `SAFE:` line"
    return None


def after_run(member, word, worktree, head_before, head, base_ref=None, tier="standard", cfg=None) -> Proof:
    """The runner (R-DISPATCH-9): a done or release-ready claim from a gated target needs, in this
    order, a new commit, the pre-run HEAD as its ancestor, a clean tree (Orche's own untracked files
    aside), what the queue checks (K3, with `base_ref`, the branch's base: no [skip ci] head on a code change,
    and a test in the branch for a deep change of `tier` by `cfg`'s review.deep_lines) and the ledger row;
    a division member (Build, never a feature) whose HEAD is still the pre-run HEAD (a read, feasibility,
    install or coordination brief: R5) needs the clean tree only. `missing` holds the first gap only."""
    # Keyed by the target identity's project (Roster), not the brief's job.project: the row is the target's.
    row = ledger.row_for_head(member.project, worktree, head) if (member is not None and head) else None
    if word not in DONE_WORDS or not gated(member):
        return Proof(head, row)
    if member.kind == "div" and head and head == head_before:
        why = _tree_gap(worktree, member.session)
    else:
        why = (_commit_gap(worktree, head_before, head) or _tree_gap(worktree, member.session)
               or _queue_gaps(worktree, head, base_ref, tier, cfg) or _row_gap(word, head, row, member.session))
    return Proof(head, row, (why,) if why else ())
