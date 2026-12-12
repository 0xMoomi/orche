"""CLI core: status, depts, statusline, hr, sleep/wake, card (golden strings on a two-project registry)."""
import copy
import datetime as dt
import io
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support
from orche import __version__ as VERSION
from orche import hr, inbox, registry, shell, units
from test_registry import load_cli

SAMPLE = json.loads((support.FIXTURES / "registry.sample.json").read_text())
NOW = dt.datetime(2026, 10, 16, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))


def at(minutes):
    return (NOW - dt.timedelta(minutes=minutes)).isoformat()


def hhmm(minutes):
    return (NOW - dt.timedelta(minutes=minutes)).astimezone().strftime("%H:%M")


class CoreCase(support.TempHomeCase):
    def setUp(self):
        super().setUp()
        self.cli = load_cli()
        self.reg = copy.deepcopy(SAMPLE)
        self.reg["events"].append({"at": "2026-10-15T18:00:00+09:00", "type": "create",
                                   "project": "acme-shop", "unit": "build/search", "by": "div-acme-shop-build"})
        for proj in self.reg["projects"].values():   # rendered by this Orche: no `upgrade:` line
            proj["orche_version"] = VERSION
        registry.save(self.reg)
        (self.home / "config.json").write_text(json.dumps(support.no_wake({"notify": False})))
        self._orig_now, units.now = units.now, lambda: NOW
        self.addCleanup(setattr, units, "now", self._orig_now)
        self.calls = []
        self._orig_runner, shell.RUNNER = shell.RUNNER, self.fake_runner
        self.addCleanup(setattr, shell, "RUNNER", self._orig_runner)
        self.terminals = []

    def fake_runner(self, argv, *, timeout, input, env=None):
        self.calls.append(argv)
        result = {"terminals": self.terminals} if argv[1:3] == ["terminal", "list"] else {}
        return shell.Result(0, json.dumps({"ok": True, "result": result}), "", argv)

    def orche(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = self.cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def write(self, rel, data):
        path = self.home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def counters(self):
        self.write("secrets/requests/a.json", {"name": "STRIPE_KEY", "project": "acme-shop", "status": "pending"})
        self.write("secrets/requests/b.json", {"name": "OLD", "project": "acme-shop", "status": "filled"})
        self.write("secrets/requests/c.json", {"name": "ALGOLIA", "project": "docs-site", "status": "pending"})
        self.write("inbox/div-acme-shop-build/p1.json", {"unit": "u1", "status": "done", "ledger_row": False})
        self.write("inbox/div-acme-shop-build/p2.json", {"unit": "u2", "status": "done", "ledger_row": True})
        self.write("inbox/main-docs-site/p3.json", {"unit": "u3", "status": "failed", "ledger_row": False})


NEVER = "heartbeat: never — install the job with orche install"


class ScaleStatusTest(CoreCase):
    """0.9.0 T4: one line per project whatever the number of features, the queue and runs
    cells, a usage hold's `paused:` line, sub-lines capped per kind, `--project` and the JSON shapes."""

    def thirty(self):
        build = self.reg["projects"]["acme-shop"]["divisions"]["build"]
        base, build["features"] = build["features"][0], []
        for i in range(30):
            f = copy.deepcopy(base)
            for k in ("name", "session", "slug"):
                if isinstance(f.get(k), str):
                    f[k] = f"{f[k]}{i}"
            f["status"] = "active"
            build["features"].append(f)
        registry.save(self.reg)
        for i in range(30):          # thirty units waiting on the owner
            self.write(f"inbox/main-acme-shop/b{i}.json", {"unit": f"acme-shop-f{i}-20261016-{i + 1}",
                                                           "status": "blocked", "at": at(5)})

    def test_thirty_features_print_one_line_and_three_sub_lines_per_kind(self):
        self.thirty()
        code, out, _ = self.orche("status")
        lines = out.splitlines()
        lines = lines[:next(i for i, ln in enumerate(lines) if ln.startswith("docs-site "))]   # acme-shop's rows
        self.assertEqual(code, 0)
        self.assertEqual([ln for ln in lines if not ln.startswith("  ")], [lines[0]])
        self.assertIn(" build●30 · new:", lines[0])
        blocked = [ln for ln in lines if ln.startswith("  blocked:")]
        self.assertEqual(len(blocked), 4)
        self.assertEqual(blocked[-1], "  blocked: … 27 more: orche status --project acme-shop")
        detail = self.orche("status", "--project", "acme-shop")[1].splitlines()
        self.assertEqual(sum(1 for ln in detail if ln.startswith("  blocked:")), 30)

    def test_queue_and_runs_cells_and_a_usage_hold(self):
        from orche import util
        from orche.flow import usage
        from orche.queue import store
        q = store.empty("acme-shop")
        q["entries"] = [{"id": f"pr{n}-{s[0] * 7}", "pr": n, "head": s[0] * 40, "unit": f"u{n}", "state": s,
                         "owner_ok": True} for n, s in ((4, "testing"), (5, "waiting"), (6, "waiting"))]
        q["paused"] = {"by": "div-acme-shop-build", "at": at(10)}
        store.queue_path("acme-shop").parent.mkdir(parents=True, exist_ok=True)
        util.write_json(store.queue_path("acme-shop"), q)
        usage.hit("claude", "API Error: 429", {}, project="acme-shop", unit="u9", stage="work", now=NOW)
        out = self.orche("status", "--project", "shop")[1].splitlines()
        self.assertIn(" build●1 · queue 2/1/0 · new:", out[0])
        self.assertTrue(out[0].endswith(" · runs 0/4"), out[0])
        self.assertIn(f"  paused: claude usage limit until {usage.hhmm(NOW + dt.timedelta(minutes=5), NOW)} "
                      "(1 units held)", out)
        self.assertIn(f"  queue: paused by div-acme-shop-build since {hhmm(10)} — orche queue resume acme-shop", out)
        row = json.loads(self.orche("--json", "status", "--project", "shop")[1])[0]
        self.assertEqual((row["queue"]["waiting"], row["queue"]["testing"], row["queue"]["state"]), (2, 1, "paused"))
        self.assertEqual(row["runs"], {"live": 0, "cap": 4})
        self.assertEqual([(h["vendor"], h["units"]) for h in row["holds"]], [("claude", 1)])
        docs = json.loads(self.orche("--json", "status", "--project", "docs-site")[1])[0]
        self.assertEqual((docs["holds"], docs["queue"]["waiting"]), ([], 0))     # another project's hold

    def test_the_lineage_line_and_the_detail_json(self):
        from orche import cmd_status
        r = {"lineage": "acme-shop-web-round5-20261024-1", "units": 12, "prs": [41, 43, 44, 45], "spend": 14.2,
             "states": {"returned": 1, "running": 2, "merged": 7, "queued": 2}, "since": "10:12"}
        self.assertEqual(cmd_status.lineage_line(r), "L acme-shop-web-round5-20261024-1  12 units: 7 merged · "
                                                     "2 queued · 2 running · 1 returned  PRs #41 #43 #44 …  $14.20  "
                                                     "since 10:12")
        [row] = json.loads(self.orche("--json", "status", "--project", "acme-shop")[1])
        self.assertEqual((row["project"], row["lineages"]), ("acme-shop", []))
        self.assertEqual(self.orche("status", "--project", "nope")[0], 2)


class StatusTest(CoreCase):
    def test_status_golden(self):
        self.counters()
        code, out, err = self.orche("status")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, (
            "acme-shop stage=building awake=2/12 divisions: rnd○ build●1"
            " · new:1 · keys:1 · unverified:1 · spent today n/a · runs 0/4\n"
            "docs-site stage=public awake=0/12 divisions: -"
            " · new:0 · keys:1 · unverified:0 · spent today n/a · runs 0/4\n"
            f"{NEVER}\n"))

    def test_status_without_counter_dirs(self):
        code, out, _ = self.orche("status", "--project", "shop")
        self.assertEqual(code, 0)
        self.assertEqual(out, "acme-shop stage=building awake=2/12 divisions: rnd○ build●1"
                              " · new:1 · keys:0 · unverified:0 · spent today n/a · runs 0/4\n"
                              f"{NEVER}\n")

    def test_spent_today_from_the_project_transcripts(self):
        """Today's responses in the project's and its worktrees' transcript dirs, by list price; $0.00 when
        the root reads and nothing ran; n/a without a readable root (the golden above)."""
        import datetime as dt
        root = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects"
        root.mkdir(parents=True)
        out = self.orche("status", "--project", "shop")[1]
        self.assertIn(" · spent today $0.00 · ", out)
        today = (NOW - dt.timedelta(minutes=5)).isoformat()
        line = {"type": "assistant", "timestamp": today, "message": {
            "id": "m1", "model": "claude-opus-5-5", "usage": {"input_tokens": 0, "output_tokens": 100000}}}
        for name in ("-srv-orca-acme-shop", "-srv-orca-acme-shop-checkout"):
            (root / name).mkdir()
            (root / name / "s.jsonl").write_text(json.dumps(dict(line, message=dict(line["message"], id=name))) + "\n"
                                                  + json.dumps(line) + "\n")
        [row] = json.loads(self.orche("--json", "status", "--project", "shop")[1])
        self.assertAlmostEqual(row["spent_today"], 6.0)   # three distinct responses × 100k output × $20/M
        self.assertIn(" · spent today $6.00 · ", row["line"])

    def test_status_json_and_unknown(self):
        code, out, _ = self.orche("--json", "status", "--project", "acme")
        row = json.loads(out)[0]
        self.assertEqual((code, row["project"], row["awake"], row["divisions"]["build"]),
                         (0, "acme-shop", 2, "active"))
        self.assertEqual(self.orche("status", "nope")[0], 2)
        self.assertIsNone(row["upgrade"])

    def test_status_names_a_project_init_must_upgrade(self):
        reg = registry.load()
        del reg["projects"]["acme-shop"]["orche_version"]          # rendered before the stamp existed
        reg["projects"]["docs-site"]["orche_version"] = "0.0.1"    # rendered by an older Orche
        registry.save(reg)
        now = VERSION
        code, out, err = self.orche("status")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[1::2], [
            f"  upgrade: acme-shop rendered by an earlier version, now {now} — run orche init acme-shop",
            f"  upgrade: docs-site rendered by 0.0.1, now {now} — run orche init docs-site"])
        rows = json.loads(self.orche("--json", "status")[1])
        self.assertEqual([r["upgrade"] for r in rows], [{"rendered_by": None, "now": now},
                                                        {"rendered_by": "0.0.1", "now": now}])
        self.assertEqual(self.orche("statusline", "--cwd", "/srv/orca/acme-shop")[1].count("upgrade"), 0)

    def test_status_names_undelivered_units_and_unread_reports(self):
        """Pointers pending >= 10 min under the project line; younger ones and held notes never."""
        def at(minutes):
            return (NOW - dt.timedelta(minutes=minutes)).isoformat()
        self.write("inbox/div-acme-shop-build/a.json", {"unit": "acme-shop-x-20261016-1", "from": "main-acme-shop",
                                                        "status": "info", "via": "dispatch", "brief_rev": 1,
                                                        "at": at(30)})
        self.write("inbox/div-acme-shop-build/b.json", {"unit": "acme-shop-x-20261016-1", "from": "main-acme-shop",
                                                        "status": "info", "via": "dispatch", "brief_rev": 2,
                                                        "at": at(12)})
        self.write("inbox/div-acme-shop-build/c.json", {"unit": "acme-shop-y-20261016-2", "status": "info",
                                                        "via": "dispatch", "brief_rev": 1, "at": at(5)})
        self.write("inbox/main-acme-shop/d.json", {"unit": "u1", "status": "done", "via": "runner", "at": at(25)})
        self.write("inbox/main-acme-shop/e.json", {"unit": "u2", "status": "question", "at": at(11)})
        self.write("inbox/main-acme-shop/f.json", {"unit": "u3", "status": "info", "from": "orche", "at": at(40)})
        code, out, err = self.orche("status", "--project", "acme")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[1:], [
            "  undelivered: acme-shop-x-20261016-1 → div-acme-shop-build (rev 2, 12 min) — "
            "run `orche deliver acme-shop-x-20261016-1`",
            "  unread: main-acme-shop has 2 report(s) waiting (oldest 25 min) — run `orche nudge main-acme-shop`",
            "  blocked: u2 (question, 11 min) waits for Main",
            NEVER])
        self.assertTrue(out.startswith("acme-shop stage=building "))
        row = json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]
        self.assertEqual(row["undelivered"], [{"unit": "acme-shop-x-20261016-1", "to": "div-acme-shop-build",
                                               "rev": 2, "minutes": 12}])
        self.assertEqual(row["unread"], [{"session": "main-acme-shop", "count": 2, "minutes": 25}])

    def test_status_names_units_waiting_on_the_owner(self):
        """0.6.2: a unit whose newest pointer to Main is blocked/question gets a `blocked:` line until a
        later pointer (an AMEND or STOP files one) or BRIEF.md revision answers it; the summary drops it after
        24 h, the detail view (`--project`) keeps it."""
        root = Path(tempfile.mkdtemp(dir=self.home))
        reg = registry.load()
        reg["projects"]["acme-shop"]["path"] = str(root)
        registry.save(reg)
        unit = "acme-shop-x-20261016-1"
        self.write("inbox/main-acme-shop/a.json", {"unit": unit, "status": "blocked", "at": at(30)})
        self.write("inbox/main-acme-shop/.drained/b.json", {"unit": "acme-shop-y-20261016-2", "status": "question",
                                                           "at": at(3)})
        self.write("inbox/main-acme-shop/c.json", {"unit": "acme-shop-z-20261016-3", "status": "blocked",
                                                   "at": at(60 * 25)})                 # older than the summary's 24 h
        self.write("inbox/main-acme-shop/d.json", {"unit": "acme-shop-w-20261016-4", "status": "blocked",
                                                   "at": at(40)})
        self.write("inbox/main-acme-shop/.drained/e.json", {"unit": "acme-shop-w-20261016-4", "from": "orche",
                                                           "status": "info", "at": at(20)})   # STOP feedback
        out = self.orche("status", "--project", "acme")[1].splitlines()[1:]
        self.assertEqual([x for x in out if "blocked:" in x], [
            f"  blocked: {unit} (blocked, 30 min) waits for Main",
            "  blocked: acme-shop-y-20261016-2 (question, 3 min) waits for Main",
            "  blocked: acme-shop-z-20261016-3 (blocked, 1 d 1 h) waits for Main"])
        self.assertEqual([x for x in self.orche("status")[1].splitlines() if "blocked:" in x], [
            f"  blocked: {unit} (blocked, 30 min) waits for Main",
            "  blocked: acme-shop-y-20261016-2 (question, 3 min) waits for Main"])
        row = json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]
        self.assertEqual([b["unit"] for b in row["blocked"]], [unit, "acme-shop-y-20261016-2", "acme-shop-z-20261016-3"])
        folder = root / ".orche" / "units" / unit                          # an AMEND writes a new BRIEF.md
        folder.mkdir(parents=True)
        (folder / "BRIEF.md").write_text("rev: 2\n")
        later = (NOW - dt.timedelta(minutes=5)).timestamp()
        os.utime(folder / "BRIEF.md", (later, later))
        self.assertEqual([b["unit"] for b in json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]["blocked"]],
                         ["acme-shop-y-20261016-2", "acme-shop-z-20261016-3"])

    def test_the_detail_view_lists_every_waiting_unit_whatever_its_age(self):
        """c132: `orche status --project` lists every unit that waits, however old and however many, one line
        each with its id, who it waits for (the owner for an owner step, else Main), its age and the first line
        of its owner step or ask; the summary keeps its 24 hours and its cap, and `--json` is in step."""
        old, new = "acme-shop-old-20261001-1", "acme-shop-new-20261016-2"
        self.write("inbox/main-acme-shop/a.json", {"unit": old, "status": "question", "summary": "Which rule?\nmore",
                                                   "at": at(60 * 24 * 15)})
        self.write("inbox/main-acme-shop/b.json", {"unit": new, "status": "blocked", "summary": "No staging db",
                                                   "owner": "approve the staging spend", "at": at(30)})
        for i in range(4):                                       # more than the summary's cap, all old
            self.write(f"inbox/main-acme-shop/c{i}.json", {"unit": f"acme-shop-q{i}-20261002-{i}", "status": "question",
                                                           "summary": f"ask {i}", "at": at(60 * 24 * 3)})
        detail = [x for x in self.orche("status", "--project", "acme")[1].splitlines() if x.startswith("  blocked:")]
        self.assertEqual(detail, [
            f"  blocked: {new} (blocked, 30 min) waits for the owner: approve the staging spend; answer in "
            "main-acme-shop",
            f"  blocked: {old} (question, 15 d) waits for Main: Which rule?",
            *[f"  blocked: acme-shop-q{i}-20261002-{i} (question, 3 d) waits for Main: ask {i}" for i in range(4)]])
        summary = self.orche("status")[1].splitlines()
        self.assertEqual([x for x in summary if x.startswith("  blocked:")], [detail[0]])
        [row] = json.loads(self.orche("--json", "status", "--project", "acme")[1])
        self.assertEqual([(b["unit"], b["waits_for"], b["ask"]) for b in row["blocked"][:2]],
                         [(new, "owner", "approve the staging spend"), (old, "main", "Which rule?")])
        self.assertEqual(len(row["blocked"]), 6)
        rows = json.loads(self.orche("--json", "status")[1])
        self.assertEqual([b["unit"] for b in rows[0]["blocked"]], [new])


