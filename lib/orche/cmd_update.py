"""`orche update` — bring this Orche checkout to the newest `main`, reinstall, refresh every project.

The checkout is the clone `orche install` recorded (install-state.json `clone`; install.sh runs the
install from its clone), else the repository holding this package (`paths.PLUGIN_ROOT`): in plugin mode
the `orche` on PATH is the plugin cache copy, which has no `.git`. install.sh clones `--ref main`, so the
update follows `origin/main`. Steps, each one a progress line on stderr:

1. refuse (exit 2, nothing changed) only a checkout without `.git` (`not a git checkout: <path>; reinstall
   with the README prompt`). A development checkout — uncommitted changes, another branch than `main`, or
   commits not on `origin/main` — pulls nothing (`development checkout (<why>): nothing pulled`; the first
   two are known before the fetch, so no fetch runs) and, when the install state records another version
   than the checkout's, runs steps 4-5 with the checkout's code; a current one is `already up to date
   (<v>; development checkout, nothing pulled)`;
2. `git fetch --quiet origin main` (never a terminal prompt, at most 120 s) and read the new version
   from `origin/main:lib/orche/__init__.py`; the same version is `already up to date (<v>)`, exit 0 —
   unless the install state records another version than the checkout's (an earlier update stopped
   after the merge): then steps 4-5 run again, so a re-run resumes;
3. `git merge --ff-only origin/main` (never a reset, never a merge commit);
4. in plugin mode (the last install's, as doctor reads it) `claude plugin marketplace update orche`,
   `claude plugin update orche@orche` and `claude plugin enable orche@orche --scope user` for every session
   folder (install/settings.session_dirs), as install.sh does on a re-run (a failure is a progress line);
   then the NEW code reinstalls: `<this python> <clone>/bin/orche.py install --mode <mode> --no-jev`, which
   keeps plugin mode only while the plugin is on and ends with the hooks check: its `hooks:` lines close
   the update, and a failed check fails the update (new sessions would run without Orche);
5. the owner's language is cached for the status line (statusline.learn_language), then the NEW code
   refreshes every registered project: `<clone>/bin/orche.py init <key> --refresh` (Orche's
   own files: card link, personas, worktree settings, hooks wiring; no intake, no Orca, never the
   user's files), without ORCHE_SESSION, so a team repository's gate PR is never opened by an update.

6. after Orche itself (also when it was already up to date), every add-on folder that is its own git work tree
   with an upstream (lib/orche/addons.py) runs `git pull --ff-only --quiet` (shell.py, never a prompt): one line
   `add-on <name>: updated to <short sha>` or `add-on <name>: up to date`; a failed pull is one warning line on
   stderr and never fails the update.

The closing block: `Orche <old> → <new>`, one line per project, the install's `reconcile job` line (and its
`janitor: remove` line when it removed the janitor's old 04:00 LaunchAgent), and
the install's Staff lines when it opened a project's CEO Staff (`staff.auto_open_all`: each project whose
Main pane is open; an up-to-date or dry-run update opens or prints them itself), and a restart line when a
card, skill, template or agent file changed. `--dry-run` fetches without moving any ref (FETCH_HEAD only)
and prints the plan. Exit 0 ok, 1 a step failed (named; the checkout keeps whatever the finished steps did,
a re-run resumes), 2 refused. With `--json` every outcome is one JSON
object on stdout, carrying `development` (the reason, or null) unless refused.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

from . import addons, cli, mask, paths, registry, shell, staff, statusline
from .cli import EXIT_OK, EXIT_USER, out

EXIT_REFUSED = 2
REF = "main"   # install.sh's default --ref; a checkout on any other ref is a development checkout
ROOT = paths.PLUGIN_ROOT   # the fallback when the install recorded no clone (a seam for tests)
FETCH_TIMEOUT_S = 120
RESTART = "open panes keep running; they read the new cards and skills at their next start"
SESSION_FILES = ("skills", "templates", "agents", ".claude-plugin")
VERSION_RE = re.compile(r'^__version__\s*=\s*"([^"]+)"', re.M)


def register(subparsers):
    p = subparsers.add_parser("update", help="pull the newest Orche, reinstall it and refresh every project")
    p.set_defaults(func=cmd_update)


class StepFailed(Exception):
    def __init__(self, step, detail, text=""):
        super().__init__(f"step {step} failed: {detail}")
        self.step = step
        self.text = text


def progress(line) -> None:
    print(f"update: {line}", file=sys.stderr, flush=True)


def git(root, *argv, check=True, timeout=None) -> str:
    """git in `root`; never a terminal prompt; a failure's text is masked."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(["git", "-C", str(root), *argv], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL, env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise StepFailed(f"git {argv[0]}", f"timed out after {timeout} s") from None
    except OSError as exc:
        raise StepFailed(f"git {argv[0]}", mask.redact(str(exc))[0]) from None
    if check and res.returncode:
        detail = (res.stderr or res.stdout).strip() or f"exit {res.returncode}"
        raise StepFailed(f"git {argv[0]}", mask.redact(detail)[0])
    return res.stdout


