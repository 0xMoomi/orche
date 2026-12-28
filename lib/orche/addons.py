"""Add-ons (SPEC §13.1): optional Python packages that live outside the repository, in
ORCHE_HOME/addons/<name>/. The only module that knows how they load.

An add-on is a package directory (`__init__.py`, submodules allowed) whose name matches NAME_RE; the
folder's presence is the switch. Its `__init__.py` may define any of these module-level hooks:

    VERSION = "x.y.z"                          `orche addons`, doctor
    commands(subparsers)                       argparse subcommands, as a built-in cmd_*.register does
    brief_text(project, to) -> str             text every brief carries after the STANDING text
    main_text(project) -> str                  text Main's session start carries
    doctor_rows(reg, cfg) -> [(level, name, detail)]   doctor rows, as the built-in ones
    tick(reg, cfg) -> None                     periodic work, run by a detached `orche addons tick`

Fail-open: a package that cannot be imported, or a hook that raises, is logged (logs/hooks.log) and
skipped; the other add-ons still run and core behavior never changes. `ORCHE_ADDONS=0` hides every
add-on (the test suite sets it). An add-on keeps its own state in state_dir(<name>) and files a report to
a project's Main with note().
"""
import importlib.util
import os
import re
import sys
from pathlib import Path

from . import log, paths, util

NAME_RE = re.compile(r"[a-z][a-z0-9_]*")
HOOKS = ("commands", "brief_text", "main_text", "doctor_rows", "tick")
BRIEF_CAP = 1500   # characters of one add-on's text in a brief
MAIN_CAP = 1200    # characters of one add-on's text at Main's session start
PREFIX = "orche_addon_"
_failed = {}       # __init__.py path -> its import error: a broken add-on is logged once per process


def root() -> Path:
    return paths.orche_home() / "addons"


def names() -> list:
    """Sorted names of the folders under root() that hold `__init__.py` and match NAME_RE; [] under
    ORCHE_ADDONS=0."""
    if os.environ.get("ORCHE_ADDONS") == "0":
        return []
    try:
        return sorted(d.name for d in root().iterdir()
                      if NAME_RE.fullmatch(d.name) and (d / "__init__.py").is_file())
    except OSError:
        return []


def _forget(module) -> None:
    for key in [k for k in sys.modules if k == module or k.startswith(module + ".")]:
        del sys.modules[key]


def _log(name, msg) -> None:
    log.log("hooks", f"addons: {name}: {msg}")


def load(name):
    """The add-on package `name` imported as `orche_addon_<name>` (cached in sys.modules), or None when it
    cannot be imported (the error logged once)."""
    if not NAME_RE.fullmatch(str(name)):
        return None
    folder = root() / name
    init = str(folder / "__init__.py")
    module = PREFIX + name
    found = sys.modules.get(module)
    if found is not None and getattr(found, "__file__", None) == init:
        return found
    if init in _failed:
        return None
    _forget(module)   # one imported from another ORCHE_HOME
    try:
        spec = importlib.util.spec_from_file_location(module, init, submodule_search_locations=[str(folder)])
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module] = mod
        spec.loader.exec_module(mod)
        return mod
    except (Exception, SystemExit) as exc:  # noqa: BLE001 - fail-open: a broken add-on is skipped
        _forget(module)
        _failed[init] = f"{type(exc).__name__}: {exc}"
        _log(name, f"import failed: {_failed[init]}")
        return None


def _hooked(hook):
    """(name, function) of each add-on that loads and defines `hook`."""
    for name in names():
        fn = getattr(load(name), hook, None)
        if callable(fn):
            yield name, fn


def _results(hook, *args):
    """(name, result) of each add-on's `hook(*args)` that returned; one that raised is logged and skipped."""
    for name, fn in _hooked(hook):
        try:
            result = fn(*args)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - fail-open
            _log(name, f"{hook} failed: {type(exc).__name__}: {exc}")
            continue
        yield name, result


def _texts(hook, *args):
    """(name, text) of each add-on whose `hook` returned non-empty text."""
    for name, text in _results(hook, *args):
        if text is None:
            continue
        if not isinstance(text, str):
            _log(name, f"{hook} returned {type(text).__name__}, not text")
            continue
        if text.strip():
            yield name, text.strip("\n").rstrip()


def _capped(name, text, cap) -> str:
    """`text` within `cap` characters, cut at a line end (a single longer line: at `cap`), then one line
    saying so."""
    if len(text) <= cap:
        return text
    end = text[:cap + 1].rfind("\n")
    kept = text[:end] if end > 0 else text[:cap]
    return f"{kept.rstrip()}\n[orche] add-on {name}: cut at {cap} characters"