class DeptsTest(CoreCase):
    def setUp(self):
        super().setUp()
        # LAST_ACTIVITY is shown in local time (units.now: "Current local time"); the golden is KST.
        self.addCleanup(time.tzset)
        self.addCleanup(lambda old=os.environ.get("TZ"): os.environ.pop("TZ", None) if old is None
                        else os.environ.__setitem__("TZ", old))
        os.environ["TZ"] = "KST-9"
        time.tzset()

    def test_depts_golden(self):
        code, out, err = self.orche("depts")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines(), [
            "PROJECT    UNIT            STATUS   MODEL            SESSION                  BRANCH         LAST_ACTIVITY              IDLE  RUNNING",
            "acme-shop  rnd             dormant  claude-opus-5-5  div-acme-shop-rnd        div/rnd        2026-10-01T09:00:00+09:00  15d   0",
            "acme-shop  build           active   claude-opus-5-5  div-acme-shop-build      div/build      2026-10-15T18:30:00+09:00  0d    0",
            "acme-shop  build/checkout  active   claude-opus-5-5  feat-acme-shop-checkout  feat/checkout  2026-10-15T18:00:00+09:00  0d    0",
            "acme-shop  build/search    paused   claude-opus-5-5  feat-acme-shop-search    feat/search    2026-10-03T10:00:00+09:00  12d   0",
        ])

    def test_depts_shows_last_activity_in_the_local_zone(self):
        os.environ["TZ"] = "UTC0"
        time.tzset()
        self.assertIn("2026-10-01T00:00:00+00:00", self.orche("depts")[1].splitlines()[1])

    def test_depts_project_without_divisions(self):
        self.assertEqual(self.orche("depts", "docs-site")[:2], (0, "no divisions\n"))

    def test_depts_json(self):
        rows = json.loads(self.orche("depts", "--json")[1])
        self.assertEqual([r["unit"] for r in rows], ["rnd", "build", "build/checkout", "build/search"])
        self.assertEqual(rows[0]["idle_days"], 15)


