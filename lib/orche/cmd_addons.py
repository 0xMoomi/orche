"""`orche addons [list]` and `orche addons tick` (SPEC §13.1); lib/orche/addons.py loads the add-ons.

`list`, the default: one tab-separated line per add-on folder, its name, version, path and the hooks it
defines, or its name, `failed to import (see logs/hooks.log)` and its path; `no add-ons` when there is
none. `tick`: the
heartbeat starts it detached on every full pass while an add-on defines `tick` (reconcile.py). It takes
ORCHE_HOME/addons-state/.tick.lock non-blocking (held: exit 0 at once, silently), then calls every add-on's
tick(reg, cfg), each fail-open; `--dry-run` names them and calls none. Exit 0.
"""
import fcntl

from . import addons, cli, config, paths, registry
from .cli import EXIT_OK, out


def register(subparsers):
    p = subparsers.add_parser("addons", help="list the add-ons in ORCHE_HOME/addons (tick: run their periodic work)")
    sub = p.add_subparsers(dest="addons_cmd", metavar="<action>")
    p.set_defaults(func=cmd_list)
    sub.add_parser("list", help="one line per add-on: version, path, hooks").set_defaults(func=cmd_list)
    sub.add_parser("tick", help="run every add-on's tick once (the heartbeat starts it)").set_defaults(func=cmd_tick)


def lock_path():
    return paths.orche_home() / "addons-state" / ".tick.lock"


def cmd_list(args):
    found = addons.versions()
    rows, lines = [], []
    for name in addons.names():
        path = addons.root() / name
        if name not in found:
            rows.append({"name": name, "path": str(path), "loaded": False, "version": None, "hooks": []})
            lines.append(f"{name}\tfailed to import (see logs/hooks.log)\t{paths.tilde(path)}")
            continue
        mod = addons.load(name)
        hooks = [h for h in addons.HOOKS if callable(getattr(mod, h, None))]
        rows.append({"name": name, "path": str(path), "loaded": True, "version": found[name], "hooks": hooks})
        lines.append(f"{name}\t{found[name] or '-'}\t{paths.tilde(path)}\t{','.join(hooks) or '-'}")
    out(args, rows, lines or ["no add-ons"])
    return EXIT_OK


def cmd_tick(args):
    if args.dry_run:
        ticking = [name for name in addons.names() if callable(getattr(addons.load(name), "tick", None))]
        cli.dry(f"tick of {', '.join(ticking)}" if ticking else "no add-on defines tick")
        return EXIT_OK
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return EXIT_OK      # a tick is running: this one has nothing to add
        addons.tick(registry.load(), config.load())
    return EXIT_OK
