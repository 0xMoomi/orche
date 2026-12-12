"""Add-ons (SPEC §13.1, lib/orche/addons.py): packages written into a temp ORCHE_HOME/addons/<name>/ with
ORCHE_ADDONS=1. The CLI and the SessionStart hook run as subprocesses (tests/test_hooks.py's temp project and
fake Orca), the rest in process; `orche update` pulls an add-on cloned from a local bare repository."""
import argparse
import contextlib
import fcntl
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import support
import test_update
from orche import addons, brief, cmd_addons, cmd_update, dispatch, inbox, paths, procs, reconcile, registry, roster
from test_hooks import DISPATCH_OK, STANDING, HookCase

ORCHE = [sys.executable, str(support.ROOT / "bin" / "orche.py")]
FIELDS = {"TO": "build", "GOAL": "g", "SCOPE": "s", "CONTEXT": "c", "ACCEPT": "a", "VERIFY": "run:\nnpm test",
          "TIMEBOX": "1h", "FORBID": "f", "REPORT": "r", "TIER": "standard"}

DEMO = '''"""The demo add-on: every hook, a submodule imported relatively."""
from pathlib import Path

from . import helper

VERSION = "1.2.3"
(Path(__file__).parent / "imported").touch()   # the tests read whether a process imported it


def commands(subparsers):
    p = subparsers.add_parser("demo-hello", help="say hello from the demo add-on")
    p.set_defaults(func=lambda args: print("hello from demo", args.json) or 0)


def brief_text(project, to):
    return helper.line(project, to)


def main_text(project):
    return f"demo main text for {project}"


def doctor_rows(reg, cfg):
    return [("OK", "demo check", f"{len(reg['projects'])} project(s)")]


def tick(reg, cfg):
    from orche import addons
    with open(addons.state_dir("demo") / "ticks", "a") as fh:
        fh.write(",".join(sorted(reg["projects"])) + "\\n")
'''
HELPER = 'def line(project, to):\n    return f"demo brief for {to} in {project}"\n'
FLAKY = '''VERSION = "0.1"


def commands(subparsers):
    subparsers.add_parser("flaky-ok", help="registered before the collision")
    subparsers.add_parser("version", help="takes a built-in name")


def brief_text(project, to):
    raise RuntimeError("flaky brief")


def main_text(project):
    raise RuntimeError("flaky main")


def doctor_rows(reg, cfg):
    raise RuntimeError("flaky doctor")


def tick(reg, cfg):
    raise RuntimeError("flaky tick")
'''


def long_text(lines, width=49):
    return "\n".join(f"line {i:03d} " + "x" * (width - 9) for i in range(lines))


class AddonCase(HookCase):
    def setUp(self):
        super().setUp()
        os.environ["ORCHE_ADDONS"] = "1"

    def addon(self, name, init, **files):
        folder = self.home / "addons" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "__init__.py").write_text(init)
        for rel, text in files.items():
            (folder / f"{rel}.py").write_text(text)
        return folder

    def demo(self):
        return self.addon("demo", DEMO, helper=HELPER)

    def orche(self, *argv, input=None, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("ORCA_", "ORCHE_", "CLAUDE"))}
        clean.update({"ORCHE_HOME": str(self.home), "ORCHE_FAKE_ORCA": "1", "ORCHE_ADDONS": "1",
                      "CLAUDE_CONFIG_DIR": str(self.home / "claude")}, **env)
        return subprocess.run([*ORCHE, *argv], input=input, env=clean, cwd=str(self.repo), capture_output=True,
                              text=True, timeout=30)

    def hook_log(self):
        path = self.home / "logs" / "hooks.log"
        return [ln for ln in path.read_text().splitlines() if "\taddons: " in ln] if path.exists() else []

    def start(self, session=None, **over):
        payload = self.payload("session_start_clear.json", **over)
        env = {"ORCHE_ADDONS": "1", **({"ORCHE_SESSION": session} if session else {})}
        return self.run_hook("session_start.py", payload, **env).stdout