class StatuslineTest(CoreCase):
    def line(self, cwd="/srv/orca/acme-shop"):
        """`orche statusline` for `cwd`, without its colours."""
        from orche import statusline
        return statusline.plain(self.orche("statusline", "--cwd", cwd)[1])

    def cached(self):
        return (self.home / "status" / "acme-shop.line").read_text(encoding="utf-8").splitlines()

    def test_unregistered_cwd_prints_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.orche("statusline", "--cwd", tmp), (0, "", ""))
        self.assertFalse((self.home / "status").exists())

    def test_registered_path_writes_line(self):
        from orche import statusline
        self.counters()
        code, out, err = self.orche("statusline", "--cwd", "/srv/orca/acme-shop/src/app")
        self.assertEqual((code, statusline.plain(out), err), (0, "BUILD 0/1 · R&D ○ · 🔑1\n", ""))
        self.assertEqual((self.home / "status" / "acme-shop.line").read_text(), out)   # colours and all
        rec = json.loads(self.orche("--json", "statusline", "--cwd", "/srv/orca/acme-shop")[1])
        self.assertEqual(rec, {"project": "acme-shop", "line": "BUILD 0/1 · R&D ○ · 🔑1"})   # JSON is plain

    def test_one_roster_per_refresh(self):
        from orche import roster
        built, orig = [], roster.Roster

        class Counting(orig):
            def __init__(self, *a, **k):
                built.append(1)
                super().__init__(*a, **k)

        roster.Roster = Counting
        self.addCleanup(setattr, roster, "Roster", orig)
        self.counters()
        self.assertEqual(self.line("/srv/orca/acme-shop/src/app"), "BUILD 0/1 · R&D ○ · 🔑1\n")
        self.assertEqual(len(built), 1)

    def test_marker_and_zero_cells_omitted(self):
        self.counters()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".orche").mkdir()
            (Path(tmp) / ".orche" / "project").write_text("docs-site\n")
            (Path(tmp) / "sub").mkdir()
            code, out, _ = self.orche("statusline", "--cwd", str(Path(tmp) / "sub"))
        self.assertEqual((code, out), (0, "🔑1\n"))

    def test_unit_worktree_resolves_project(self):
        self.assertEqual(self.line("/srv/orca/acme-shop-checkout"), "BUILD 0/1 · R&D ○\n")

    def test_missing_registry_is_silent(self):
        (self.home / "registry.json").unlink()
        self.assertEqual(self.orche("statusline", "--cwd", "/srv/orca/acme-shop"), (0, "", ""))

    def test_waiting_spend_and_paused(self):
        """waiting first (the open ask plus the units blocked on an owner step; a unit that waits for Main is not
        the owner's), today's spend last (kept from the last transcript read, dropped the next day), PAUSED in place
        of the counters while a pause holds."""
        from orche import statusline
        from orche.flow import guard, owner
        self.write("inbox/main-acme-shop/q.json", {"unit": "u9", "status": "question", "owner": "pick the plan",
                                                   "at": units.iso(NOW)})
        self.write("inbox/main-acme-shop/m.json", {"unit": "u8", "status": "question", "summary": "which rule?",
                                                   "at": units.iso(NOW)})   # waits for Main: not counted
        owner.record("acme-shop", "Approve the plan?", kind="decision", source="main", now=NOW)
        statusline.refresh(registry.load(), "acme-shop", spent=4.2)
        cached = self.cached()
        self.assertEqual([statusline.plain(cached[0]), cached[1]],
                         ["⚠ waiting 2 · BUILD 0/1 · R&D ○ · $4.20 today", f"spent {NOW.date()} 4.200000"])
        self.assertEqual(self.line(), "⚠ waiting 2 · BUILD 0/1 · R&D ○ · $4.20 today\n")   # the kept spend survives
        statusline.refresh(registry.load(), "acme-shop", spent=None)
        self.assertEqual(self.line(), "⚠ waiting 2 · BUILD 0/1 · R&D ○ · spend n/a\n")
        units.now = lambda: NOW + dt.timedelta(days=1)   # another day: the spend is gone, the question too old
        self.assertEqual(self.line(), "⚠ waiting 1 · BUILD 0/1 · R&D ○\n")
        guard.pause("acme-shop", "main-acme-shop")
        self.assertEqual(self.line(), 'PAUSED by the owner · say "resume" in Main\n')

    def test_colour_marks_what_matters(self):
        """Yellow what waits on the owner, green bold the live runs, the asleep divisions dimmed, the rest
        plain; a pause turns the whole line red. A worker's run counts in its division's cell, a head's
        run only in the total."""
        from orche import statusline
        from orche.flow import guard, owner
        self.counters()
        owner.record("acme-shop", "Approve the plan?", kind="decision", source="main", now=NOW)
        for unit, to in (("u1", "feat-acme-shop-checkout"), ("u2", "div-acme-shop-build")):
            self.write(f"runs/acme-shop/{unit}.lock", {"pid": os.getpid(), "unit": unit, "to": to})
        statusline.refresh(registry.load(), "acme-shop", spent=10.75)
        self.assertEqual(self.cached()[0], "\033[33m⚠ waiting 1\033[0m · \033[1;32m▶ running 2\033[0m · BUILD 1/1"
                                           " · \033[2mR&D ○\033[0m · 🔑1 · $10.75 today")
        guard.pause("acme-shop", "main-acme-shop")
        statusline.refresh(registry.load(), "acme-shop")
        self.assertEqual(self.cached()[0], '\033[31mPAUSED by the owner · say "resume" in Main\033[0m')
        with mock.patch.object(guard, "spend_status", lambda key, now=None: {"spent": 31.0, "since": "00:00",
                                                                             "cap": 30.0}):
            self.assertEqual(self.line(), 'PAUSED spend cap $30 reached · say "resume" in Main\n')

    def test_order_work_then_awake_then_asleep(self):
        """Divisions with workers first (`running/assigned`), then the awake ones without (`●`, `◐`
        onboarding), then the asleep ones; zero cells hidden."""
        reg = registry.load()
        divs = reg["projects"]["acme-shop"]["divisions"]
        divs["gtm"] = {**divs["rnd"], "status": "onboarding", "session": "div-acme-shop-gtm", "branch": "div/gtm",
                       "worktree": "repo-acme::/srv/orca/acme-shop-gtm"}
        divs["research"] = {**divs["rnd"], "status": "active", "session": "div-acme-shop-research",
                            "branch": "div/research", "worktree": "repo-acme::/srv/orca/acme-shop-research"}
        registry.save(reg)
        self.assertEqual(self.line(), "BUILD 0/1 · RS ● GTM ◐ · R&D ○\n")

    def test_korean_owner_reads_korean_in_the_same_order_and_colours(self):
        from orche import statusline
        from orche.flow import guard, owner
        self.counters()
        owner.record("acme-shop", "Approve the plan?", kind="decision", source="main", now=NOW)
        self.write("runs/acme-shop/u1.lock", {"pid": os.getpid(), "unit": "u1", "to": "feat-acme-shop-checkout"})
        statusline.refresh(registry.load(), "acme-shop", spent=10.75)
        english = self.cached()[0]
        (self.home / "status" / "lang").write_text("ko\n")
        statusline.refresh(registry.load(), "acme-shop")
        korean = self.cached()[0]
        self.assertEqual(statusline.plain(korean), "⚠ \ub300\uae30 1 · ▶ \uc2e4\ud589 1 · BUILD 1/1 · R&D ○ · 🔑1"
                                                   " · \uc624\ub298 $10.75")
        ansi = "\033\\[[0-9;]*m"
        self.assertEqual(re.findall(ansi, korean), re.findall(ansi, english))
        statusline.refresh(registry.load(), "acme-shop", spent=None)
        self.assertTrue(self.line().endswith(" · \uc624\ub298 \ube44\uc6a9 n/a\n"))
        guard.pause("acme-shop", "main-acme-shop")
        self.assertEqual(self.line(), '\uc77c\uc2dc\uc815\uc9c0 \uc9c1\uc811 \uba48\ucda4 · Main\uc5d0 '
                                      '"\uc7ac\uac1c"\ub77c\uace0 \ub9d0\ud558\uc138\uc694\n')
        for word in ("fr", "../labels.ko", ""):          # no labels for it: English
            (self.home / "status" / "lang").write_text(word + "\n")
            self.assertEqual(self.line(), 'PAUSED by the owner · say "resume" in Main\n', word)

    def test_every_language_has_the_same_labels(self):
        from orche import staff, statusline
        keys = {lang: set(statusline.labels(lang)) for lang in staff.LANGUAGES}
        self.assertEqual(sorted(p.name for p in statusline.LABELS.iterdir()),
                         sorted(f"labels.{lang}.json" for lang in staff.LANGUAGES))
        self.assertEqual(len({frozenset(k) for k in keys.values()}), 1, keys)
        for lang in staff.LANGUAGES:
            self.assertNotRegex(json.dumps(statusline.labels(lang), ensure_ascii=False), "[\u2013\u2014]")

    def test_fast_without_orca(self):
        (self.home / "status").mkdir()
        (self.home / "status" / "lang").write_text("ko\n")
        timings = []
        for _ in range(5):        # the best of five: a loaded machine slows some runs, not the code
            start = time.perf_counter()
            self.orche("statusline", "--cwd", "/srv/orca/acme-shop")
            timings.append(time.perf_counter() - start)
        self.assertLess(min(timings), 0.05)
        self.assertEqual(self.calls, [])