def run_step(step, argv, env=None) -> str:
    """Run one install/refresh step; its output is echoed (stderr) and returned. Raises StepFailed."""
    try:
        res = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)
    except OSError as exc:
        raise StepFailed(step, str(exc)) from None
    text = (res.stdout or "") + (res.stderr or "")
    for line in text.splitlines():
        print(f"  {line}", file=sys.stderr)
    if res.returncode:
        raise StepFailed(step, f"exit {res.returncode}", text)
    return text


def hooks_lines(text) -> list:
    """The install's hooks check lines (`hooks: ok ...` or `hooks: error ...`)."""
    return [ln for ln in (text or "").splitlines() if ln.startswith("hooks: ok") or ln.startswith("hooks: error")]


def plugin_steps() -> list:
    """Plugin mode's steps before the reinstall: (label, config folder, argv) for the marketplace and plugin
    update, then the enable for every session folder (an update keeps a disabled plugin disabled)."""
    from .install import Ctx, plugin, settings
    dirs = settings.session_dirs(Ctx(Path.home()))
    steps = [("claude plugin marketplace update orche", dirs[0], ("plugin", "marketplace", "update", "orche")),
             (f"claude plugin update {plugin.PLUGIN_ID}", dirs[0], ("plugin", "update", plugin.PLUGIN_ID))]
    return steps + [(f"claude plugin enable {plugin.PLUGIN_ID} --scope user ({d})", d,
                     ("plugin", "enable", plugin.PLUGIN_ID, "--scope", "user")) for d in dirs]


def version_of(text) -> str:
    match = VERSION_RE.search(text or "")
    return match.group(1) if match else "unknown"