class LoadTest(AddonCase):
    def test_names_keep_only_packages_with_a_valid_name(self):
        self.demo()
        self.addon("Bad-Name", "")
        (self.home / "addons" / "nopkg").mkdir()
        (self.home / "addons" / "stray.py").write_text("")
        self.assertEqual(addons.names(), ["demo"])
        mod = addons.load("demo")
        self.assertEqual((mod.__name__, mod.VERSION, mod.helper.__name__),
                         ("orche_addon_demo", "1.2.3", "orche_addon_demo.helper"))
        self.assertIs(addons.load("demo"), mod)
        self.assertIsNone(addons.load("Bad-Name"))
        self.assertEqual(addons.versions(), {"demo": "1.2.3"})
        self.assertTrue(addons.has("tick") and not addons.has("no_such_hook"))

    def test_the_kill_switch_hides_everything(self):
        self.demo()
        os.environ["ORCHE_ADDONS"] = "0"
        self.assertEqual((addons.names(), addons.versions(), addons.has("tick")), ([], {}, False))
        self.assertEqual(dispatch.standing_text(registry.load(), "acme", to="div-acme-build"), STANDING)
        res = self.orche("--help", ORCHE_ADDONS="0")
        self.assertNotIn("demo-hello", res.stdout)
        self.assertEqual(self.orche("addons", ORCHE_ADDONS="0").stdout, "no add-ons\n")
        self.assertEqual(addons.doctor_rows(registry.load(), {}), [])
        out = self.run_hook("session_start.py", self.payload("session_start_clear.json", cwd=str(self.repo)),
                            ORCHE_SESSION="main-acme", ORCHE_ADDONS="0").stdout
        self.assertIn("## STANDING.md", out)
        self.assertNotIn("Add-on", out)

    def test_state_dir(self):
        self.assertEqual(addons.state_dir("demo"), self.home / "addons-state" / "demo")
        self.assertTrue((self.home / "addons-state" / "demo").is_dir())
        with self.assertRaises(ValueError):
            addons.state_dir("../x")


class CliTest(AddonCase):
    def test_its_command_is_in_help_and_runs(self):
        self.demo()
        res = self.orche("--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("Other:\n  demo-hello  say hello from the demo add-on", res.stdout)
        res = self.orche("demo-hello", "--json")
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "hello from demo True\n", ""))

    def test_a_redeclared_global_flag_drops_that_add_ons_commands(self):
        from test_registry import load_cli
        self.demo()
        self.addon("flags", "def commands(sub):\n    sub.add_parser('flags-ok')\n"
                            "    sub.add_parser('flags-bad').add_argument('--dry-run', action='store_true')\n")
        parser = load_cli().build_parser()
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        self.assertIn("demo-hello", sub.choices)
        self.assertFalse({"flags-ok", "flags-bad"} & set(sub.choices))
        self.assertTrue(any("addons: flags: commands skipped: RuntimeError: orche: subcommand 'flags-bad' redeclares "
                            "global flag --dry-run" in ln for ln in self.hook_log()), self.hook_log())

    def test_orche_addons_lists_it_and_its_hooks(self):
        self.demo()
        self.addon("broken", "raise RuntimeError('broken at import')\n")
        res = self.orche("addons")
        where = self.home / "addons"
        self.assertEqual(res.stdout.splitlines(), [
            f"broken\tfailed to import (see logs/hooks.log)\t{paths.tilde(where / 'broken')}",
            f"demo\t1.2.3\t{paths.tilde(where / 'demo')}\tcommands,brief_text,main_text,doctor_rows,tick"])
        rows = json.loads(self.orche("--json", "addons", "list").stdout)
        self.assertEqual([(r["name"], r["loaded"], r["version"]) for r in rows],
                         [("broken", False, None), ("demo", True, "1.2.3")])
        self.assertEqual(self.orche("addons", ORCHE_ADDONS="0").stdout, "no add-ons\n")

    def test_tick_runs_once_and_a_concurrent_tick_exits_silently(self):
        self.demo()
        res = self.orche("addons", "tick")
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))
        ticks = self.home / "addons-state" / "demo" / "ticks"
        self.assertEqual(ticks.read_text(), "acme\n")
        with open(cmd_addons.lock_path(), "a") as fh:       # a tick holds the lock
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            res = self.orche("addons", "tick")
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))
        self.assertEqual(ticks.read_text(), "acme\n")
        res = self.orche("--dry-run", "addons", "tick")
        self.assertEqual((res.returncode, res.stderr, ticks.read_text()), (0, "[dry-run] tick of demo\n", "acme\n"))