class StatuslineLanguageTest(CoreCase):
    """learn_language caches the owner's language (staff.language over the newest owner prompts to every
    Main) in status/lang; the heartbeat pass, init and update call it, the status line only reads it."""

    def prompts(self, *texts):
        from orche.hr import panes
        from orche.janitor import discover
        folder = panes.claude_projects() / discover.claude_slug("/srv/orca/acme-shop")
        folder.mkdir(parents=True, exist_ok=True)
        base = NOW - dt.timedelta(hours=1)
        rows = [{"type": "custom-title", "customTitle": "main-acme-shop"}]
        for i, text in enumerate(texts):
            ts = (base + dt.timedelta(minutes=i)).isoformat()
            rows += [{"type": "user", "timestamp": ts, "message": {"role": "user", "content": text}},
                     {"type": "assistant", "timestamp": ts,
                      "message": {"id": f"m{i}", "role": "assistant", "content": [{"type": "text", "text": "ok"}]}}]
        (folder / "s1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def lang(self):
        return (self.home / "status" / "lang").read_text()

    def test_the_owners_prompts_decide(self):
        from orche import statusline
        korean = "\uc624\ub298 \ubc30\ud3ec \uc0c1\ud669 \uc54c\ub824 \uc918"
        self.prompts(korean, korean, "ship it")
        statusline.learn_language(registry.load())
        self.assertEqual(self.lang(), "ko\n")
        self.assertEqual(statusline.cached_language(), "ko")
        self.prompts("ship the pricing page", "and the docs", korean)
        statusline.learn_language(registry.load())
        self.assertEqual(self.lang(), "en\n")
        self.assertFalse(any(argv[0] == "defaults" for argv in self.calls))   # prompts decide: no locale read

    def test_no_prompts_read_the_macos_locale(self):
        from orche import statusline
        self.assertEqual(statusline.cached_language(), "en")                 # nothing cached yet: English
        self.assertIsNone(statusline.cached_language(default=None))         # Main's role card names none
        inner = shell.RUNNER
        shell.RUNNER = lambda argv, **kw: (shell.Result(0, "ko_KR\n", "", argv) if argv[0] == "defaults"
                                           else inner(argv, **kw))
        statusline.learn_language(registry.load())
        self.assertEqual(self.lang(), "ko\n")


class RunningVisibilityTest(CoreCase):
    """Live `orche run` lock files (ORCHE_HOME/runs/<proj>/<unit>.lock) show in status, depts, statusline."""

    def lock(self, unit, to, pid):
        self.write(f"runs/acme-shop/{unit}.lock", {"pid": pid, "unit": unit, "to": to})

    def fake_runner(self, argv, *, timeout, input, env=None):
        if argv[0] == "ps":       # reconcile's pid check sees the real process table
            return self._orig_runner(argv, timeout=timeout, input=input)
        return super().fake_runner(argv, timeout=timeout, input=input)

    def holder(self, unit):
        """A live process `ps` shows as `orche run <unit>` (status/depts reconcile other pids away)."""
        script = self.home / "launcher" / "orche"
        script.parent.mkdir(exist_ok=True)
        script.write_text("#!/bin/sh\nwhile :; do sleep 1; done\n")
        script.chmod(0o755)
        proc = subprocess.Popen([str(script), "run", unit])
        self.addCleanup(lambda: (proc.kill(), proc.wait()))
        deadline = time.monotonic() + 10
        while f"run {unit}" not in subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(proc.pid)],
                                                  capture_output=True, text=True).stdout:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.05)
        return proc.pid

    def setUp(self):
        super().setUp()
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.lock("acme-shop-a-20261016-1", "div-acme-shop-build", self.holder("acme-shop-a-20261016-1"))
        self.lock("acme-shop-b-20261016-2", "feat-acme-shop-checkout", self.holder("acme-shop-b-20261016-2"))
        self.lock("acme-shop-c-20261016-3", "div-acme-shop-build", dead.pid)   # stale: not counted

    def test_status_shows_running_per_project(self):
        out = self.orche("status")[1].splitlines()
        self.assertTrue(out[0].endswith(" · runs 2/4"), out[0])
        self.assertTrue(out[1].endswith(" · runs 0/4"), out[1])
        self.assertEqual(json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]["running"], 2)

    def test_depts_counts_runs_per_session(self):
        rows = {r["unit"]: r["running"] for r in json.loads(self.orche("--json", "depts")[1])}
        self.assertEqual(rows, {"rnd": 0, "build": 1, "build/checkout": 1, "build/search": 0})
        self.assertTrue(self.orche("depts")[1].splitlines()[2].endswith("0d    1"))

    def test_statusline_running_cells(self):
        """Both live runs in the total; in BUILD's cell only its worker's (the head's run is not a worker)."""
        from orche import statusline
        out = self.orche("statusline", "--cwd", "/srv/orca/acme-shop")[1]
        self.assertEqual(statusline.plain(out), "▶ running 2 · BUILD 1/1 · R&D ○\n")