def addon_pulls(dry_run=False) -> list:
    """Step 6: `git pull --ff-only --quiet` in every add-on folder that is the top of its own git work tree (never
    a folder inside a repository that holds ORCHE_HOME) with an upstream. One line each; a failure is a warning."""
    lines, quiet = [], {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    for name in addons.names():
        folder = addons.root() / name
        top = shell.git(folder, "rev-parse", "--show-toplevel")
        if not top.ok or os.path.realpath(top.out.strip()) != os.path.realpath(folder):
            continue
        if not shell.git(folder, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}").ok:
            continue
        if dry_run:
            lines.append(f"would run: git pull --ff-only in add-on {name}")
            continue
        before = shell.git_head(folder)
        res = shell.run(["git", "-C", str(folder), "pull", "--ff-only", "--quiet"], timeout=FETCH_TIMEOUT_S,
                        input="", env=quiet)
        if not res.ok:
            said = [ln.strip() for ln in (res.err or res.out).splitlines() if ln.strip()] or [f"exit {res.code}"]
            why = next((ln for ln in said if ln.startswith(("fatal:", "error:"))), said[0])   # not a `hint:` line
            cli.warn(f"add-on {name}: git pull --ff-only failed: {mask.redact(why)[0]}")
            continue
        after = shell.git_head(folder) or ""
        lines.append(f"add-on {name}: up to date" if after == before else f"add-on {name}: updated to {after[:7]}")
    return lines


def _state() -> dict:
    from . import install
    try:
        return install.load_state()
    except install.StateUnreadable:
        return {}


def _root(state) -> Path:
    """The clone the install recorded, else this package's own repository."""
    clone = state.get("clone")
    return Path(clone) if isinstance(clone, str) and clone else ROOT


def _development(root):
    """Why the checkout is a development one (known before any fetch), else None."""
    if git(root, "status", "--porcelain", "--untracked-files=no").strip():
        return "uncommitted changes"
    branch = git(root, "symbolic-ref", "-q", "--short", "HEAD", check=False).strip()
    if branch != REF:
        return f"on {branch or 'a detached HEAD'}, not {REF}"
    return None


def _mode() -> str:
    from . import install
    return install.installed_mode(Path.home())


def cmd_update(args):
    from .install import JANITOR_STEP, RECONCILE_STEP
    dry_run = args.dry_run
    state = _state()
    root = _root(state)
    if not (root / ".git").exists():
        return _refuse(args, f"not a git checkout: {root}; reinstall with the README prompt")
    try:
        old = version_of((root / "lib" / "orche" / "__init__.py").read_text())
        why, new, target, changed = _development(root), old, None, []
        if not why:
            progress(f"fetching {REF} from origin" + (" (dry run: no ref moves)" if dry_run else ""))
            if dry_run:   # FETCH_HEAD only: --refmap= keeps origin/main where it is
                git(root, "fetch", "--quiet", "--refmap=", "origin", REF, timeout=FETCH_TIMEOUT_S)
                target = "FETCH_HEAD"
            else:
                git(root, "fetch", "--quiet", "origin", REF, timeout=FETCH_TIMEOUT_S)
                target = f"origin/{REF}"
            ahead = int(git(root, "rev-list", "--count", f"{target}..HEAD").strip() or 0)
            why = f"{ahead} commit(s) not on origin/{REF}" if ahead else None
        if why:
            progress(f"development checkout ({why}): nothing pulled")
        else:
            new = version_of(git(root, "show", f"{target}:lib/orche/__init__.py"))
            changed = [p for p in git(root, "diff", "--name-only", "HEAD", target).splitlines()
                       if p.split("/", 1)[0] in SESSION_FILES]
        # resume: an earlier update stopped after the merge, or the development checkout runs another version
        resume = new == old and state.get("version") != old
        if new == old and not resume:
            note = "; development checkout, nothing pulled" if why else ""
            opened = staff.auto_open_all(dry_run=dry_run)
            pulls = addon_pulls(dry_run)
            out(args, {"status": "current", "version": old, "development": why,
                       **({"staff": opened} if opened else {}), **({"addons": pulls} if pulls else {})},
                [f"already up to date ({old}{note})"] + opened + pulls)
            return EXIT_OK
    except StepFailed as exc:
        return _failed(args, exc, [])
    if resume:
        old = state.get("version") or "unknown"
    mode, keys = _mode(), sorted(registry.load()["projects"])
    py, orche_py = sys.executable, str(root / "bin" / "orche.py")
    install = [py, orche_py, "install", "--mode", mode, "--no-jev"] + (["--no-plugin-hint"] if mode == "plugin" else [])
    plugin = plugin_steps() if mode == "plugin" else []
    if dry_run:
        lines = [f"Orche {old} → {new} (dry run: nothing changed)"]
        lines += [] if resume else [f"would run: git merge --ff-only origin/{REF}"]
        lines += [f"would run: {label}" for label, _, _ in plugin]
        lines += [f"would run: orche install --mode {mode} --no-jev"]
        lines += [f"would refresh {k}: orche init {k} --refresh" for k in keys]
        if changed:
            lines.append(f"then: {RESTART}")
        lines += staff.auto_open_all(dry_run=True) + addon_pulls(dry_run=True)
        out(args, {"status": "dry-run", "old": old, "new": new, "mode": mode, "projects": keys,
                   "session_files": changed, "resume": resume, "development": why}, lines)
        return EXIT_OK
    done = [f"Orche {old} → {new}"]
    try:
        if resume:
            progress(f"resuming: the install records {old}, the checkout is {new}")
        else:
            progress(f"fast-forwarding to origin/{REF} ({new})")
            git(root, "merge", "--ff-only", "--quiet", target)
        from .install import plugin as plugin_cli
        for label, folder, argv in plugin:
            progress(label)
            res = plugin_cli.claude(folder, *argv, timeout=FETCH_TIMEOUT_S)
            if not res.ok:   # the install below keeps plugin mode only while the plugin is on
                progress(f"{label} failed: {mask.redact((res.err or res.out).strip()[:160])[0] or res.code}")
        progress(f"reinstalling ({mode} mode) with the new code")
        text = run_step("install", install)
        checked = hooks_lines(text)
        text = text.splitlines()
        heartbeat = [ln for ln in text if ln.startswith(RECONCILE_STEP)]
        opened = [ln for ln in text if ln.startswith(staff.PREFIX)]   # the Staff panes the install opened
        old_janitor = [ln for ln in text if ln.startswith(f"{JANITOR_STEP}: remove")]
        line_notes = [ln for ln in text if ln.startswith("statusline: note")]   # a status line re-wrapped
    except StepFailed as exc:
        return _failed(args, exc, done)
    failed = []
    statusline.learn_language(registry.load())   # the owner's language, before the projects refresh
    as_nobody = {k: v for k, v in os.environ.items() if k != "ORCHE_SESSION"}   # never Main: R-TEAM-5
    for key in keys:
        progress(f"refreshing {key}")
        try:
            text = run_step(f"refresh {key}", [py, orche_py, "init", key, "--refresh"], env=as_nobody)
            done.append(next((ln for ln in text.splitlines() if ln.startswith("refreshed ")), f"refreshed {key}"))
        except StepFailed as exc:
            failed.append(exc)
            done.append(f"{key}: {exc}")
    done += heartbeat[-1:] + old_janitor + line_notes + checked + opened + addon_pulls()
    if changed or plugin or resume:
        done.append(RESTART)
    data = {"status": "failed" if failed else "updated", "old": old, "new": new, "mode": mode, "projects": keys,
            "session_files": changed, "resume": resume, "development": why, "lines": done}
    if failed:
        done.append(f"orche update: {len(failed)} project refresh(es) failed (above); re-run: orche init <project> --refresh")
    out(args, data, done)
    return EXIT_USER if failed else EXIT_OK


def _refuse(args, why) -> int:
    """Exit 2, nothing changed."""
    if args.json:
        out(args, {"status": "refused", "reason": why}, [])
    else:
        print(why)
    return EXIT_REFUSED


def _failed(args, exc, done) -> int:
    lines = done + hooks_lines(getattr(exc, "text", "")) + [f"orche update: {exc}"]
    if exc.step == "install":
        lines.append("the checkout is updated; run orche update again to finish the install and the refresh")
    out(args, {"status": "failed", "step": exc.step, "error": str(exc), "lines": lines}, lines)
    return EXIT_USER
