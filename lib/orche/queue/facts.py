"""The A.7 facts block: six lines a reviewer and the integrator read about a queued head."""
import re

from .. import ledger, publish, units
from . import repo, store


LOCKFILES = re.compile(r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|"
                       r"Cargo\.lock|poetry\.lock|uv\.lock|Pipfile\.lock|Gemfile\.lock|composer\.lock|go\.sum|"
                       r"flake\.lock)$")


def moves_with(rel) -> bool:
    """K2: a test or a lockfile, which moves with the code it covers: in SCOPE by rule (review.TESTS)."""
    from ..review import TESTS
    return bool(TESTS.search(rel) or LOCKFILES.search(rel))


def scope_globs(scope_text) -> list:
    """The SCOPE field's path globs: its backticked items, else the tokens that look like paths."""
    text = str(scope_text or "")
    found = re.findall(r"`([^`]+)`", text)
    if not found:
        found = [t for t in re.split(r"[\s,]+", text) if "/" in t or "*" in t]
    return [g.strip() for g in found if g.strip()]


def is_docs(rel, docs_paths) -> bool:
    return any(units.scope_match(rel, g) for g in docs_paths)


SKIP_CI_CODE = ("head {h7} carries [skip ci] on a code change (STANDING 4 reads the head commit's message only): "
                "add a commit without it on top")


def skip_ci(where, base_ref, head, docs_paths) -> str:
    """STANDING 4's one rule (the facts, the queue's admission, the done gate, github.merge), read on the head
    commit's message only: GitHub skips a PR's CI on its head's message, and the squash merge's message is
    Orche's (github.merge), never the commits'. "" without [skip ci] there; else `docs` when the change
    base...head touches docs paths only (allowed) and `code` when it touches any other path (refused)."""
    if not repo.SKIP_CI.search(repo.message(where, head)):
        return ""
    return "code" if any(not is_docs(p, docs_paths) for p, _a, _d in repo.changed(where, base_ref, head)) else "docs"


def gather(where, *, project, pr, head, base, tier="standard", scope="", docs_paths=(), entry_id=None) -> dict:
    """Read the facts of `head` (PR `pr`) against `base` in the checkout `where`."""
    base_ref = publish.base_ref(where, base)
    base_sha = repo.git(where, "rev-parse", base_ref) or ""
    files = repo.changed(where, base_ref, head)
    paths_ = [f[0] for f in files]
    globs = scope_globs(scope)
    beyond = [p for p in paths_ if globs and not any(units.scope_match(p, g) for g in globs)]
    outside = [p for p in beyond if not moves_with(p)]
    overlap = []
    for other in store.read(project)["entries"]:
        if other.get("pr") == pr or other.get("id") == entry_id:
            continue
        theirs = {f[0] for f in repo.changed(where, base_ref, other["head"])}
        shared = sorted(theirs & set(paths_))
        if shared:
            overlap.append({"pr": other["pr"], "paths": shared})
    row = ledger.row_for_head(project, where, head)
    pre = ledger.review_for(project, pr, head, "pre")
    return {"pr": pr, "head": head, "base": base, "base_sha": base_sha, "tier": tier,
            "files": len(files), "added": sum(f[1] for f in files), "deleted": sum(f[2] for f in files),
            "scope_outside": outside, "scope_declared": bool(globs), "scope_moved": len(beyond) - len(outside),
            "skip_ci": [head[:7]] if skip_ci(where, base_ref, head, list(docs_paths)) == "code" else [],
            "overlap": overlap, "ledger": row, "pre_review": pre}


def lines(f) -> list:
    """The six lines (A.7)."""
    out = [f"pr #{f['pr']} · head {f['head'][:7]} · base {f['base']} @ {f['base_sha'][:7] or '?'} · "
           f"tier {f['tier']} · files {f['files']} (+{f['added']} −{f['deleted']})"]
    if not f["scope_declared"]:
        out.append("scope: none declared")
    else:
        moved = f.get("scope_moved") or 0
        out.append(f"scope: outside {', '.join(f['scope_outside'][:5])}" if f["scope_outside"]
                   else f"scope: ok (+{moved} tests/locks)" if moved else "scope: ok")
    sk = f["skip_ci"]
    out.append("skip-ci: none" if not sk else f"skip-ci: head {sk[0]} on a code change")
    ov = f["overlap"]
    out.append("overlap: none" if not ov else "overlap: " + " · ".join(
        f"PR #{o['pr']} ({', '.join(o['paths'][:3])})" for o in ov))
    row = f["ledger"]
    out.append(f"ledger: {row['verdict']} by {row['evidence']}" if row else "ledger: none")
    pre = f["pre_review"]
    out.append(f"pre-review: {pre['verdict'].upper()} round {pre['round']} by {pre['model']} ({pre['evidence']})"
               if pre else "pre-review: none")
    return out