class CustomDivisionTest(CoreCase):
    """A custom division (`design`, label "Design") shows in status, depts and the status line, and
    sleeps/wakes like a standard one."""

    def setUp(self):
        super().setUp()
        proj = self.reg["projects"]["acme-shop"]
        proj["custom_divisions"] = {"design": {"label": "Design", "charter": "Owns the visual system.",
                                               "model": "claude-opus-5-5", "effort": "high"}}
        proj["divisions"]["design"] = {"status": "dormant", "worktree": "repo-acme::/srv/orca/acme-shop-design",
                                       "branch": "div/design", "session": "div-acme-shop-design",
                                       "model": "claude-opus-5-5",
                                       "last_activity": "2026-10-14T09:00:00+09:00"}
        registry.save(self.reg)

    def test_status_lists_the_custom_division_last(self):
        line = self.orche("status", "--project", "acme")[1]
        self.assertTrue(line.startswith("acme-shop stage=building awake=2/12 divisions: rnd○ build●1 design○ · "),
                        line)
        row = json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]
        self.assertEqual(row["divisions"], {"rnd": "dormant", "build": "active", "design": "dormant"})

    def test_depts_lists_the_custom_division(self):
        rows = json.loads(self.orche("--json", "depts", "acme")[1])
        self.assertEqual([r["unit"] for r in rows], ["rnd", "build", "build/checkout", "build/search", "design"])
        self.assertEqual((rows[-1]["session"], rows[-1]["branch"], rows[-1]["idle_days"]),
                         ("div-acme-shop-design", "div/design", 2))

    def _design_workers(self):
        design = self.reg["projects"]["acme-shop"]["divisions"]["design"]
        design["status"] = "active"
        design["features"] = [{"name": n, "status": st, "session": f"feat-acme-shop-{n}", "branch": f"feat/{n}",
                               "worktree": f"repo-acme::/srv/orca/acme-shop-{n}", "scope": [f"web/{n}/**"],
                               "model": "claude-opus-5-5", "created": "2026-10-13T09:00:00+09:00",
                               "last_activity": "2026-10-14T09:00:00+09:00", "reason": f"design {n}"}
                              for n, st in (("web-roulette", "active"), ("web-hud", "active"), ("web-fx", "paused"))]
        registry.save(self.reg)

    def test_design_workers_count_in_their_cell(self):  # teams §4.5
        self._design_workers()
        from orche import statusline
        self.assertEqual(statusline.plain(self.orche("statusline", "--cwd", "/srv/orca/acme-shop-design")[1]),
                         "BUILD 0/1 · DES 0/2 · R&D ○\n")
        line = self.orche("status", "--project", "acme")[1]
        self.assertIn("divisions: rnd○ build●1 design●2 · ", line)
        row = json.loads(self.orche("--json", "status", "--project", "acme")[1])[0]
        self.assertEqual(row["active_features"], 3)
        rows = json.loads(self.orche("--json", "depts", "acme")[1])
        self.assertEqual([(r["unit"], r["status"], r["model"], r["branch"]) for r in rows[-4:]],
                         [("design", "active", "claude-opus-5-5", "div/design"),
                          ("design/web-roulette", "active", "claude-opus-5-5", "feat/web-roulette"),
                          ("design/web-hud", "active", "claude-opus-5-5", "feat/web-hud"),
                          ("design/web-fx", "paused", "claude-opus-5-5", "feat/web-fx")])

    def test_statusline_cell_is_the_label_short_form(self):
        from orche import statusline
        self.assertEqual(statusline.plain(self.orche("statusline", "--cwd", "/srv/orca/acme-shop-design")[1]),
                         "BUILD 0/1 · R&D ○ DES ○\n")
        proj = self.reg["projects"]["acme-shop"]
        for label, cell in (("QA", "QA"), ("Brand & Docs", "BRA"), ("デザイン チーム", "デザイ"), ("--", "DES"),
                            ("Opsy", "OPSY"), ("Builders", "BUI"), ("R2D2", "RD")):
            proj["custom_divisions"]["design"]["label"] = label
            self.assertEqual(statusline.custom_cells(proj)["design"], cell, label)

    def test_statusline_cells_are_unique_and_never_a_standard_cell(self):
        """M1: 3, then 4, then 5 letters, then the 3-letter form plus a digit; first added keeps its cell."""
        from orche import statusline
        spec = self.reg["projects"]["acme-shop"]["custom_divisions"]["design"]
        labels = {"design": "Design", "designers": "Designers", "design2": "Designer", "design3": "Designers 2",
                  "gtmx": "G.T.M.", "opsx": "Op's", "qa": "QA", "qa2": "Q&A"}
        proj = {"custom_divisions": {n: {**spec, "label": lab} for n, lab in labels.items()}}
        self.assertEqual(statusline.custom_cells(proj),
                         {"design": "DES", "designers": "DESI", "design2": "DESIG", "design3": "DES2",
                          "gtmx": "GTM2", "opsx": "OPS2", "qa": "QA", "qa2": "QA2"})
        cells = list(statusline.custom_cells(proj).values())
        self.assertEqual(len(cells), len(set(cells)))
        self.assertFalse(set(cells) & set(statusline.SHORT.values()))

    def test_wake_dry_run_opens_the_custom_division(self):
        code, out, err = self.orche("--dry-run", "wake", "div-acme-shop-design")
        self.assertEqual((code, out), (0, "would wake div-acme-shop-design (dry-run)\n"), err)
        self.assertIn("--worktree id:repo-acme::/srv/orca/acme-shop-design --title div-acme-shop-design", err)
        self.assertEqual(registry.load(), self.reg)

    def test_hr_audit_reads_the_custom_division_files(self):
        from orche.hr import audit
        files = [str(p) for p in audit._decision_files(self.reg["projects"]["acme-shop"])]
        self.assertIn("/srv/orca/acme-shop-design/.orche/div/design/DECISIONS.tsv", files)


class HrTest(CoreCase):
    def test_freeze_unfreeze_events_and_log(self):
        self.assertEqual(self.orche("hr", "freeze")[:2], (0, "frozen\n"))
        self.assertEqual(self.orche("hr", "freeze")[:2], (0, "already frozen\n"))
        reg = registry.load()
        self.assertTrue(reg["frozen"])
        self.assertEqual(reg["events"][-1]["type"], "freeze")
        self.assertEqual(self.orche("hr", "unfreeze")[:2], (0, "unfrozen\n"))
        self.assertFalse(registry.load()["frozen"])
        code, out, _ = self.orche("hr", "log", "--tail", "2")
        lines = out.splitlines()
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith(" freeze by user") and lines[1].endswith(" unfreeze by user"), lines)
        self.assertEqual(self.calls, [])  # notify disabled in config

    def test_freeze_dry_run_mutates_nothing(self):
        self.assertEqual(self.orche("--dry-run", "hr", "freeze")[:2], (0, "would freeze (dry-run)\n"))
        self.assertFalse(registry.load()["frozen"])
        self.assertFalse(hr.log_path().exists())

    def test_log_creates_missing_file(self):
        self.assertEqual(self.orche("hr", "log")[:2], (0, "# HR log\n\n"))
        self.assertTrue(hr.log_path().exists())


