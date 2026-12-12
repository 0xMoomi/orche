"""The merge queue (0.9.0 T2): store and library (add, duplicates, --first, approve), and `orche queue`
with its §4.3 refusals against a temp repo (local bare origin) and a fake `gh`."""
import io
import json
import os
import subprocess
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support
from orche import brief, inbox, ledger, procs, queue, registry, roster
from orche.queue import store
from test_ledger import make_registry
from test_registry import load_cli

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
       "-c", "init.defaultBranch=main"]


def git(where, *argv) -> str:
    return subprocess.run([*GIT, "-C", str(where), *argv], check=True, capture_output=True, text=True).stdout.strip()


def entry(pr=7, head="a" * 40, **kw):
    return {"id": queue.entry_id(pr, head), "pr": pr, "head": head, "branch": f"feat/x{pr}", "unit": None,
            "owner_ok": True, "state": "waiting", **kw}


class QueueStoreTest(support.TempHomeCase):
    def test_add_appends_and_logs(self):
        res = queue.add("acme", entry(1), by="div-acme-build")
        self.assertEqual((res["status"], res["position"], res["total"]), ("queued", 1, 1))
        queue.add("acme", entry(2))
        q = store.read("acme")
        self.assertEqual([e["pr"] for e in q["entries"]], [1, 2])
        self.assertEqual([ln["event"] for ln in store.read_log("acme")], ["added", "added"])
        self.assertTrue((self.home / "queue" / "acme" / "queue.json").is_file())

    def test_same_head_is_already_queued(self):
        queue.add("acme", entry(1))
        queue.add("acme", entry(2))
        res = queue.add("acme", entry(2))
        self.assertEqual((res["status"], res["position"]), ("already", 2))
        self.assertEqual(len(store.read("acme")["entries"]), 2)

    def test_new_head_supersedes_old_entry(self):
        queue.add("acme", entry(1))
        res = queue.add("acme", entry(1, head="b" * 40))
        self.assertEqual(res["superseded"]["head"], "a" * 40)
        self.assertEqual([e["id"] for e in store.read("acme")["entries"]], ["pr1-bbbbbbb"])
        dropped = [ln for ln in store.read_log("acme") if ln["event"] == "dropped"]
        self.assertEqual(dropped[0]["reason"], "superseded")

    def test_first_goes_after_testing_entries(self):
        queue.add("acme", entry(1, state="testing"))
        queue.add("acme", entry(2))
        res = queue.add("acme", entry(3), first=True)
        self.assertEqual(res["position"], 2)
        self.assertEqual([e["pr"] for e in store.read("acme")["entries"]], [1, 3, 2])

    def test_next_entry_skips_unapproved(self):
        queue.add("acme", entry(1, owner_ok=False))
        queue.add("acme", entry(2))
        self.assertEqual(queue.next_entry(store.read("acme"))["pr"], 2)

    def test_approve_all_flips_and_logs(self):
        queue.add("acme", entry(1, owner_ok=False))
        queue.add("acme", entry(2, owner_ok=False))
        self.assertEqual(queue.approve("acme", None, by="main-acme"), [1, 2])
        self.assertTrue(all(e["owner_ok"] for e in store.read("acme")["entries"]))
        self.assertTrue(queue.approved_in_log("acme", 1, "main-acme"))
        queue.drop("acme", "#1", by="main-acme")
        self.assertFalse(queue.approved_in_log("acme", 1, "main-acme"))

    def test_bad_event_refused(self):
        with self.assertRaises(ValueError):
            store.log("acme", "exploded")

    def test_pause_resume_summary(self):
        queue.add("acme", entry(1, owner_ok=False))
        queue.pause("acme", by="main-acme", reason="release")
        s = queue.summary("acme")
        self.assertEqual((s["state"], s["waiting"], s["await"]), ("paused", 1, 1))
        queue.resume("acme", by="main-acme")
        self.assertEqual(queue.summary("acme")["state"], "open")

    def test_settings_per_project(self):
        cfg = {"queue": {"land": "auto", "per_project": {"acme": {"land": "owner"}}}}
        self.assertEqual(queue.land_mode(cfg, "acme"), "owner")
        self.assertEqual(queue.land_mode(cfg, "other"), "auto")


