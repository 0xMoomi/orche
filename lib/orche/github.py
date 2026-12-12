"""Every GitHub step Orche takes: `gh` run in a checkout (gh finds the repository
from it) and the remote git steps of a PR (push its branch, fetch its head). One runner on shell.run, one
timeout (TIMEOUT; NET_S for a fetch; the caller's for a push: publish.push_timeout, a repository's pre-push
hook may run its whole verification) and one error, GhError. Tests put a fake `gh` on PATH and use a bare repository as origin
(tests/support.fake_gh).

  pr_for_branch(where, branch)   the open PRs whose head is `branch` (publish, orche queue add)
  view(where, pr)                one PR (the queue, the head review)
  create / ready                 open a ready PR (publish)
  merge(where, pr, head)         GitHub's squash merge pinned to the tested head, with Orche's message (the integrator)
  push(where, branch, timeout=)  the unit's branch, never forced (publish)
  fetch_pr_head(where, pr, head) the PR's head commit into a clone (orche queue add --pr, the head review)
  unattributed(text)             text without its AI attribution lines (a PR body, a merge message)
"""
import json
import os
import re
import tempfile

from . import mask, shell

TIMEOUT = 60
NET_S = 120
PR_FIELDS = "number,url,state,baseRefName,headRefName,headRefOid,isDraft,title,body,reviewDecision"
AUTH = re.compile(r"gh auth login|not logged in|authentication|auth token|HTTP 401", re.IGNORECASE)
PERMISSION = re.compile(r"permission|denied|HTTP 403|protected branch|GH006", re.IGNORECASE)
_AI = r"\b(?:claude|codex|copilot|cursor|gemini|chatgpt|devin|aider|windsurf)\b"
ATTRIBUTION = re.compile(r"^\s*(?:co-authored-by:.*" + _AI + r"|\W*generated with\b.*" + _AI
                         + r"|\U0001F916|claude-session:)", re.IGNORECASE)


class GhError(RuntimeError):
    """A GitHub step that failed; `result` is its shell.Result (None when there is none)."""

    def __init__(self, text, result=None):
        super().__init__(text)
        self.result = result


def unattributed(text) -> str:
    """`text` without an AI attribution line, whole lines dropped (a PR body, the squash merge's body): a
    `Co-Authored-By:` or `Generated with` line naming an AI tool, a line starting with the robot emoji, a
    `Claude-Session:` line. A squash merge copies what is left onto the base branch."""
    return "\n".join(ln for ln in str(text or "").splitlines() if not ATTRIBUTION.match(ln))


def first_line(res) -> str:
    """The first non-blank line a failed command printed (stderr, else stdout), else `exit N`."""
    return next((ln.strip() for ln in (res.err or res.out or "").splitlines() if ln.strip()), f"exit {res.code}")[:160]


def _gh(where, argv, timeout):
    """`gh …` in the checkout `where` (stdin closed: gh never waits on a prompt); its Result. Raises GhError."""
    res = shell.run(["gh", *argv], timeout=timeout, cwd=where, input="")
    if not res.ok:
        raise GhError(f"gh: {first_line(res)}", res)
    return res


def run(where, *argv, timeout=TIMEOUT) -> str:
    """`gh …` in `where`; its stdout. Raises GhError."""
    return _gh(where, argv, timeout).out


def data(where, *argv, timeout=TIMEOUT):
    """`gh … --json …`, parsed. Raises GhError."""
    res = _gh(where, argv, timeout)
    try:
        return json.loads(res.out or "null")
    except ValueError:
        raise GhError("gh: unreadable JSON", res) from None


def pr_for_branch(where, branch) -> list:
    """The open PRs whose head is `branch` (two at most: a second one is the caller's refusal)."""
    return data(where, "pr", "list", "--head", branch, "--state", "open", "--json",
                "number,url,baseRefName,headRefOid,isDraft", "--limit", "2") or []


def view(where, pr) -> dict:
    """PR `pr` (PR_FIELDS). Raises GhError, also when gh answers no PR object."""
    out = data(where, "pr", "view", str(pr), "--json", PR_FIELDS)
    if not isinstance(out, dict):
        raise GhError("gh: no PR object")
    return out


def create(where, *, base, head, title, body) -> str:
    """`gh pr create` (ready, never a draft; the body through a file): its stdout, the PR's URL. Raises GhError."""
    fd, tmp = tempfile.mkstemp(prefix="orche-pr-", suffix=".md")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(body)
        return run(where, "pr", "create", "--base", base, "--head", head, "--title", title, "--body-file", tmp)
    finally:
        os.unlink(tmp)


def ready(where, pr) -> None:
    """A draft PR made ready. Raises GhError."""
    run(where, "pr", "ready", str(pr))


def merge(where, pr, head) -> tuple:
    """`gh pr merge N --squash --match-head-commit <head> --subject S --body B`: (True, "") or (False, the first
    line GitHub answered). Always a squash, always with Orche's message (merge_message): GitHub's default would
    copy the commits' messages and trailers onto the base."""
    try:
        subject, body = merge_message(where, pr, head)
        run(where, "pr", "merge", str(pr), "--squash", "--match-head-commit", str(head), "--subject", subject,
            "--body", body)
    except GhError as exc:
        return False, str(exc).removeprefix("gh: ")
    return True, ""


def merge_message(where, pr, head) -> tuple:
    """(subject, body) of PR `pr`'s squash merge, from its title and body (view): `<title> (#N)`, with
    ` [skip ci]` when the head's own [skip ci] rides a docs-only change (queue.facts.skip_ci: a docs merge still
    skips CI), and the body without its attribution lines (unattributed), both masked; an empty body is "" and
    still passed, so GitHub's default never returns. Raises GhError."""
    from . import publish
    from .queue import DOCS_PATHS, facts
    v = view(where, pr)
    subject = mask.redact(f"{v.get('title') or ''} (#{int(pr)})".lstrip())[0]
    if facts.skip_ci(where, publish.base_ref(where, v.get("baseRefName") or ""), str(head), DOCS_PATHS) == "docs":
        subject += " [skip ci]"
    return subject, mask.redact(unattributed(v.get("body")).strip())[0]


def push(where, branch, *, timeout):
    """`git push -u origin HEAD:refs/heads/<branch>` within `timeout` seconds (publish.push_timeout), never
    forced: its shell.Result (publish reads the refusal)."""
    return shell.git(where, "push", "-u", "origin", f"HEAD:refs/heads/{branch}", timeout=timeout)


def fetch_pr_head(where, pr, head, base="") -> None:
    """PR `pr`'s head commit into the clone `where`: fetched by its id (with origin/<base> when named), else
    GitHub's pull/<pr>/head; never FETCH_HEAD (an integrator may be reading its own fetch in the queue's
    clone). Raises GhError when the commit is still missing."""
    def have():
        return shell.git(where, "cat-file", "-e", f"{head}^{{commit}}").ok

    if have():
        return
    why = ""
    for argv in ([head, *([f"+refs/heads/{base}:refs/remotes/origin/{base}"] if base else [])], [f"pull/{pr}/head"]):
        res = shell.git(where, "fetch", "--no-tags", "--no-write-fetch-head", "origin", *argv, timeout=NET_S)
        if have():
            return
        why = why or first_line(res)
    raise GhError(f"cannot fetch PR #{pr}'s head {head[:7]} from origin: {why}")