class SleepWakeTest(CoreCase):
    def setUp(self):
        super().setUp()
        self.wt = self.home / "wt-build"
        self.reg["projects"]["acme-shop"]["divisions"]["build"]["worktree"] = f"repo-acme::{self.wt}"
        registry.save(self.reg)
        self.handoff = self.wt / ".orche" / "div" / "build" / "HANDOFF.md"
        self.note = ""   # the comment `orca worktree show` answers for a workspace, or an Orca error

    def fake_runner(self, argv, *, timeout, input, env=None):
        if argv[1:3] != ["worktree", "show"]:
            return super().fake_runner(argv, timeout=timeout, input=input, env=env)
        self.calls.append(argv)
        envelope = ({"ok": False, "error": {"code": "selector_not_found", "message": "no such workspace"}}
                    if isinstance(self.note, Exception) else {"ok": True, "result": {"worktree": {"comment": self.note}}})
        return shell.Result(0, json.dumps(envelope), "", argv)

    def note_calls(self):
        return [c for c in self.calls if c[1:3] in (["worktree", "show"], ["worktree", "set"])]

    def fresh_handoff(self):
        self.handoff.parent.mkdir(parents=True, exist_ok=True)
        self.handoff.write_text("next: integrate checkout\n")

    def test_sleep_refuses_stale_handoff(self):
        self.fresh_handoff()
        old = time.time() - 45 * 60
        os.utime(self.handoff, (old, old))
        code, out, err = self.orche("sleep", "div-acme-shop-build")
        self.assertEqual((code, out), (3, ""))
        self.assertIn("HANDOFF.md is stale (modified 45 min ago:", err)
        self.assertIn("update it before sleeping", err)
        self.assertEqual(registry.load()["projects"]["acme-shop"]["divisions"]["build"]["status"], "active")

    def test_sleep_refuses_missing_handoff(self):
        code, _, err = self.orche("sleep", "div-acme-shop-build")
        self.assertEqual(code, 3)
        self.assertIn("HANDOFF.md is stale (missing:", err)

    def test_sleep_dry_run_prints_orca_argv(self):
        self.fresh_handoff()
        code, out, err = self.orche("--dry-run", "sleep", "div-acme-shop-build")
        self.assertEqual((code, out), (0, "would sleep div-acme-shop-build (dry-run)\n"))
        self.assertEqual(err, "[dry-run] orca terminal close --terminal <div-acme-shop-build> --json\n"
                              f"[dry-run] orca worktree set --worktree id:repo-acme::{self.wt} --comment "
                              f"{hr.transitions.RESTING} --json\n")
        self.assertEqual(registry.load(), self.reg)
        self.assertEqual(self.calls, [])

    def test_sleep_closes_pane_and_records(self):
        self.fresh_handoff()
        self.terminals = [{"handle": "t-9", "title": "div-acme-shop-build"}]
        code, out, _ = self.orche("sleep", "div-acme-shop-build")
        self.assertEqual((code, out), (0, "div-acme-shop-build paused\n"))
        self.assertIn(["orca", "terminal", "close", "--terminal", "t-9", "--json"], self.calls)
        reg = registry.load()
        self.assertEqual(reg["projects"]["acme-shop"]["divisions"]["build"]["status"], "paused")
        self.assertEqual({k: reg["events"][-1][k] for k in ("type", "project", "unit")},
                         {"type": "sleep", "project": "acme-shop", "unit": "build"})
        self.assertIn("sleep div-acme-shop-build by user", hr.log_path().read_text())

    # -- the resting note on a division's Orca card --------------------------------------------------
    def test_a_division_put_to_sleep_shows_the_resting_note_and_waking_clears_it(self):
        """Sleep writes the note on an empty card after the record; wake clears only that note, with a
        blank comment (Orca's CLI drops an empty one)."""
        sel = f"id:repo-acme::{self.wt}"
        self.fresh_handoff()
        self.terminals = [{"handle": "t-9", "title": "div-acme-shop-build"}]
        self.assertEqual(self.orche("sleep", "div-acme-shop-build")[:2], (0, "div-acme-shop-build paused\n"))
        show = ["orca", "worktree", "show", "--worktree", sel, "--json"]
        self.assertEqual(self.note_calls(), [show, ["orca", "worktree", "set", "--worktree", sel, "--comment",
                                                    "Resting: starts when Main hands it work", "--json"]])
        self.assertEqual(self.calls[-3][1:3], ["terminal", "close"])   # after the pane closed
        self.calls.clear()
        self.terminals = []
        self.note = hr.transitions.RESTING
        self.assertEqual(self.orche("wake", "div-acme-shop-build")[:2], (0, "div-acme-shop-build active\n"))
        self.assertEqual(self.note_calls(), [show, ["orca", "worktree", "set", "--worktree", sel, "--comment", " ",
                                                    "--json"]])
        self.assertEqual(registry.load()["projects"]["acme-shop"]["divisions"]["build"]["status"], "active")

    def test_a_note_someone_else_wrote_stays_and_a_blank_one_is_not_rewritten(self):
        self.note = "waiting on the design review"
        self.fresh_handoff()
        self.assertEqual(self.orche("sleep", "div-acme-shop-build")[0], 0)
        self.assertEqual(self.orche("wake", "div-acme-shop-build")[0], 0)
        self.note = " "
        self.fresh_handoff()
        self.assertEqual(self.orche("sleep", "div-acme-shop-build")[0], 0)   # whitespace counts as no note: set
        self.assertEqual(self.orche("wake", "div-acme-shop-build")[0], 0)    # not ours to clear
        self.assertEqual([c[-3:-1] for c in self.calls if c[1:3] == ["worktree", "set"]],
                         [["--comment", hr.transitions.RESTING]])

    def test_an_orca_error_on_the_note_is_one_log_line_and_the_sleep_stands(self):
        self.note = RuntimeError("selector_not_found")
        self.fresh_handoff()
        self.assertEqual(self.orche("sleep", "div-acme-shop-build")[:2],
                         (0, "div-acme-shop-build paused (no open pane)\n"))
        self.assertEqual(registry.load()["projects"]["acme-shop"]["divisions"]["build"]["status"], "paused")
        self.assertFalse([c for c in self.calls if c[1:3] == ["worktree", "set"]])
        self.assertIn(f"resting note on repo-acme::{self.wt} not set: selector_not_found: no such workspace",
                      (self.home / "logs" / "hr.log").read_text())

    def test_a_feature_never_gets_the_note(self):
        self.assertEqual(self.orche("wake", "feat-acme-shop-search")[0], 0)
        self.assertEqual(self.note_calls(), [])

    def test_sleep_without_pane_just_records(self):
        self.fresh_handoff()
        self.assertEqual(self.orche("sleep", "div-acme-shop-build")[:2],
                         (0, "div-acme-shop-build paused (no open pane)\n"))

    def test_wake_dry_run_prints_orca_argv(self):
        code, out, err = self.orche("wake", "feat-acme-shop-search", "--dry-run")
        self.assertEqual((code, out), (0, "would wake feat-acme-shop-search (dry-run)\n"))
        self.assertEqual(err, "orche: no transcript named feat-acme-shop-search; the pane starts a fresh session\n"
                              "[dry-run] orca terminal create --worktree id:repo-acme::/srv/orca/acme-shop-search"
                              f" --title feat-acme-shop-search --command PATH={support.ROOT / 'bin'}:$PATH"
                              " ORCHE_SESSION=feat-acme-shop-search CLAUDE_CODE_PROMPT_CACHE_TTL=1h claude --permission-mode bypassPermissions"
                              " --name feat-acme-shop-search --json\n")
        self.assertEqual(registry.load(), self.reg)

    def test_wake_dry_run_json_argv_carries_bypass_permissions(self):
        code, out, _ = self.orche("--json", "wake", "feat-acme-shop-search", "--dry-run")
        self.assertEqual(code, 0)
        command = json.loads(out)["argv"][json.loads(out)["argv"].index("--command") + 1]
        self.assertIn(" --permission-mode bypassPermissions --name feat-acme-shop-search", command)

    def test_wake_and_sleep_load_the_registry_once(self):
        from unittest import mock
        with mock.patch.object(registry, "load", wraps=registry.load) as load:
            self.assertEqual(self.orche("wake", "feat-acme-shop-search", "--dry-run")[0], 0)
            self.assertEqual(load.call_count, 1)
            load.reset_mock()
            self.orche("sleep", "div-acme-shop-build", "--dry-run")
            self.assertEqual(load.call_count, 1)

    def test_wake_creates_pane_and_records(self):
        code, out, _ = self.orche("wake", "feat-acme-shop-search")
        self.assertEqual((code, out), (0, "feat-acme-shop-search active\n"))
        self.assertEqual(self.calls[-1][:3], ["orca", "terminal", "create"])
        self.assertIn(f"PATH={support.ROOT / 'bin'}:$PATH ORCHE_SESSION=feat-acme-shop-search CLAUDE_CODE_PROMPT_CACHE_TTL=1h claude "
                      "--permission-mode bypassPermissions --name feat-acme-shop-search", self.calls[-1])
        reg = registry.load()
        self.assertEqual(reg["projects"]["acme-shop"]["divisions"]["build"]["features"][1]["status"], "active")
        self.assertEqual((reg["events"][-1]["type"], reg["events"][-1]["unit"]), ("wake", "build/search"))

    # -- R3: an active unit whose pane is gone ---------------------------------------------------
    def test_wake_active_unit_without_pane_reopens_it(self):
        self.reg["limits"]["max_awake_sessions"] = 1   # already counted as awake: the cap does not apply
        registry.save(self.reg)
        code, out, err = self.orche("wake", "div-acme-shop-build")
        self.assertEqual((code, out, err), (0, "div-acme-shop-build pane reopened\n", "orche: no transcript named div-acme-shop-build; the pane starts a fresh session\n"))
        self.assertEqual([c[1:3] for c in self.calls], [["terminal", "list"], ["terminal", "create"]])
        create = self.calls[-1]
        self.assertEqual(create[create.index("--worktree") + 1], f"id:repo-acme::{self.wt}")
        self.assertEqual(create[create.index("--title") + 1], "div-acme-shop-build")
        self.assertEqual(create[create.index("--command") + 1],
                         f"PATH={support.ROOT / 'bin'}:$PATH ORCHE_SESSION=div-acme-shop-build CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 "
                         "claude --permission-mode bypassPermissions --name div-acme-shop-build")
        reg = registry.load()
        self.assertEqual(reg["projects"]["acme-shop"]["divisions"]["build"]["status"], "active")
        self.assertEqual(reg["events"], self.reg["events"])
        self.assertIn("reopen div-acme-shop-build pane by user", hr.log_path().read_text())
        self.assertTrue((self.home / "activity" / "div-acme-shop-build").is_file())

    def test_wake_active_unit_with_pane_stays_already_active(self):
        self.terminals = [{"handle": "t-9", "title": "✳ div-acme-shop-build"}]
        code, out, _ = self.orche("wake", "div-acme-shop-build")
        self.assertEqual((code, out), (0, "div-acme-shop-build is already active\n"))
        # 0.7.2: the pane found is verified by handle (`terminal read`; not conclusive here: a fresh list)
        self.assertEqual([c[1:3] for c in self.calls], [["terminal", "list"], ["terminal", "read"], ["terminal", "list"]])
        self.assertEqual(registry.load(), self.reg)
        self.assertFalse(hr.log_path().exists())

    def test_wake_active_unit_without_pane_dry_run(self):
        code, out, err = self.orche("--dry-run", "wake", "div-acme-shop-build")
        self.assertEqual((code, out), (0, "would reopen div-acme-shop-build pane (dry-run)\n"))
        self.assertIn("\n[dry-run] orca terminal create --worktree", err)
        self.assertEqual([c[1:3] for c in self.calls], [["terminal", "list"]])
        self.assertEqual(registry.load(), self.reg)

    def test_wake_refuses_over_limit(self):
        self.reg["limits"]["max_awake_sessions"] = 2
        registry.save(self.reg)
        code, _, err = self.orche("wake", "feat-acme-shop-search")
        self.assertEqual(code, 3)
        self.assertIn("awake limit reached (2/2)", err)
        self.assertEqual(self.calls, [])

    def dormant_build(self, limit=12):
        self.reg["projects"]["acme-shop"]["divisions"]["build"]["status"] = "dormant"
        self.reg["limits"]["max_awake_sessions"] = limit
        registry.save(self.reg)

    def test_wake_feature_under_dormant_division_counts_toward_cap(self):
        self.dormant_build(limit=1)  # the active checkout feature alone fills the cap
        code, _, err = self.orche("wake", "feat-acme-shop-search")
        self.assertEqual(code, 3)
        self.assertIn("awake limit reached (1/1)", err)
        self.assertEqual(self.calls, [])

    def test_wake_feature_under_dormant_division_warns_and_proceeds(self):
        self.dormant_build()
        code, out, err = self.orche("wake", "feat-acme-shop-search")
        self.assertEqual((code, out), (0, "feat-acme-shop-search active\n"))
        self.assertEqual(err, "orche: warning: parent division build is dormant\n"
                              "orche: no transcript named feat-acme-shop-search; the pane starts a fresh session\n")
        self.assertEqual(registry.awake_sessions(registry.load()),
                         ["feat-acme-shop-checkout", "feat-acme-shop-search"])

    def test_unknown_unit(self):
        self.assertEqual(self.orche("sleep", "div-acme-shop-gtm")[0], 2)
        code, _, err = self.orche("wake", "nonsense")
        self.assertEqual(code, 2)
        self.assertIn("feat-<proj>-<feature> or main-<proj>)", err)