def commands(subparsers, check=None) -> None:
    """Each add-on's commands(subparsers). One that raises, takes a registered command's name or fails
    `check(subparsers)` (bin/orche.py's global-flag check) is logged and none of its commands stay."""
    for name, fn in _hooked("commands"):
        before, helps = dict(subparsers.choices), list(subparsers._choices_actions)
        try:
            fn(subparsers)
            taken = [k for k, parser in before.items() if subparsers.choices.get(k) is not parser]
            if taken:
                raise ValueError(f"redefines {', '.join(taken)}")
            if check is not None:
                check(subparsers)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - fail-open: the CLI starts without them
            subparsers.choices.clear()
            subparsers.choices.update(before)
            subparsers._choices_actions[:] = helps
            _log(name, f"commands skipped: {type(exc).__name__}: {exc}")


def brief_text(project, to) -> str:
    """The add-ons' text for a brief to session `to`: per add-on a `## Add-on: <name>` heading and its
    text (at most BRIEF_CAP characters); "" when none has any."""
    return "\n\n".join(f"## Add-on: {name}\n{_capped(name, text, BRIEF_CAP)}"
                       for name, text in _texts("brief_text", project, to))


def main_sections(project) -> list:
    """[("Add-on: <name>", text)] for Main's session start, each text at most MAIN_CAP characters."""
    return [(f"Add-on: {name}", _capped(name, text, MAIN_CAP)) for name, text in _texts("main_text", project)]


def _version(mod):
    version = getattr(mod, "VERSION", None)
    return version if isinstance(version, str) else None


def versions() -> dict:
    """{name: VERSION or None} of every add-on that loads."""
    return {name: _version(mod) for name in names() for mod in [load(name)] if mod is not None}


def has(hook) -> bool:
    """Some add-on that loads defines `hook`."""
    return any(True for _ in _hooked(hook))


def doctor_rows(reg, cfg) -> list:
    """Per add-on folder: OK `addon <name>` (version and path) then the add-on's own rows; WARN when it
    does not import or its doctor_rows raises or returns a malformed row."""
    rows = []
    for name in names():
        where = paths.tilde(root() / name)
        mod = load(name)
        if mod is None:
            rows.append(("WARN", f"addon {name}", f"{where} failed to import (see logs/hooks.log)"))
            continue
        rows.append(("OK", f"addon {name}", f"{_version(mod) or 'no version'} at {where}"))
        fn = getattr(mod, "doctor_rows", None)
        if not callable(fn):
            continue
        try:
            rows += [(str(level), str(check), str(detail)) for level, check, detail in fn(reg, cfg)]
        except (Exception, SystemExit) as exc:  # noqa: BLE001 - fail-open
            _log(name, f"doctor_rows failed: {type(exc).__name__}: {exc}")
            rows.append(("WARN", f"addon {name}", f"doctor_rows failed: {type(exc).__name__}"))
    return rows


def tick(reg, cfg) -> None:
    """Every add-on's tick(reg, cfg), each fail-open (`orche addons tick` only, never the heartbeat)."""
    for _ in _results("tick", reg, cfg):
        pass


def state_dir(name) -> Path:
    """ORCHE_HOME/addons-state/<name>/, created: where add-on `name` keeps its state."""
    if not NAME_RE.fullmatch(str(name)):
        raise ValueError(f"bad add-on name {name!r}")
    path = paths.orche_home() / "addons-state" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def note(project, source, summary, body=None, urgent=False, tell=False, quiet=False):
    """One `info` report from add-on `source` into `project`'s Main inbox, as the janitor asks the owner:
    `body`, when given, is written under state_dir(source)/notes/ and passed as report_path. `tell`: it is news for
    the owner, so Main sees `body` in full and has to tell it (inbox.TELL_LINE). `quiet`: it wakes nobody and comes
    with Main's next prompt. Returns the pointer's file, which is gone from there once Main read it; None, and
    nothing filed, when the project has no Main or is paused."""
    from . import inbox, registry, roster
    from .flow import guard
    folder = state_dir(source) / "notes"   # a bad `source` raises before anything is filed
    main = roster.Roster(registry.load()).main(project)
    if main is None or guard.paused(project):
        return None
    report = ""
    if body is not None:
        stem = f"{util.now_iso().replace(':', '-')}-{util.slugify(project)}"
        end = "/REPLY.md" if tell else ".md"       # REPLY.md stands in the inbox block itself (inbox.BODY_FILES)
        path, n = folder / f"{stem}{end}", 1
        while path.exists():
            n += 1
            path = folder / f"{stem}-{n}{end}"
        util.atomic_write(path, body if body.endswith("\n") else body + "\n")
        report = str(path)
    sender = f"addon-{source}"
    return inbox.post(inbox.make(sender, sender, main.session, "info", brief_rev=0, urgent=urgent or quiet,
                                 summary=summary, report_path=report, tell=tell or None,
                                 quiet=f"addon-{source}" if quiet else None))