class QueueCmdTest(support.TempHomeCase):
    def setUp(self):
        super().setUp()
        self.cli = load_cli()
        spawn = mock.patch.object(procs, "spawn_detached")      # `queue add` starts the integrator (T3)
        self.spawned = spawn.start()
        self.addCleanup(spawn.stop)
        wt = self.home / "wt"
        wt.mkdir()
        origin, acme, feat = wt / "origin.git", wt / "acme", wt / "acme-checkout"
        subprocess.run([*GIT, "init", "-q", "--bare", str(origin)], check=True)
        subprocess.run([*GIT, "init", "-q", "-b", "main", str(acme)], check=True)
        (acme / "README.md").write_text("acme\n")
        git(acme, "add", "-A")
        git(acme, "commit", "-q", "-m", "init")
        git(acme, "remote", "add", "origin", str(origin))
        git(acme, "push", "-q", "-u", "origin", "main")
        git(acme, "remote", "set-head", "origin", "main")
        git(acme, "worktree", "add", "-q", "-b", "feat/checkout", str(feat))
        (feat / "scripts" / "verify").mkdir(parents=True)
        (feat / "scripts" / "verify" / "ci.sh").write_text("#!/bin/sh\nexit 0\n")
        (feat / "scripts" / "verify" / "ci.sh").chmod(0o755)
        (feat / "src").mkdir()
        (feat / "src" / "pay.py").write_text("x = 1\n")
        git(feat, "add", "-A")
        git(feat, "commit", "-q", "-m", "add pay")
        self.feat, self.head = feat, git(feat, "rev-parse", "HEAD")
        make_registry(wt)
        fields = {"TO": "feat-acme-checkout", "GOAL": "Add pay", "SCOPE": "src/**", "CONTEXT": "none",
                  "ACCEPT": "works", "VERIFY": "`scripts/verify/ci.sh`", "TIMEBOX": "20m", "FORBID": "merge",
                  "REPORT": "status", "TIER": "standard"}
        target = roster.Roster(registry.load()).member("feat-acme-checkout")
        self.unit = brief.write(brief.Block("brief", fields), target, "div-acme-build", "1. x", timeout=0).unit
        self.gh = self.home / "fakegh"
        self.spec({"prs": [self.pr()]})
        os.environ["ORCHE_SESSION"] = "div-acme-build"

    def pr(self, **kw):
        return {"number": 12, "headRefName": "feat/checkout", "baseRefName": "main", "headRefOid": self.head,
                "isDraft": False, "state": "OPEN", **kw}

    def spec(self, spec):
        support.fake_gh(self.gh, spec)

    def ready(self, ledger_row=True, review="pass", note="", model="gpt-5.5"):
        if ledger_row:
            ledger.append("acme", ledger.make_row("12", self.head, "unit-test-verified", "logs/v.txt",
                                                  "div-acme-build", producer="feat-acme-checkout"))
        if review:
            ledger.record_review("acme", "pre", "12", self.head, review, "review/x.md", "codex-review", model,
                                 writer="feat-acme-checkout", note=note)

    def orche(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = self.cli.main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def owner(self, wake=False):
        cfg = {**support.NO_WAKE, "queue": {"land": "owner"}}
        if wake:
            cfg["inbox"] = {**cfg["inbox"], "wake": True}
        (self.home / "config.json").write_text(json.dumps(cfg))

    def queued(self):
        return store.read("acme")["entries"]

    # ---- refusals (§4.3) -----------------------------------------------------------------

    def test_feature_session_cannot_add(self):
        self.ready()
        os.environ["ORCHE_SESSION"] = "feat-acme-checkout"
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("only Build, Main or the unit's head may queue", err)

    def heads(self):
        """T2: checkout moves under a Design division; a GTM division heads nobody here."""
        from test_buildreview import add_design
        reg = registry.load()
        add_design(reg, self.home / "wt", gtm=True)
        divs = reg["projects"]["acme"]["divisions"]
        divs["design"]["features"] += divs["build"].pop("features")
        registry.save(reg)

    def test_the_units_head_may_queue_another_head_may_not(self):
        self.ready()
        self.heads()
        os.environ["ORCHE_SESSION"] = "div-acme-gtm"
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("only Build, Main or the unit's head may queue", err)
        self.assertFalse(self.queued() if (self.home / "queue").exists() else [])
        os.environ["ORCHE_SESSION"] = "div-acme-design"
        code, out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertIn("queued PR #12", out)
        self.assertEqual(self.queued()[0]["writer"], "feat-acme-checkout")

    def test_unknown_unit(self):
        code, _, err = self.orche("queue", "add", "acme-nope-20261024-1")
        self.assertEqual(code, 2)
        self.assertIn("unknown unit 'acme-nope-20261024-1'", err)

    def test_no_open_pr(self):
        self.ready()
        self.spec({"prs": []})
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("no open PR for feat/checkout", err)

    def test_pr_head_differs(self):
        self.ready()
        self.spec({"prs": [self.pr(headRefOid="d" * 40)]})
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn(f"PR #12's head is ddddddd, the worktree's is {self.head[:7]}: report done again to publish", err)

    def test_gh_failure_blocks(self):
        self.ready()
        self.spec({"prs": [], "fail": "gh: not logged in"})
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)

    def test_no_ledger_row(self):
        self.ready(ledger_row=False)
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn(f"no ledger row for {self.head[:7]}", err)

    def test_a_row_for_a_commit_with_the_same_tree_admits(self):
        """R-LEDGER-1: an empty commit on top of the verified one keeps its row; a new tree does not."""
        self.ready(review=None)
        git(self.feat, "commit", "-q", "--allow-empty", "-m", "nothing")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        (self.feat / "src" / "pay.py").write_text("x = 2\n")
        git(self.feat, "commit", "-q", "-am", "new tree")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn(f"no ledger row for {self.head[:7]}", err)

    def test_no_pre_review_admits(self):
        """A cross-check runs only on request; without its row the PR is admitted."""
        self.ready(review=None)
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.queued()), 1)

    def test_a_requested_review_that_returned_it_refuses_under_the_cap(self):
        self.ready(review="return")
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn(f"pre-review of {self.head[:7]} returned it (round 1 of 2): fix and review again", err)
        code, _, err = self.orche("queue", "add", self.unit, "--accept", "rebutted")
        self.assertEqual(code, 3)                                  # under the cap --accept does not help

    def test_held_review_needs_accept(self):
        self.ready(review="held")
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn('--accept "<why>"', err)
        code, _, _ = self.orche("queue", "add", self.unit, "--accept", "reviewer down")
        self.assertEqual(code, 0)
        self.assertEqual(self.queued()[0]["accept"], "reviewer down")

    def test_no_gate(self):
        git(self.feat, "rm", "-q", "scripts/verify/ci.sh")
        git(self.feat, "commit", "-q", "-m", "drop gate")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        self.ready()
        # the VERIFY names scripts/verify/ci.sh, which is gone too
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("no gate: this repository has no executable scripts/verify/ci.sh on the tested commit (orche init "
                      "opens a pull request that adds one) and the brief's VERIFY names no script tracked in that "
                      "commit\n", err)

    def test_skip_ci_on_code(self):
        (self.feat / "src" / "pay.py").write_text("x = 2\n")
        git(self.feat, "commit", "-q", "-am", "tweak [skip ci]")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        self.ready()
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn(f"head {self.head[:7]} carries [skip ci] on a code change (STANDING 4 reads the head commit's message only): add a commit without it on top", err)

    def test_skip_ci_is_read_on_the_head_commit_only(self):
        """STANDING 4 reads the head's message only (GitHub skips a PR's CI on its head; the squash message is
        Orche's): a [skip ci] code commit below the head is admitted, and so is a docs-only head that carries it."""
        (self.feat / "src" / "pay.py").write_text("x = 2\n")
        git(self.feat, "commit", "-q", "-am", "tweak [skip ci]")
        (self.feat / "docs").mkdir(exist_ok=True)
        (self.feat / "docs" / "notes.md").write_text("notes\n")
        git(self.feat, "add", "docs/notes.md")
        git(self.feat, "commit", "-q", "-m", "notes")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        self.ready()
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        from orche.queue import facts
        base = git(self.feat, "merge-base", "main", "HEAD")
        self.assertEqual(facts.skip_ci(self.feat, base, self.head, queue.DOCS_PATHS), "")
        (self.feat / "docs" / "notes.md").write_text("more notes\n")
        git(self.feat, "commit", "-q", "-am", "notes [skip ci]")
        head = git(self.feat, "rev-parse", "HEAD")
        self.assertEqual(facts.skip_ci(self.feat, head + "~1", head, queue.DOCS_PATHS), "docs")
        self.assertEqual(facts.skip_ci(self.feat, base, head, queue.DOCS_PATHS), "code")

    # ---- success, duplicates, dry run ----------------------------------------------------

    def test_add_queues_pinned_to_head(self):
        self.ready()
        code, out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertIn(f"queued PR #12 (feat/checkout @ {self.head[:7]}) — position 1 of 1", out)
        e = self.queued()[0]
        self.assertEqual((e["id"], e["head"], e["writer"], e["parent"], e["owner_ok"]),
                         (f"pr12-{self.head[:7]}", self.head, "feat-acme-checkout", "", True))   # parent: the brief's `parent:` unit (none here)
        code, out, _ = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0)
        self.assertIn("already queued, position 1", out)
        code, out, _ = self.orche("queue", "acme")
        self.assertIn("queue acme: 1 waiting", out)

    def test_the_panes_add_is_its_head_review_and_records_the_surface(self):
        """R-REVIEW-12: `--surface user` reaches the entry and the pane's head review record (a build pass row)."""
        from orche.review import build
        self.ready()
        code, _out, err = self.orche("queue", "add", self.unit, "--surface", "user")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.queued()[0]["surface"], "user")
        self.assertEqual(build.record("acme", 12, self.head), {"surface": "user"})
        row = ledger.review_for("acme", 12, self.head, "build")
        self.assertEqual((row["verdict"], row["reviewer"], row["writer"]),
                         ("pass", "div-acme-build (pane)", "feat-acme-checkout"))

    def test_without_the_flag_the_head_reviews_surface_stands_else_internal(self):
        from orche.review import build
        self.ready()
        path = build.record_path("acme", 12, self.head)
        path.parent.mkdir(parents=True)
        path.write_text("# head review · PR #12\n\nverdict: return\nsurface: user\n")
        code, _out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.queued()[0]["surface"], "user")
        path.unlink()
        build.record_path("acme", 12, self.head, "pane").unlink()
        store.queue_path("acme").unlink()
        code, _out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.queued()[0]["surface"], "internal")

    def commit(self, files):
        """A commit of `files` on the unit's branch, the PR's head moved to it."""
        for rel, text in files.items():
            (self.feat / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.feat / rel).write_text(text)
        git(self.feat, "add", "-A")
        git(self.feat, "commit", "-q", "-m", "work")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})

    def test_a_deep_change_needs_its_fact_and_a_test_that_proves_it(self):
        """R-REVIEW-14: a high-risk path needs no pre-review (only on request), but the one fact it is safe
        because of and a test in the PR; then the pane's record keeps the fact."""
        from orche.review import build
        self.commit({"src/payments/charge.py": "def charge(order): pass\n"})
        self.ready(review=None)
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("high risk (src/payments/charge.py): name the one fact it is safe because of "
                      '(--safe-because "<fact>")', err)
        fact = "a retry reuses the order's charge id"
        code, _, err = self.orche("queue", "add", self.unit, "--safe-because", fact)
        self.assertEqual(code, 3)
        self.assertIn(f"RETURN it: add a test that proves: {fact}", err)
        self.assertFalse(self.queued() if (self.home / "queue" / "acme" / "queue.json").exists() else [])
        self.commit({"tests/test_charge.py": "def test_a_retry_charges_once(): pass\n"})
        self.ready(review=None)
        code, _, err = self.orche("queue", "add", self.unit, "--safe-because", fact)
        self.assertEqual(code, 0, err)
        self.assertEqual(build.record("acme", 12, self.head), {"surface": "internal", "safe_because": fact})

    def test_a_named_fact_needs_its_test_on_any_change(self):
        from orche import review
        self.ready()
        code, _, err = self.orche("queue", "add", self.unit, "--safe-because", "pay() is pure")
        self.assertEqual(code, 3)
        self.assertIn("add a test that proves: pay() is pure", err)
        self.assertTrue(all(review.proves([(p, 1, 0)]) for p in ("tests/a.py", "web/__tests__/a.js", "a.test.ts",
                                                                  "pkg/a_test.go", "a.spec.ts")))
        self.assertFalse(any(review.proves([(p, a, 0)]) for p, a in (("src/a.py", 3), ("tests/a.py", 0),
                                                                      ("src/testing.py", 2))))

    def test_dry_run_prints_facts_writes_nothing(self):
        self.ready()
        code, out, err = self.orche("--dry-run", "queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(out.strip().splitlines()), 6, out)
        self.assertFalse((self.home / "queue").exists())

    def test_add_by_pr_number_from_main(self):
        self.ready()
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, out, err = self.orche("queue", "add", "--pr", "12", "--project", "acme")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.queued()[0]["pr"], self.queued()[0]["unit"]), (12, None))

    def test_add_by_pr_number_with_its_unit_carries_the_unit(self):
        """`--pr N --unit U`: a hand-opened PR linked to its unit; the entry carries the unit, its parent, rev and
        VERIFY, so the unit's lineage lands with it."""
        self.ready()
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, _, err = self.orche("queue", "add", "--pr", "12", "--project", "acme", "--unit", self.unit)
        self.assertEqual(code, 0, err)
        e = self.queued()[0]
        self.assertEqual((e["pr"], e["unit"], e["parent"], e["rev"], e["verify"], e["writer"]),
                         (12, self.unit, "", 1, ["scripts/verify/ci.sh"], ""))

    def test_add_by_pr_with_an_unknown_or_foreign_unit_is_refused(self):
        self.ready()
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, _, err = self.orche("queue", "add", "--pr", "12", "--project", "acme", "--unit", "acme-none-20261018-1")
        self.assertEqual(code, 2)
        self.assertIn("unknown unit 'acme-none-20261018-1'", err)
        reg = registry.load()
        reg["projects"]["demo"] = {**reg["projects"]["acme"], "repo_id": "repo-demo", "aliases": [],
                                   "main_session": "main-demo", "divisions": {}}
        registry.save(reg)
        code, _, err = self.orche("queue", "add", "--pr", "12", "--project", "demo", "--unit", self.unit)
        self.assertEqual(code, 1)
        self.assertIn(f"unit {self.unit} belongs to acme, not demo", err)
        code, _, err = self.orche("queue", "add", self.unit, "--unit", self.unit)
        self.assertEqual(code, 1)
        self.assertIn("--unit goes with --pr", err)
        self.assertFalse((self.home / "queue").exists())

    def test_add_by_pr_number_fetches_a_head_only_origin_has(self):
        wt = self.home / "wt"
        other = wt / "elsewhere"
        git(wt, "clone", "-q", str(wt / "origin.git"), str(other))
        (other / "scripts" / "verify").mkdir(parents=True)
        (other / "scripts" / "verify" / "ci.sh").write_text("#!/bin/sh\nexit 0\n")
        (other / "scripts" / "verify" / "ci.sh").chmod(0o755)
        (other / "src.py").write_text("y = 2\n")
        git(other, "add", "-A")
        git(other, "commit", "-q", "-m", "remote work [skip ci]")
        git(other, "push", "-q", "origin", "HEAD:refs/heads/feat/remote")
        head = git(other, "rev-parse", "HEAD")
        missing = subprocess.run(["git", "-C", str(wt / "acme"), "cat-file", "-e", head], capture_output=True)
        self.assertNotEqual(missing.returncode, 0)                       # not in the main checkout
        remote = {"number": 13, "headRefName": "feat/remote", "baseRefName": "main", "headRefOid": head,
                  "isDraft": False, "state": "OPEN"}
        self.spec({"prs": [self.pr(), remote, {**remote, "number": 14, "headRefOid": "c" * 40}]})
        ledger.append("acme", ledger.make_row("13", head, "unit-test-verified", "logs/v.txt", "div-acme-build",
                                              producer="feat-acme-checkout"))
        ledger.record_review("acme", "pre", "13", head, "pass", "review/x.md", "codex-review", "gpt-5.5",
                             writer="feat-acme-checkout")
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, out, err = self.orche("queue", "add", "--pr", "13", "--project", "acme")
        self.assertNotEqual(code, 0)                                     # read from the fetched head: [skip ci]
        self.assertIn(f"head {head[:7]} carries [skip ci] on a code change", err)
        code, out, err = self.orche("queue", "add", "--pr", "13", "--project", "acme", "--accept", "smoke")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.queued()[0]["head"], head)
        code, out, err = self.orche("queue", "add", "--pr", "14", "--project", "acme")
        self.assertNotEqual(code, 0)
        self.assertIn("cannot fetch PR #14's head ccccccc from origin: ", err)
        self.assertEqual(len(self.queued()), 1)

    def test_status_names_the_lost_threshold_of_a_testing_entry(self):
        queue.add("acme", entry(pr=7), by="div-acme-build")
        queue.mark("acme", "#7", state="testing", test={"pid": 1})
        code, out, err = self.orche("queue", "acme")
        self.assertEqual(code, 0, err)
        self.assertIn("PR #7 x7 aaaaaaa — testing (lost after 3600s)", out)
        queue.mark("acme", "#7", test={"pid": 1, "landed": {"method": "merge"}})
        self.assertIn("merged on GitHub, its proof pending", self.orche("queue", "acme")[1])

    # ---- land: owner ---------------------------------------------------------------------

    def test_owner_add_asks_main_once(self):
        self.owner(wake=True)
        self.ready()
        with mock.patch.object(procs, "spawn_detached") as spawn:
            code, out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertIn("waits for the owner's word", out)
        self.assertFalse(self.queued()[0]["owner_ok"])
        asks = [p for _, p in inbox.pending("main-acme") if p.get("status") == "question"]
        self.assertEqual(len(asks), 1)
        self.assertIn("orche queue approve acme #12", asks[0]["summary"])
        self.assertEqual(spawn.call_count, 1)
        self.assertIn("main-acme", spawn.call_args[0][0])

    def team(self):
        reg = registry.load()
        reg["projects"]["acme"]["team"] = "team-os@acme"
        registry.save(reg)

    def test_a_team_project_lands_on_the_owners_word_whatever_the_config(self):
        self.team()
        self.assertEqual(queue.land_mode({"queue": {"land": "auto"}}, "acme"), "owner")
        self.assertEqual(queue.release("acme", {"queue": {"land": "auto"}}), [])

    def test_in_a_team_project_only_main_queues(self):
        self.team()
        self.ready()
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn('acme is a team repository: only Main queues, on the owner\'s word ("push', err)
        self.assertFalse(support.gh_calls(self.gh) and [c for c in support.gh_calls(self.gh)
                                                        if c["argv"][:2] == ["pr", "create"]])

    def test_the_owners_push_publishes_first_then_admits(self):
        """R-TEAM-2: `orche queue add <unit>` from Main pushes the branch, opens the PR, starts the head review,
        then admits; the entry waits for "merge"; a second add with the PR open at HEAD publishes nothing."""
        from orche.review import build as review_build
        self.team()
        self.ready(review=None)
        self.spec({"prs": []})
        os.environ["ORCHE_SESSION"] = "main-acme"
        with mock.patch.object(review_build, "after_publish", return_value=False) as after:
            code, out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        after.assert_called_once_with("acme", 1, self.unit)
        self.assertIn(f"queued PR #1 (feat/checkout @ {self.head[:7]})", out)
        self.assertIn("waits for the owner's word", out)
        self.assertEqual(git(self.home / "wt" / "origin.git", "rev-parse", "refs/heads/feat/checkout"), self.head)
        creates = [c for c in support.gh_calls(self.gh) if c["argv"][:2] == ["pr", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual([(e["pr"], e["owner_ok"]) for e in self.queued()], [(1, False)])
        with mock.patch.object(review_build, "after_publish") as after:
            code, out, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        after.assert_not_called()
        self.assertIn("already queued", out)
        self.assertEqual(len([c for c in support.gh_calls(self.gh) if c["argv"][:2] == ["pr", "create"]]), 1)

    def test_a_team_publish_gap_exits_3_with_its_text(self):
        self.team()
        self.ready()
        self.spec({"prs": [], "fail": {"pr create": "pull request create failed: GraphQL: something broke"}})
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 3)
        self.assertIn("orche: gh pr create: pull request create failed: GraphQL: something broke", err)
        self.assertEqual(self.queued() if (self.home / "queue").exists() else [], [])

    def test_owner_approve_from_build_refused(self):
        self.owner()
        self.ready()
        self.orche("queue", "add", self.unit)
        code, _, err = self.orche("queue", "approve", "acme", "#12")
        self.assertEqual(code, 3)
        self.assertIn("only Main approves landing in a land: owner project; report it to Main", err)

    def test_owner_approve_all_then_readd_keeps_it(self):
        self.owner()
        self.ready()
        self.orche("queue", "add", self.unit)
        os.environ["ORCHE_SESSION"] = "main-acme"
        code, out, err = self.orche("queue", "approve", "acme", "--all")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.queued()[0]["owner_ok"])
        self.assertIn("approved", [ln["event"] for ln in store.read_log("acme")])
        # a new head re-adds the PR: the approval stands
        (self.feat / "src" / "pay.py").write_text("x = 3\n")
        git(self.feat, "commit", "-q", "-am", "fix")
        self.head = git(self.feat, "rev-parse", "HEAD")
        self.spec({"prs": [self.pr()]})
        self.ready()
        os.environ["ORCHE_SESSION"] = "div-acme-build"
        code, _, err = self.orche("queue", "add", self.unit)
        self.assertEqual(code, 0, err)
        self.assertEqual([(e["head"], e["owner_ok"]) for e in self.queued()], [(self.head, True)])

    def test_drop_and_pause(self):
        self.ready()
        self.orche("queue", "add", self.unit)
        code, _, _ = self.orche("queue", "pause", "acme", "--reason", "release")
        self.assertEqual(code, 0)
        code, out, _ = self.orche("queue", "drop", "acme", "#12")
        self.assertEqual(code, 0)
        self.assertEqual(self.queued(), [])
        code, _, _ = self.orche("queue", "drop", "acme", "#12")
        self.assertEqual(code, 2)

    def test_add_by_pr_reads_publish_base_never_a_guess(self):
        """One base resolver — publish.base, else origin/HEAD, else a refusal with the OWNER step."""
        self.ready()
        os.environ["ORCHE_SESSION"] = "main-acme"
        git(self.home / "wt" / "acme", "remote", "set-head", "origin", "-d")
        code, _, err = self.orche("queue", "add", "--pr", "12", "--project", "acme")
        self.assertEqual(code, 3)
        self.assertIn("no base branch: publish.base is unset and origin/HEAD is not set", err)
        self.assertIn("OWNER: git -C", err)
        (self.home / "config.json").write_text(json.dumps({**support.NO_WAKE, "publish": {"base": "main"}}))
        code, _, err = self.orche("queue", "add", "--pr", "12", "--project", "acme")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.queued()[0]["pr"], 12)

    def test_a_closed_queue_names_its_reason_and_what_reopens_it(self):
        """--first reopens only main-red; a proof closure needs orche queue resume."""
        from orche import cmd_status, project, util
        from orche.install import doctor
        for reason, step in (("proof", "check it, then orche queue resume acme"),
                             ("main-red", "queue the fix with --first")):
            q = store.empty("acme")
            q["closed"] = {"at": "2026-10-25T00:00:00Z", "reason": reason, "main": "d" * 40}
            store.queue_path("acme").parent.mkdir(parents=True, exist_ok=True)
            util.write_json(store.queue_path("acme"), q)
            _code, out, _ = self.orche("queue", "acme")
            [(_level, _name, detail)] = doctor.queue_rows(registry.load())
            [line] = cmd_status._queue_lines({"project": "acme", "queue": project.queue_of("acme")})
            for text in (out, detail, line):
                self.assertIn(f"{reason} — ", text)
                self.assertIn(step, text)
        self.assertNotIn("--first", queue.closed_text("acme", {"reason": "proof", "main": "d" * 40}))