class ProjectPaneTest(CoreCase):
    """`orche wake main-<proj>` opens the project pane or switches to it."""
    WT = "id:repo-acme::/srv/orca/acme-shop"
    ENV = f"PATH={support.ROOT / 'bin'}:$PATH "

    def setUp(self):
        super().setUp()
        support.no_staff(self)

    def calls_of(self, sub):
        return [c for c in self.calls if c[1:3] == ["terminal", sub]]

    def test_wake_main_opens_a_pane_when_none_is_open(self):
        events = len(registry.load()["events"])
        self.assertEqual(self.orche("wake", "main-acme-shop"), (0, "main-acme-shop pane opened\n", "orche: no transcript named main-acme-shop; the pane starts a fresh session\n"))
        self.assertEqual([(p["from"], p["urgent"], p["summary"]) for _f, p in inbox.pending("main-acme-shop")],
                         [("orche", True, hr.panes.RESUMED)])      # Main says where things stand once idle
        self.assertEqual(self.calls_of("create"), [
            ["orca", "terminal", "create", "--worktree", self.WT, "--title", "main-acme-shop", "--command",
             f"{self.ENV}ORCHE_SESSION=main-acme-shop CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 claude --permission-mode bypassPermissions "
             "--model claude-opus-5-5 --effort xhigh --name main-acme-shop", "--json"]])
        self.assertEqual(self.calls_of("switch"), [])
        self.assertEqual(len(registry.load()["events"]), events)
        self.assertIn("--permission-mode bypassPermissions --model claude-opus-5-5 --effort xhigh --name main-acme-shop",
                      " ".join(self.calls_of("create")[0]))   # Opus 5.5 at xhigh: settings' effortLevel does not reach it

    def test_wake_main_switches_to_an_open_pane(self):
        self.terminals = [{"handle": "t-main", "title": "✳ main-acme-shop"}]
        self.assertEqual(self.orche("wake", "main-acme-shop"), (0, "main-acme-shop pane switched to\n", ""))
        self.assertEqual(self.calls_of("create"), [])
        self.assertEqual(self.calls_of("switch"), [["orca", "terminal", "switch", "--terminal", "t-main", "--json"]])

    def test_wake_liaison_is_an_unknown_unit(self):
        """The Liaison has no pane any more."""
        code, out, err = self.orche("wake", "liaison-acme-shop")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("unknown unit: liaison-acme-shop", err)
        self.assertEqual(self.calls_of("create") + self.calls_of("switch"), [])

    def test_wake_main_dry_run_prints_create_argv_or_switch(self):
        code, out, err = self.orche("--dry-run", "wake", "main-acme-shop")
        self.assertEqual((code, out), (0, "would open main-acme-shop pane (dry-run)\n"))
        self.assertEqual(err, "orche: no transcript named main-acme-shop; the pane starts a fresh session\n" f"[dry-run] orca terminal create --worktree {self.WT} --title main-acme-shop --command "
                              f"{self.ENV}ORCHE_SESSION=main-acme-shop CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 claude --permission-mode bypassPermissions "
                              "--model claude-opus-5-5 --effort xhigh --name main-acme-shop --json\n")
        self.terminals = [{"handle": "t-main", "title": "main-acme-shop"}]
        self.assertEqual(self.orche("--dry-run", "wake", "main-acme-shop"), (0, "would switch to main-acme-shop\n", ""))
        self.assertEqual({c[2] for c in self.calls}, {"list", "read"})   # read-only: the pane verified (0.7.2)

    def test_wake_main_dry_run_json_carries_the_create_argv(self):
        code, out, _ = self.orche("--json", "--dry-run", "wake", "main-acme-shop")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {
            "session": "main-acme-shop", "pane": "opened", "dry_run": True,
            "argv": ["orca", "terminal", "create", "--worktree", self.WT, "--title", "main-acme-shop", "--command",
                     f"{self.ENV}ORCHE_SESSION=main-acme-shop CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 claude --permission-mode bypassPermissions "
                     "--model claude-opus-5-5 --effort xhigh --name main-acme-shop", "--json"]})

    def test_wake_main_ignores_awake_limit_and_stage(self):
        self.reg["limits"]["max_awake_sessions"] = 0
        self.reg["projects"]["acme-shop"]["stage"] = "building"
        registry.save(self.reg)
        self.assertEqual(self.orche("wake", "main-acme-shop")[0], 0)
        self.assertEqual(len(self.calls_of("create")), 1)

    def _orca_fails_on(self, sub, message):
        def runner(argv, *, timeout, input, env=None):
            if argv[1:3] == ["terminal", sub]:
                self.calls.append(argv)
                return shell.Result(1, json.dumps({"ok": False, "error": {"message": message}}), "", argv)
            return CoreCase.fake_runner(self, argv, timeout=timeout, input=input)
        shell.RUNNER = runner

    def test_wake_main_reports_a_failed_terminal_list(self):
        self._orca_fails_on("list", "list broke")
        self.assertEqual(self.orche("wake", "main-acme-shop"),
                         (1, "", "orche: could not open or switch to main-acme-shop: orca_error: list broke\n"))
        self.assertEqual(self.calls_of("create") + self.calls_of("switch"), [])

    def test_wake_main_reports_a_failed_terminal_create(self):
        self._orca_fails_on("create", "create broke")
        self.assertEqual(self.orche("wake", "main-acme-shop"),
                         (1, "", "orche: no transcript named main-acme-shop; the pane starts a fresh session\n"
                                 "orche: could not open or switch to main-acme-shop: orca_error: create broke\n"))
        self.assertEqual(inbox.pending("main-acme-shop"), [])        # no pane, no resumed note
        self.assertEqual(len(self.calls_of("create")), 1)

    def test_wake_main_reports_a_failed_terminal_switch(self):
        self.terminals = [{"handle": "t-main", "title": "main-acme-shop"}]
        self._orca_fails_on("switch", "switch broke")
        self.assertEqual(self.orche("wake", "main-acme-shop"),
                         (1, "", "orche: could not open or switch to main-acme-shop: orca_error: switch broke\n"))
        self.assertEqual(self.calls_of("create"), [])

    def test_sleep_main_is_refused(self):
        self.assertEqual(self.orche("sleep", "main-acme-shop"),
                         (1, "", "orche: main-acme-shop is a project pane: close it in Orca\n"))
        self.assertEqual(self.calls, [])