class TextTest(AddonCase):
    def test_a_brief_carries_the_text_after_standing(self):
        self.demo()
        text = dispatch.standing_text(registry.load(), "acme", to="div-acme-build")
        self.assertEqual(text, STANDING.rstrip() + "\n\n## Add-on: demo\ndemo brief for div-acme-build in acme")
        self.assertEqual(dispatch.standing_text(registry.load(), "acme"), STANDING)   # a hook's reading
        (self.repo / ".orche" / "STANDING.md").unlink()
        self.assertEqual(dispatch.standing_text(registry.load(), "acme", to="div-acme-build"),
                         "(no STANDING.md)\n\n## Add-on: demo\ndemo brief for div-acme-build in acme")

    def test_orche_dispatch_writes_it_into_the_brief(self):
        self.demo()
        body = DISPATCH_OK.split("```dispatch\n", 1)[1].split("\n```", 1)[0]
        res = self.orche("dispatch", input=body, ORCHE_SESSION="main-acme",
                         ORCHE_SCRATCH_ROOT=str(self.root / "scratch"))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.delivered()                            # its detached deliverer finished
        text = (self.units_dir() / self.only_unit() / "BRIEF.md").read_text()
        self.assertIn("Never force-push.\n\n## Add-on: demo\ndemo brief for div-acme-build in acme\n\npersona: ", text)

    def test_the_brief_cap_cuts_at_a_line_end(self):
        self.addon("long", f"def brief_text(project, to):\n    return {long_text(60)!r}\n")
        text = dispatch.standing_text(registry.load(), "acme", to="div-acme-build")
        block = text.split("## Add-on: long\n", 1)[1]
        kept, cut = block.rsplit("\n", 1)
        self.assertEqual(cut, "[orche] add-on long: cut at 1500 characters")
        self.assertEqual(kept, long_text(30))       # 30 whole lines of 50 characters (newline included)
        self.assertLessEqual(len(kept), addons.BRIEF_CAP)
        self.assertEqual(addons._capped("x", "y" * 2000, 1500),              # one long line: cut at the cap
                         "y" * 1500 + "\n[orche] add-on x: cut at 1500 characters")

    def test_main_gets_its_section_and_no_other_session_loads_an_add_on(self):
        folder = self.demo()
        unit = self.start()                         # feat-acme-checkout's worktree
        self.assertTrue(unit.startswith("## Orche role\nsession: feat-acme-checkout"), unit)
        self.assertNotIn("Add-on", unit)
        self.assertFalse((folder / "imported").exists())
        out = self.start("main-acme", cwd=str(self.repo))
        self.assertIn("\n\n## Add-on: demo\ndemo main text for acme", out)
        self.assertLess(out.index("## STANDING.md"), out.index("## Add-on: demo"))
        self.assertTrue((folder / "imported").exists())

    def test_main_never_exceeds_the_cap_and_add_ons_go_before_standing(self):
        self.addon("long", f"def main_text(project):\n    return {long_text(80)!r}\n")
        out = self.start("main-acme", cwd=str(self.repo))
        section = out.split("## Add-on: long\n", 1)[1].split("\n\n", 1)[0]
        self.assertTrue(section.endswith("\n[orche] add-on long: cut at 1200 characters"), section)
        self.assertLessEqual(len(section) - len("\n[orche] add-on long: cut at 1200 characters"), addons.MAIN_CAP)
        (self.repo / ".orche" / "STANDING.md").write_text(
            "".join(f"{i}. standing order number {i} with some padding text\n" for i in range(1, 400)))
        out = self.start("main-acme", cwd=str(self.repo))
        self.assertLessEqual(len(out.rstrip("\n")), 6000)
        self.assertIn("[orche] truncated to 6000 chars: dropped oldest lines of Add-on: long, STANDING.md", out)
        self.assertIn("standing order number 399", out)


