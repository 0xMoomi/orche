"""`guide.lines`, the "Any time" list of the setup report and of `orche doctor`'s next steps: one line per
feature, off first, then on, then the always-present lines; at most 12 lines, each under 320 characters.
Each line says what the feature is before its state, with real numbers."""
import copy
import os
import re
import subprocess
from pathlib import Path
from unittest import mock

import support
from orche import cmd_init, config, guide, janitor, jevkey, registry, scale

SHAPE = re.compile(r'^- [^:]+: [^.]+\. .+?\. Say "[^;]+"; .+\.$')   # what it is. State. Say ...
ALWAYS_SHAPE = re.compile(r'^- [^:]+: .+?\. Say "[^;]+"; .+\.$')


class GuideTest(support.TempHomeCase):
    def setUp(self):
        super().setUp()
        self.user = self.home / "user"
        self.cfg = copy.deepcopy(config.DEFAULTS)
        self.reg = registry.empty()
        self.codex = None   # shutil.which("codex")

    def lines(self):
        with mock.patch.object(guide.shutil, "which", lambda name: {"codex": self.codex}.get(name)):
            return guide.lines(self.cfg, self.reg)

    def line(self, feature):
        [found] = [ln for ln in self.lines() if ln.startswith(f"- {feature}")]
        return found

    def project(self, key):
        root = self.home / "repos" / key
        root.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        self.reg["projects"][key] = {"path": str(root), "divisions": {}}
        return root

    def check_shape(self, lines):
        self.assertLessEqual(len(lines), guide.MAX_LINES)
        for ln in lines:
            self.assertRegex(ln, ALWAYS_SHAPE if ln in guide.ALWAYS else SHAPE)
            self.assertLess(len(ln), 320, ln)
            self.assertNotRegex(ln, "[\u2013\u2014\uac00-\ud7a3]")

    def test_a_fresh_machine_lists_every_feature_off_first(self):
        lines = self.lines()
        self.check_shape(lines)
        self.assertEqual(lines[0], '- Jev: a small model that sorts incoming requests and checks gates before Main '
                                   'spends tokens. Off. Say "turn on Jev"; Main runs `orche jev setup`.')
        self.assertIn("Codex cross-check: a second AI vendor reviews a pull request when you ask. "
                      "Off: Codex is not installed. ", lines[1])
        self.assertIn("`npm install -g @openai/codex`", lines[1])
        self.assertIn("Background-run token: lets Orche start agents while no Claude window is open. Not set.", lines[2])
        self.assertIn("Janitor: cleans up daily (the heartbeat starts it when the last pass is a day old); retired "
                      "agents' workspaces go, build caches idle 7 days are deleted outright and scratch files idle 7 days "
                      "go to a trash emptied after 30 days. Off.", lines[3])
        self.assertIn("More agents at once: how many workers may run in parallel. Up to 4 at once (default).", lines[4])
        self.assertEqual(len(lines), 10)
        self.assertFalse(any("otification" in ln for ln in lines))
        self.assertEqual(lines[-5:], list(guide.ALWAYS))
        for words in ("set up again", "`orche init --refresh`", "`orche update`", "`orche card <project>`",
                      "`orche metrics`", "`orche doctor`"):
            self.assertIn(words, "\n".join(guide.ALWAYS))

    def test_each_feature_turns_on(self):
        self.cfg["jev"]["enabled"] = True
        jevkey.set_key("k-123")
        on, line = guide.jev_line(self.cfg)
        self.assertTrue(on)
        self.assertIn(". On. ", line)
        self.assertFalse(any(ln.startswith("- Jev") for ln in self.lines()))   # on: the report's Running now
        self.codex = "/usr/local/bin/codex"
        self.assertEqual(self.line("Codex cross-check"),
                         '- Codex cross-check: a second AI vendor reviews a pull request when you ask. On: runs when '
                         'you ask. Say "cross-check PR 12 with Codex"; Main runs `orche review --pr 12 --codex`: Codex and '
                         'Claude read the diff at once and only a defect both name sends it back.')
        jevkey.set_key("t-123", account=jevkey.OAUTH_ACCOUNT)
        self.assertIn(". Set. ", self.line("Background-run token"))
        self.assertIn(". Off. ", self.line("Janitor"))
        janitor.enabled_flag().touch()
        on, line = guide.janitor_line(self.cfg)
        self.assertTrue(on)
        self.assertIn(". On. ", line)
        self.assertFalse(any(ln.startswith("- Janitor") for ln in self.lines()))
        self.cfg["janitor"] = {"trash_days": 14}
        self.assertIn("a trash emptied after 14 days", guide.janitor_line(self.cfg)[1])
        conf, limits = scale.target(self.cfg, "30")
        for key, value in conf.items():
            scale._put(self.cfg, key, value)
        self.reg["limits"].update(limits)
        self.assertIn(". Up to 20 at once (preset 30). ", self.line("More agents"))
        lines = self.lines()
        self.check_shape(lines)
        self.assertTrue(lines[0].startswith("- Codex cross-check"), lines)   # nothing off: the first one on

    def test_jev_enabled_without_a_key_is_off(self):
        self.cfg["jev"]["enabled"] = True
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JEV_API_KEY", None)
            self.assertIn(". Off. ", self.line("Jev"))

    def test_a_project_without_the_queue_gate_gets_a_line(self):
        root = self.project("acme")
        self.assertEqual(self.line("Merge queue for acme"),
                         '- Merge queue for acme: lands approved pull requests by itself after its checks pass. No '
                         'GitHub remote yet: it starts once this project is on GitHub. Say "publish this repository '
                         'to GitHub"; Main runs gh repo create, then `orche init --refresh acme`.')
        self.check_shape(self.lines())
        subprocess.run(["git", "-C", str(root), "remote", "add", "origin", "https://example.invalid/acme.git"],
                       check=True)
        self.assertIn('No base branch found yet, so a person merges each PR. Say "set up the merge queue for acme"; '
                      'Main runs `orche init --refresh acme`', self.line("Merge queue for acme"))
        self.cfg["publish"] = {"base": "main"}
        self.assertEqual(self.line("Merge queue for acme"),
                         '- Merge queue for acme: lands approved pull requests by itself after its checks pass. The '
                         'check script (scripts/verify/ci.sh) could not be pushed to main, so a person merges each PR. '
                         'Say "set up the merge queue for acme"; Main runs `orche init --refresh acme`.')
        self.check_shape(self.lines())

    def test_many_projects_share_one_gate_line_and_the_list_stays_short(self):
        for key in ("a-very-long-project-name-one", "a-very-long-project-name-two", "a-very-long-project-name-3"):
            self.project(key)
        lines = self.lines()
        self.check_shape(lines)
        self.assertEqual(len(lines), 11)
        self.assertIn("- Merge queue: lands approved pull requests by itself after its checks pass. "
                      "a-very-long-project-name-3 and 2 more projects lack the check script", lines[5])

    def test_a_project_filter_keeps_only_its_own_gate_line(self):
        """A project's setup report lists only its own merge-queue line; the doctor lists every one."""
        self.project("acme")
        self.project("other")
        with mock.patch.object(guide.shutil, "which", lambda name: None):
            every = guide.lines(self.cfg, self.reg)
            own = guide.lines(self.cfg, self.reg, "acme")
        self.assertEqual([ln[:22] for ln in every if "Merge queue" in ln],
                         ["- Merge queue for acme", "- Merge queue for othe"])
        self.assertEqual([ln[:22] for ln in own if "Merge queue" in ln], ["- Merge queue for acme"])
        self.assertEqual(guide.gate_lines(self.cfg, self.reg, "nope"), [])

    def test_the_more_agents_line_shows_a_custom_number(self):
        self.cfg["runner"]["max_parallel"] = 7
        self.assertIn(". Up to 7 at once (custom). ", self.line("More agents"))
        self.assertEqual(guide.parallel(self.cfg, self.reg), (7, "custom"))

    def test_running_now_has_the_real_values(self):
        """The setup report's "Running now": heartbeat interval, janitor rule and rules, the project's queue."""
        root = self.project("acme")
        self.cfg["publish"] = {"base": "main"}
        self.cfg["reconcile"] = {"enabled": True, "every_s": 120}
        with mock.patch.object(cmd_init.Path, "home", classmethod(lambda cls: self.user)):
            off = guide.running_lines(self.reg, "acme", root, self.cfg)
            janitor.enabled_flag().touch()
            lines = guide.running_lines(self.reg, "acme", root, self.cfg)
        self.assertEqual(off[1], '- Janitor: off; say "let the janitor clean up" (listed below).')
        self.assertEqual(lines, [
            "- Heartbeat: every 120 s (the reconcile job): wakes Main and the divisions when work waits.",
            "- Janitor: daily (the heartbeat starts it when the last pass is a day old); removes retired units' "
            "workspaces, deletes build caches of units idle for 7 days outright (one graveyard row, no trash) and moves "
            "their scratch files to a trash it empties after 30 days; touches nothing in the repository.",
            "- Merge queue: on when the repository has scripts/verify/ci.sh on main (runs that script on each "
            "approved PR; lands it by itself when that passes); this project: waiting; no check script on main and "
            "no PR.",
            '- Jev: off; say "turn on Jev" (listed below).',
            "- Notifications: Orca shows one when Main finishes a reply; Orche rings Main's tab when a decision still "
            "waits after 30 minutes (Orca shows it when its Terminal Bell notifications are on)."])
        self.cfg["queue"]["land"] = "owner"
        self.assertIn('lands it when you say "merge"', guide.running_lines(self.reg, "acme", root, self.cfg)[2])
        for ln in lines:
            self.assertNotRegex(ln, "[\u2013\u2014]")

    def test_the_agents_line_says_each_divisions_real_state(self):
        """`always on` only for an active division; dormant and paused ones rest (no tab, no cost; their work
        runs as a headless worker, the tab opens on workers or `wake`), an unfinished one is not set up yet,
        a retired one is left out; names only when the states differ."""
        def proj(**statuses):
            return {"divisions": {name: {"status": status} for name, status in statuses.items()}}
        resting = guide.agents_line(proj(rnd="dormant", research="paused", build="dormant"), 4, "default")
        self.assertEqual(resting, f"- Agents: 3 divisions, resting: no tab and no cost until Main hands one work. "
                                  f"{guide.RESTING_HOW} Each unit of work adds one worker while it runs; up to 4 run "
                                  "at once (default).")
        self.assertIn("runs in the background in its workspace, with no tab", guide.RESTING_HOW)
        self.assertNotIn("always on", resting)
        mixed = guide.agents_line(proj(rnd="dormant", build="active", gtm="paused", ops="onboarding",
                                       research="retired"), 8, "preset 20")
        self.assertEqual(mixed, "- Agents: 1 division (build), always on: one Orca tab each; 2 divisions (rnd, gtm), "
                                "resting: no tab and no cost until Main hands one work; 1 division (ops), not set up "
                                f'yet: say "set up again". {guide.RESTING_HOW} Each unit of work adds one worker '
                                "while it runs; up to 8 run at once (preset 20).")
        awake = guide.agents_line(proj(build="active", gtm="active"), 4, "default")
        self.assertTrue(awake.startswith("- Agents: 2 divisions, always on: one Orca tab each. Each unit"), awake)
        for ln in (resting, mixed, awake):
            self.assertNotRegex(ln, "[\u2013\u2014]")

    def test_the_banner_frame_stays_aligned_and_names_this_version(self):
        """The setup report's banner, which Main copies as it is: every framed line equally wide, the logo
        whole, the version line this release's."""
        from orche import __version__
        lines = guide.banner().splitlines()
        framed, prompt = lines[:-1], lines[-1]
        self.assertEqual({len(ln) for ln in framed}, {guide.BANNER_W + 2})
        self.assertEqual((framed[0][0], framed[0][-1], framed[-1][0], framed[-1][-1]), ("\u2554", "\u2557", "\u255a", "\u255d"))
        self.assertTrue(all(ln[0] == ln[-1] == "\u2551" for ln in framed[1:-1]))
        [version] = [ln for ln in framed if "INSTALLER" in ln]
        self.assertEqual(version, f"║   ORCHE INSTALLER  Version {__version__}".ljust(guide.BANNER_W + 1) + "║")
        self.assertIn(" \u2588\u2588\u2588\u2588\u2588\u2588\u2557 \u2588\u2588\u2588\u2588\u2588\u2588\u2557  "
                      "\u2588\u2588\u2588\u2588\u2588\u2588\u2557\u2588\u2588\u2557  \u2588\u2588\u2557"
                      "\u2588\u2588\u2588\u2588\u2588\u2588\u2588\u2557", lines[2])    # the logo's top row
        self.assertEqual(prompt, "C:\\ORCHE> _")
        self.assertNotRegex(guide.banner(), "[\u2013\u2014\uac00-\ud7a3]")

    def test_how_orche_works_names_the_projects_tab_and_divisions(self):
        """The setup report's "How Orche works": Main's tab, the divisions that are not retired, the Build
        line only with Build, the heartbeat's own interval; every Main reply's closing line words."""
        proj = {"main_session": "main-acme", "divisions": {"rnd": {"status": "dormant"}, "build": {"status": "active"},
                                                           "research": {"status": "retired"}}}
        lines = guide.how_lines(proj, "acme", self.cfg)
        self.assertEqual(len(lines), 7)
        self.assertIn("in the main-acme tab, in any language", lines[0])
        self.assertIn("- Divisions are specialists (R&D, Build), each its own Claude session", lines[1])
        self.assertTrue(lines[2].startswith("- Build splits code work among workers"), lines[2])
        self.assertIn("The heartbeat, every 5 minutes, reopens closed tabs", lines[3])
        self.assertIn("RUNNING (what runs now), OWNER (a decision or step for you, with its default) or DONE", lines[5])
        no_build = guide.how_lines({"divisions": {"gtm": {"status": "dormant"}}},
                                   "shop", {**self.cfg, "reconcile": {"every_s": 90}})
        self.assertEqual(len(no_build), 6)
        self.assertIn("in the main-shop tab", no_build[0])
        self.assertIn("(GTM)", no_build[1])
        self.assertFalse(any(ln.startswith("- Build") for ln in no_build))
        self.assertIn("The heartbeat, every 90 s, ", no_build[2])
        for ln in lines + no_build:
            self.assertNotRegex(ln, "[\u2013\u2014]")

    def test_a_folder_that_is_not_a_git_checkout_is_skipped(self):
        root = self.home / "plain"
        root.mkdir()
        self.reg["projects"]["plain"] = {"path": str(root), "divisions": {}}
        self.assertFalse(any("Merge queue" in ln for ln in self.lines()))


if __name__ == "__main__":
    import unittest
    unittest.main()