class CardTest(CoreCase):
    def setUp(self):
        super().setUp()
        self.card = self.home / "cards" / "acme-shop.md"
        self.reg["projects"]["acme-shop"]["card"] = str(self.card)
        registry.save(self.reg)

    def test_card_text_and_path(self):
        self.card.parent.mkdir(parents=True)
        self.card.write_text("# Acme Shop\nCheckout-first store.\n")
        self.assertEqual(self.orche("card", "acme")[:2], (0, "# Acme Shop\nCheckout-first store.\n"))
        self.assertEqual(self.orche("card", "acme", "--path")[:2], (0, f"{self.card}\n"))

    def test_card_expands_home_and_missing_is_not_found(self):
        code, out, err = self.orche("card", "docs-site", "--path")
        self.assertEqual(out, str(Path.home() / ".claude/orche/cards/docs-site.md") + "\n")
        self.assertEqual(self.orche("card", "acme")[0], 2)
        self.assertEqual(self.orche("card", "nope")[0], 2)


class PaneCommandTest(support.TempHomeCase):
    """F3: every Orche pane command puts the plugin's bin/ on PATH next to ORCHE_SESSION."""

    def test_pane_command_prefixes_plugin_bin(self):
        from orche.hr import panes
        self.assertEqual(panes.pane_command("feat-acme-x", resume=True),
                         f"PATH={support.ROOT / 'bin'}:$PATH ORCHE_SESSION=feat-acme-x CLAUDE_CODE_PROMPT_CACHE_TTL=1h claude "
                         "--permission-mode bypassPermissions --name feat-acme-x")

    def test_unit_panes_start_with_bypass_permissions(self):
        from orche.hr import panes
        for session in ("div-acme-build", "feat-acme-x"):
            for resume, flag in ((True, "--name"), (False, "--name")):   # no transcript: a fresh named session
                self.assertTrue(panes.pane_command(session, resume=resume).endswith(
                    f" claude --permission-mode bypassPermissions {flag} {session}"))

    def test_plugin_root_is_shell_quoted_and_path_left_unexpanded(self):
        from unittest import mock
        from orche import paths
        from orche.hr import panes
        with mock.patch.object(paths, "PLUGIN_ROOT", Path("/opt/my plugins/orche")):
            env = panes.session_env("main-acme")
        self.assertEqual(env, "PATH='/opt/my plugins/orche/bin':$PATH ORCHE_SESSION=main-acme "
                              "CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 ")

    def test_team_env_follows_the_session_shell_quoted(self):
        from orche.hr import panes
        (self.home / "config.json").write_text(json.dumps({"team": {"env": {"TEAM_LOG": "off now", "X": "1"}}}))
        env = panes.session_env("main-acme")
        self.assertTrue(env.endswith("ORCHE_SESSION=main-acme CLAUDE_CODE_PROMPT_CACHE_TTL=1h CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 TEAM_LOG='off now' X=1 "), env)

    def test_main_and_heads_run_background_work_in_the_foreground(self):
        """c91, c98: Main's pane (`main-<project>`) and a division head's (`div-<project>-<division>`) carry
        CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 after the cache TTL; a feature's does not."""
        from orche.hr import panes
        for session in ("main-acme-shop", "div-acme-shop-build"):
            self.assertTrue(panes.pane_command(session, resume=False).startswith(
                f"PATH={support.ROOT / 'bin'}:$PATH ORCHE_SESSION={session} CLAUDE_CODE_PROMPT_CACHE_TTL=1h "
                "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 claude "), session)
        self.assertNotIn("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", panes.pane_command("feat-acme-shop-checkout", resume=False))

    def test_every_pane_keeps_the_one_hour_prompt_cache(self):
        """c96: Main, a division head and a feature pane all carry CLAUDE_CODE_PROMPT_CACHE_TTL=1h after
        ORCHE_SESSION, so a pane waking after five idle minutes on usage credits reads a warm cache."""
        from orche.hr import panes
        for session in ("main-acme-shop", "div-acme-shop-build", "feat-acme-shop-checkout"):
            self.assertIn(f"ORCHE_SESSION={session} CLAUDE_CODE_PROMPT_CACHE_TTL=1h ",
                          panes.pane_command(session, resume=False), session)

    def test_pane_shell_resolves_orche(self):
        import subprocess
        from orche.hr import panes
        res = subprocess.run(["/bin/sh", "-c", panes.session_env("main-acme")
                              + "sh -c 'command -v orche; echo $ORCHE_SESSION'"],
                             env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=10)
        self.assertEqual(res.stdout.split(), [str(support.ROOT / "bin" / "orche"), "main-acme"])


if __name__ == "__main__":
    unittest.main()