class BrokenTest(AddonCase):
    def setUp(self):
        super().setUp()
        self.demo()
        self.addon("broken", "raise RuntimeError('broken at import')\n")
        self.addon("flaky", FLAKY)

    def test_the_cli_still_works_and_logs_the_import_once(self):
        res = self.orche("version")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(res.stdout.startswith("orche "))
        imports = [ln for ln in self.hook_log()
                   if "addons: broken: import failed: RuntimeError: broken at import" in ln]
        self.assertEqual(len(imports), 1, self.hook_log())
        self.assertTrue(any("addons: flaky: commands skipped:" in ln for ln in self.hook_log()), self.hook_log())
        help_text = self.orche("--help").stdout
        self.assertIn("demo-hello", help_text)
        self.assertNotIn("flaky-ok", help_text)    # none of its commands stay
        self.assertEqual(self.orche("demo-hello").stdout, "hello from demo False\n")

    def test_a_brief_still_renders_with_the_others_text(self):
        reg = registry.load()
        standing = dispatch.standing_text(reg, "acme", to="div-acme-build")
        self.assertTrue(standing.endswith("## Add-on: demo\ndemo brief for div-acme-build in acme"), standing)
        self.assertNotIn("flaky", standing)
        b = brief.write(brief.Block("brief", FIELDS), roster.Roster(reg).member("div-acme-build"), "main-acme",
                        standing, timeout=0)
        self.assertIn("\n## Add-on: demo\ndemo brief for div-acme-build in acme\n\npersona: ", b.path.read_text())
        self.assertTrue(any("addons: flaky: brief_text failed: RuntimeError: flaky brief" in ln
                            for ln in self.hook_log()))
        self.assertEqual(len([ln for ln in self.hook_log() if "addons: broken: import failed" in ln]), 1)

    def test_session_start_doctor_and_tick_skip_it(self):
        out = self.start("main-acme", cwd=str(self.repo))
        self.assertIn("## Add-on: demo\ndemo main text for acme", out)
        self.assertNotIn("Add-on: flaky", out)
        rows = addons.doctor_rows(registry.load(), {})
        self.assertIn(("WARN", "addon broken", f"{paths.tilde(self.home / 'addons' / 'broken')} failed to import "
                                               "(see logs/hooks.log)"), rows)
        self.assertIn(("OK", "demo check", "1 project(s)"), rows)
        self.assertIn(("WARN", "addon flaky", "doctor_rows failed: RuntimeError"), rows)
        addons.tick(registry.load(), {})
        self.assertEqual((self.home / "addons-state" / "demo" / "ticks").read_text(), "acme\n")
        self.assertTrue(any("addons: flaky: tick failed: RuntimeError: flaky tick" in ln for ln in self.hook_log()))


class DoctorTest(AddonCase):
    def test_doctor_shows_the_add_on_row_then_its_own_rows(self):
        from orche.install import Ctx, doctor
        self.demo()
        with mock.patch.object(doctor, "python3_login", lambda: ("OK", "python3 (login shell)", "stub")), \
                mock.patch.object(doctor, "orche_login", lambda: ("OK", "orche (login shell)", "stub")):
            rows = [(r["level"], r["check"], r["detail"]) for r in doctor.checks(Ctx(self.root / "h", dry_run=True))]
        names = [r[1] for r in rows]
        self.assertIn(("OK", "addon demo", f"1.2.3 at {paths.tilde(self.home / 'addons' / 'demo')}"), rows)
        self.assertEqual(names[names.index("addon demo") + 1], "demo check")
        self.assertLess(max(i for i, n in enumerate(names) if n in ("team", "registry")), names.index("addon demo"))


class HeartbeatTest(AddonCase):
    def test_the_heartbeat_starts_a_detached_tick_only_when_an_add_on_has_one(self):
        self.addon("quiet", "VERSION = '1'\n")
        with mock.patch.object(procs, "spawn_orche") as spawn:
            self.assertEqual(reconcile.addon_tick(False), [])
            self.demo()
            (row,) = reconcile.addon_tick(True)
            self.assertEqual((row["line"], spawn.call_count), ("would start the add-ons' tick", 0))
            (row,) = reconcile.addon_tick(False)
        spawn.assert_called_once_with(["addons", "tick"], self.home / "logs" / "addons.log")
        self.assertEqual((row["line"], row["failed"]), ("start the add-ons' tick", None))