class ScopeFactsTest(support.TempHomeCase):
    """K2: tests and lockfiles move with the code they cover: in SCOPE by rule, counted on the facts' scope line."""

    def test_tests_and_lockfiles_count_as_in_scope(self):
        from orche.queue import facts
        repo = self.home / "repo"
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args], check=True,
                                  capture_output=True, text=True, env=env).stdout.strip()
        repo.mkdir()
        git("init", "-q")
        (repo / "README").write_text("x\n")
        git("add", ".")
        git("commit", "-q", "-m", "init")
        base = git("rev-parse", "HEAD")
        for rel in ("src/cart.py", "tests/test_cart.py", "web/cart.test.ts", "package-lock.json", "api/go.sum"):
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text("y\n")
        git("add", ".")
        git("commit", "-q", "-m", "cart")
        head = git("rev-parse", "HEAD")
        f = facts.gather(str(repo), project="acme", pr=5, head=head, base=base, scope="`src/**`")
        self.assertEqual((f["scope_outside"], f["scope_moved"]), ([], 4))
        self.assertIn("scope: ok (+4 tests/locks)", facts.lines(f))
        (repo / "docs").mkdir()
        (repo / "docs" / "cart.md").write_text("z\n")
        git("add", ".")
        git("commit", "-q", "-m", "docs")
        f = facts.gather(str(repo), project="acme", pr=5, head=git("rev-parse", "HEAD"), base=base, scope="`src/**`")
        self.assertIn("scope: outside docs/cart.md", facts.lines(f))
        self.assertIn("skip-ci: none", facts.lines(f))
        (repo / "src" / "cart.py").write_text("z\n")
        git("commit", "-q", "-am", "cart [skip ci]")              # the facts' skip-ci line reads the head only
        head = git("rev-parse", "HEAD")
        f = facts.gather(str(repo), project="acme", pr=5, head=head, base=base, docs_paths=("docs/**",))
        self.assertEqual(f["skip_ci"], [head[:7]])
        self.assertIn(f"skip-ci: head {head[:7]} on a code change", facts.lines(f))

    def test_queue_add_takes_the_reports_safe_line(self):
        from types import SimpleNamespace
        from orche import cmd_queue
        folder = self.home / "unit"
        folder.mkdir()
        b = SimpleNamespace(folder=folder)
        self.assertEqual(cmd_queue.safe_line(b), "")
        (folder / "REPORT.md").write_text("STATUS: done\nSAFE: amounts stay integers in cents\nPR: #5\n")
        self.assertEqual(cmd_queue.safe_line(b), "amounts stay integers in cents")
        self.assertEqual(cmd_queue.safe_line(None), "")