class NoteTest(AddonCase):
    def pointers(self):
        return [json.loads(f.read_text()) for f in inbox.box("main-acme").glob("*.json")]

    def test_note_files_an_info_report_to_main(self):
        self.assertTrue(addons.note("acme", "demo", "demo: 2 things to look at", body="- one\n- two"))
        (ptr,) = self.pointers()
        self.assertEqual((ptr["status"], ptr["from"], ptr["unit"], ptr["to"], ptr["urgent"], ptr["summary"]),
                         ("info", "addon-demo", "addon-demo", "main-acme", False, "demo: 2 things to look at"))
        report = Path(ptr["report_path"])
        self.assertEqual(report.parent, self.home / "addons-state" / "demo" / "notes")
        self.assertEqual(report.read_text(), "- one\n- two\n")
        self.assertTrue(addons.note("acme", "demo", "again, urgent", urgent=True))
        self.assertEqual(sorted((p["urgent"], p["report_path"]) for p in self.pointers()),
                         [(False, str(report)), (True, "")])

    def test_no_main_or_a_paused_project_files_nothing(self):
        from orche.flow import guard
        self.assertFalse(addons.note("nosuch", "demo", "x"))
        guard.pause("acme", "owner")
        self.assertFalse(addons.note("acme", "demo", "x", body="y"))
        self.assertEqual(self.pointers(), [])
        self.assertFalse((self.home / "addons-state" / "demo" / "notes").exists())


class UpdateTest(support.TempHomeCase):
    """`orche update` pulls each git add-on after Orche itself (here already current), never failing on one."""

    def setUp(self):
        super().setUp()
        os.environ["ORCHE_ADDONS"] = "1"
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        git = test_update.git
        src, origin, co = base / "src", base / "origin.git", base / "co"
        src.mkdir()
        git(src, "init", "-q")
        test_update.write(src, "0.7.3")
        git(src, "add", "-A")
        git(src, "commit", "-qm", "0.7.3")
        git(base, "clone", "-q", "--bare", str(src), str(origin))
        git(base, "clone", "-q", str(origin), str(co))
        (self.home / "install-state.json").write_text(json.dumps({"mode": "settings", "version": "0.7.3"}))
        support.no_staff(self)
        patcher = mock.patch.object(cmd_update, "ROOT", co)
        patcher.start()
        self.addCleanup(patcher.stop)
        # the add-on's upstream: a local bare repository; the add-on folder is its clone
        self.work, bare = base / "addon-work", base / "addon.git"
        self.work.mkdir()
        git(self.work, "init", "-q")
        (self.work / "__init__.py").write_text('VERSION = "1"\n')
        git(self.work, "add", "-A")
        git(self.work, "commit", "-qm", "1")
        git(base, "clone", "-q", "--bare", str(self.work), str(bare))
        git(self.work, "remote", "add", "origin", str(bare))
        (self.home / "addons").mkdir()
        git(self.home / "addons", "clone", "-q", str(bare), "demo")
        (self.home / "addons" / "plain").mkdir()     # not a git work tree: left alone
        (self.home / "addons" / "plain" / "__init__.py").write_text("")

    def publish(self, version):
        (self.work / "__init__.py").write_text(f'VERSION = "{version}"\n')
        test_update.git(self.work, "commit", "-qam", version)
        test_update.git(self.work, "push", "-q", "origin", "HEAD:main")
        return test_update.git(self.work, "rev-parse", "HEAD").strip()

    def update(self, dry_run=False):
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            code = cmd_update.cmd_update(argparse.Namespace(json=False, dry_run=dry_run))
        return code, so.getvalue(), se.getvalue()

    def test_update_pulls_a_git_add_on(self):
        self.assertEqual(self.update()[:2], (0, "already up to date (0.7.3)\nadd-on demo: up to date\n"))
        head = self.publish("2")
        self.assertEqual(self.update(dry_run=True)[:2],
                         (0, "already up to date (0.7.3)\nwould run: git pull --ff-only in add-on demo\n"))
        self.assertEqual(self.update()[:2], (0, f"already up to date (0.7.3)\nadd-on demo: updated to {head[:7]}\n"))
        self.assertEqual((self.home / "addons" / "demo" / "__init__.py").read_text(), 'VERSION = "2"\n')

    def test_a_failed_pull_is_one_warning(self):
        clone = self.home / "addons" / "demo"
        (clone / "__init__.py").write_text('VERSION = "local"\n')
        test_update.git(clone, "commit", "-qam", "local")
        self.publish("2")                            # diverged: no fast-forward
        code, out, err = self.update()
        self.assertEqual((code, out), (0, "already up to date (0.7.3)\n"))
        (line,) = [ln for ln in err.splitlines() if not ln.startswith("update: ")]   # the progress lines aside
        self.assertTrue(line.startswith("orche: warning: add-on demo: git pull --ff-only failed: fatal: "), line)
