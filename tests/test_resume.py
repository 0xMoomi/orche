"""A unit goes on instead of starting over (runs/resume.py): every later run of a unit resumes the conversation its
last Claude run kept, and a run whose time is over saves its work and says what is left.

The fake `claude` answers call n with answer.<n> after running do.<n>, sleeps sleep.<n> seconds, and keeps each
conversation's file under $CLAUDE_CONFIG_DIR/projects as Claude Code does (`sid-<n>`). Its lookup is Claude Code's too:
`--resume <file>` opens that file from anywhere, `--resume <id>` finds only what lies under its own config folder.
"""
import json
import os
import re
import subprocess
import time
from unittest import mock

import support
import test_runner
from orche import brief, registry, roster, runs, units, util
from orche.runs import history
from orche.runs import job as runner
from orche.runs import progress, resume
from test_runner import COMMIT, REAL_POPEN, ROW, RunnerCase

TALK = r'''d="{d}"; mkdir -p "$d/calls"
n=$(ls "$d/calls"/*.argv 2>/dev/null | wc -l | tr -d " ")
cp "$d/argv.txt" "$d/calls/$n.argv"; cp "$d/stdin.txt" "$d/calls/$n.stdin"
r=$(sed -n '/^--resume$/{{n;p;}}' "$d/argv.txt"); P="$CLAUDE_CONFIG_DIR/projects"; mkdir -p "$P/-w"
rm -f "$d/reply.json" "$d/exit" "$d/sleep"
case "$r" in
  "") sid="sid-$n"; f="$P/-w/$sid.jsonl"; touch "$f";;
  *.jsonl) sid=$(basename "$r" .jsonl); f="$r";;
  *) sid="$r"; f=$(ls "$P"/*/"$r.jsonl" 2>/dev/null | head -1);;
esac
if [ ! -f "$f" ]; then echo "No conversation found with session ID: $sid" >&2; echo 1 > "$d/exit"; exit 0; fi
if [ ! -f "$d/mute.$n" ]; then
  echo '{{"type":"system","subtype":"init","session_id":"'$sid'"}}'
  echo '{{"type":"assistant","message":{{"id":"m'$n'","model":"claude-opus-5-6","usage":{{"input_tokens":100000,"output_tokens":10000}},"content":[]}}}}'
fi
if [ -f "$d/do.$n" ]; then sh "$d/do.$n"; fi
if [ -f "$d/answer.$n" ]; then cp "$d/answer.$n" "$d/reply.json"; fi
if [ -f "$d/code.$n" ]; then cp "$d/code.$n" "$d/exit"; fi
if [ -f "$d/sleep.$n" ]; then cp "$d/sleep.$n" "$d/sleep"; fi
'''
TOOL_CALL = """echo '{"type":"assistant","message":{"id":"t1","model":"claude-opus-5-6","content":[
{"type":"tool_use","id":"u1","name":"Bash","input":{"command":"ls"}}]}}' | tr -d '\\n'; echo
"""
REFUSED = "API Error: Opus 5.6 can't help with this. Start a new session to continue."


class ResumeCase(RunnerCase):
    relay = test_runner.RelayRunnerTest.relay

    def setUp(self):
        super().setUp()
        self.spawned, self.deliverers = [], []
        self.action(TALK.format(d=self.fake))

    def answer(self, n, result, cost, **kw):
        """The result event of call `n`: Claude Code's `total_cost_usd` is the whole conversation's."""
        (self.fake / f"answer.{n}").write_text(json.dumps({
            "type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "result": result,
            "total_cost_usd": cost, "stop_reason": "end_turn", "session_id": f"sid-{n}",
            "usage": {"input_tokens": 100000, "output_tokens": 10000}, **kw}))

    def does(self, n, script):
        (self.fake / f"do.{n}").write_text(script)

    def sleeps(self, n, seconds=30):
        (self.fake / f"sleep.{n}").write_text(str(seconds))

    def calls(self):
        """[(the --resume value or None, stdin)] of every worker call so far."""
        out = []
        folder = self.fake / "calls"
        for i in range(len(list(folder.glob("*.argv"))) if folder.exists() else 0):
            argv = (folder / f"{i}.argv").read_text().splitlines()
            out.append((argv[argv.index("--resume") + 1] if "--resume" in argv else None,
                        (folder / f"{i}.stdin").read_text()))
        return out

    def talk_file(self, n):
        return str(self.home / "claude" / "projects" / "-w" / f"sid-{n}.jsonl")

    def amend(self, unit, note="owner: the field goes below the total", standing="1. Never force-push.", **fields):
        prior = brief.find(registry.load(), unit)
        return brief.write(brief.Block("amend", fields, unit, prior.rev + 1, note),
                           roster.Roster(registry.load()).member(fields.get("TO") or prior.to), "main-acme", standing,
                           prior=prior, timeout=0)

    def history(self):
        path = self.home / "runs" / "acme" / "history.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def progress(self, unit):
        return progress.read(self.units_dir() / unit / progress.FILE)

    def last(self):
        """The newest pointer to Main (several can carry the same second)."""
        return json.loads(max(self.inbox("main-acme"), key=lambda p: p.stat().st_mtime_ns).read_text())

    def edit_session(self, unit, **facts):
        path = self.units_dir() / unit / progress.FILE
        rec = json.loads(path.read_text())
        rec["session"].update(facts)
        path.write_text(json.dumps(rec))

    def elsewhere(self):
        """This process and its workers under another Claude config folder, as a heartbeat's runs can be."""
        return mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.home / "other")})

    def out_of_time(self, unit):
        """`orche run` whose work call gets one second."""
        with mock.patch.object(runner, "timebox_seconds", return_value=0), mock.patch.object(runner, "GRACE_S", 1):
            return self.orche("run", unit)


class GoOnTest(ResumeCase):
    def test_a_changed_brief_goes_on_in_the_units_conversation(self):
        unit = self.brief()
        self.answer(0, "STATUS: blocked\nwhich place?", 0.4)
        self.orche("run", unit)
        self.amend(unit, GOAL="Add coupon field below the total")
        self.answer(1, "STATUS: blocked\nstill open", 0.55)
        code, out, err = self.orche("run", unit)
        self.assertEqual(code, 0, out + err)
        (first, brief1), (second, again) = self.calls()
        self.assertEqual((first, second), (None, self.talk_file(0)))
        self.assertIn("Never force-push", brief1)
        self.assertTrue(again.startswith("[orche] You go on with your task"), again[:80])
        self.assertIn("- rev 2: owner: the field goes below the total", again)
        self.assertIn(f"## Brief {unit}\nTO        div-acme-build\nGOAL      Add coupon field below the total\n", again)
        self.assertIn(str(self.units_dir() / unit / "BRIEF.md"), again)
        self.assertIn("\n## Runner\nYou run headless.", again)
        self.assertNotIn("Never force-push", again)          # the conversation has the standing orders already
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.4, 0.15])      # its own, not the whole talk's
        self.assertIn(f"run continued unit={unit} to=div-acme-build rev=2 had=1 after=blocked\n", self.events())

    def test_the_same_revision_goes_on_without_the_brief_again(self):
        unit = self.brief()
        self.answer(0, "Claude usage limit reached. Your limit will reset at 3pm", 0.4, is_error=True)
        self.orche("run", unit)
        self.assertEqual(self.run_record(unit)["stop_reason"], "usage_limit")
        for path in (self.home / "flow").glob("usage-*.json"):      # the hold is over
            path.unlink()
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        resumed, again = self.calls()[1]
        self.assertEqual(resumed, self.talk_file(0))
        self.assertIn("Your brief (rev 1) has not changed", again)
        self.assertNotIn("## Brief", again)
        self.assertIn("\n## Runner\n", again)

    def test_every_revision_since_and_every_new_standing_order_is_told(self):
        unit = self.brief()
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.amend(unit, "brief: the label was missing")
        self.amend(unit, "owner: and a hint", standing="1. Never force-push.\n2. Hints are one line.")
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        _resumed, again = self.calls()[1]
        self.assertIn("- rev 2: brief: the label was missing\n- rev 3: owner: and a hint\n", again)
        self.assertIn("2. Hints are one line.", again)
        self.assertNotIn("Never force-push", again)

    def test_the_pictures_that_came_with_the_change_are_told(self):
        unit = self.brief()
        folder = self.units_dir() / unit / "pictures"
        folder.mkdir()
        (folder / "rev1-image1.png").write_bytes(b"x")
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.amend(unit)
        (folder / "rev2-image4.png").write_bytes(b"x")
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertIn(f"below the total\n- pictures the owner sent with it: {folder / 'rev2-image4.png'}\n\n", self.calls()[1][1])

    def test_a_stopped_worker_goes_on_with_the_new_revision(self):
        unit = self.brief()
        self.sleeps(0)
        first = self.spawn(unit)
        self.assertTrue(self.claude_sleeping(unit), (self.root / f"{unit}.out").read_text())
        self.claude_sleep_pid()
        self.answer(1, "STATUS: blocked\nneeds design", 1.0)
        procs = []

        def popen(argv, **kw):
            procs.append(REAL_POPEN(argv, **kw))
            self.addCleanup(self.reap, procs[-1])
            return procs[-1]
        self.relay(body=f"AMEND {unit} rev 2\nSUPERSEDES rev 1: owner: smaller\nGOAL      Smaller", popen=popen)
        self.assertEqual(first.wait(timeout=20), 0)
        self.assertTrue(self.wait_for(lambda: self.run_record(unit)["status"] == "blocked" and self.lock(unit) is None,
                                      timeout=30), self.events())
        self.assertEqual(procs[0].wait(timeout=20), 0)
        resumed, again = self.calls()[1]
        self.assertEqual(resumed, self.talk_file(0))
        self.assertIn("GOAL      Smaller\n", again)
        # the stopped call: 100k tokens in at $4, 10k out at $20 a million; the next one the rest of the total
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.6, 0.4])

    def test_a_lost_runner_leaves_a_conversation_to_go_on_with(self):
        unit = self.brief()
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.edit_session(unit, end=None, head=None)        # as a runner that died in the middle leaves it
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertEqual(self.calls()[1][0], self.talk_file(0))
        self.assertIn("had=1 after=lost\n", self.events())

    def test_a_third_run_goes_on_in_the_same_conversation_and_counts_its_own_cost(self):
        unit = self.brief()
        for n, total in enumerate((0.4, 0.5, 0.75)):
            self.answer(n, "STATUS: blocked\nx", total)
            if n:
                self.amend(unit)
            self.orche("run", unit)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0), self.talk_file(0)])
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.4, 0.1, 0.25])
        self.assertEqual([re.findall("- rev [23]", s) for _r, s in self.calls()], [[], ["- rev 2"], ["- rev 3"]])
        self.assertEqual(self.progress(unit)["session"]["spent"], 0.75)

    def test_a_run_under_another_config_folder_still_finds_it(self):
        """A heartbeat's run may have another Claude config folder than the first run had. Every call of it names the
        conversation's file: an id is looked up in the worker's own config folder only."""
        unit = self.brief()
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        with self.elsewhere():
            self.answer(1, "I did everything.", 0.5)                    # no STATUS line: the finishing call
            self.answer(2, "STATUS: blocked\nthe proper end", 0.6)
            self.orche("run", unit)
            self.assertEqual(self.last()["summary"], "the proper end")
            self.sleeps(3)                                              # out of time: the last step
            self.answer(4, "STATUS: failed\nhalf of it is in", 1.3)
            self.out_of_time(unit)
        self.assertEqual(self.last()["summary"], "time over after 0m: half of it is in")
        self.assertEqual([r for r, _s in self.calls()], [None] + 4 * [self.talk_file(0)])

    def test_a_feature_brought_up_to_date_first_still_owns_its_earlier_commit(self):
        """R28: a feature run merges its base before it starts; that is not somebody else's move."""
        where = self.root / "acme-checkout"
        self.git_init(where)
        start = self.rev(where)
        unit = self.brief(to="feat-acme-checkout")
        self.does(0, COMMIT)
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        with mock.patch.object(runner.publish, "sync", side_effect=lambda *a: subprocess.run(
                ["sh", "-c", COMMIT], cwd=where, check=True) and "## Branch sync\nmain has moved"):
            self.orche("run", unit)
        self.assertEqual(self.run_record(unit)["head_before"], start)
        self.assertIn("\n\n## Branch sync\nmain has moved\n\n## Runner\n", self.calls()[1][1])

    def test_work_committed_before_the_time_was_over_counts_as_the_units_commit(self):
        """The next run has nothing left to commit: the unit's commit is there, so Orche runs its VERIFY on it."""
        self.ledger()
        unit = self.brief(verify="`./check.sh`")
        self.does(0, "printf '#!/bin/sh\\nexit 0\\n' > check.sh\nchmod +x check.sh\ngit add check.sh\n" + COMMIT)
        self.sleeps(0)
        self.answer(1, "Committed.\nSTATUS: failed\ncode is in, the tests are left", 0.9)
        self.out_of_time(unit)
        self.amend(unit, "continue: finish it")
        self.does(2, ROW.format(verdict="unit-test-verified"))
        self.answer(2, "STATUS: done\ncoupon field added", 1.2)
        code, out, err = self.orche("run", unit)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.last()["status"], "done")
        self.assertEqual(self.run_record(unit)["head_before"], self.head)
        [log] = (self.home / "runner" / "verify").glob("*.log")
        self.assertIn("$ ./check.sh", log.read_text())


class StartFreshTest(ResumeCase):
    def ran(self, answer="STATUS: blocked\nx"):
        unit = self.brief()
        self.answer(0, answer, 0.4)
        self.orche("run", unit)
        self.answer(1, "STATUS: blocked\nx", 0.5)
        return unit

    def fresh(self, unit):
        self.orche("run", unit)
        resumed, stdin = self.calls()[-1]
        self.assertIsNone(resumed)
        self.assertTrue(stdin.startswith("rev: "), stdin[:60])

    def test_without_the_conversations_file(self):
        unit = self.ran()
        os.unlink(self.talk_file(0))
        self.fresh(unit)

    def test_on_another_model(self):
        unit = self.ran()
        self.amend(unit, MODEL="claude-sonnet-5-6")
        self.fresh(unit)

    def test_in_another_worktree(self):
        unit = self.ran()
        self.edit_session(unit, worktree=str(self.root / "elsewhere"))
        self.fresh(unit)

    def test_for_another_target(self):
        unit = self.ran()
        self.edit_session(unit, to="div-acme-ops")
        self.fresh(unit)

    def test_with_a_name_that_is_no_conversation_id(self):
        unit = self.ran()
        for bad in ("../../x", "*", "", None, 7):
            self.edit_session(unit, id=bad)
            self.assertIsNone(resume.past(runner.resolve(registry.load(), unit), "claude-opus-5-6"), bad)

    def test_for_a_done_revision_run_again(self):
        self.ledger()
        unit = self.brief()
        self.does(0, COMMIT + ROW.format(verdict="unit-test-verified"))
        self.answer(0, "STATUS: done\nadded", 0.4)
        self.orche("run", unit)
        self.assertEqual(self.last()["status"], "done")
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.fresh(unit)

    def test_a_done_unit_goes_on_when_its_brief_changes(self):
        self.ledger()
        unit = self.brief()
        self.does(0, COMMIT + ROW.format(verdict="unit-test-verified"))
        self.answer(0, "STATUS: done\nadded", 0.4)
        self.orche("run", unit)
        done_at = self.rev(self.wt)
        self.amend(unit, "defect: the total is wrong")
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertEqual(self.calls()[1][0], self.talk_file(0))
        self.assertEqual(self.run_record(unit)["head_before"], done_at)     # new work starts at the finished head

    def test_a_conversation_that_cannot_go_on_starts_over_in_the_same_run(self):
        unit = self.ran()
        self.amend(unit)
        (self.fake / "mute.1").write_text("")
        (self.fake / "code.1").write_text("1")
        self.answer(1, "", 0.4, is_error=True, subtype="error_during_execution", num_turns=0,
                    usage={"input_tokens": 0, "output_tokens": 0})
        self.answer(2, "STATUS: blocked\nfresh eyes", 0.3)
        code, out, err = self.orche("run", unit)
        self.assertEqual(code, 0, out + err)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0), None])
        self.assertTrue(self.calls()[2][1].startswith("rev: 2\n"))
        self.assertEqual((self.last()["status"], self.last()["summary"]), ("blocked", "fresh eyes"))
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.4, 0.3])
        self.assertEqual(self.progress(unit)["session"]["id"], "sid-2")

    def test_a_conversation_the_model_refuses_to_go_on_with_starts_over_in_the_same_run(self):
        """A refusal comes back whenever its conversation goes on (Claude Code: start a new session). It uses tokens but
        does nothing: the run starts over once, both calls are paid for, and the unit goes on in the new conversation."""
        unit = self.ran()
        self.amend(unit)
        self.answer(1, REFUSED, 0.6, is_error=True, session_id="sid-0")
        (self.fake / "code.1").write_text("1")
        self.answer(2, "STATUS: blocked\nfresh eyes", 0.3)
        self.orche("run", unit)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0), None])
        self.assertTrue(self.calls()[2][1].startswith("rev: 2\n"))
        self.assertEqual((self.last()["status"], self.last()["summary"]), ("blocked", "fresh eyes"))
        self.assertEqual([(h["kind"], h["status"], h["cost_usd"]) for h in self.history()],
                         [("work", "blocked", 0.4), ("resume", "failed", 0.2), ("work", "blocked", 0.3)])
        self.assertEqual(self.run_record(unit)["cost_usd"], 0.5)
        since = units.parse_iso("2000-01-01T00:00:00Z")
        self.assertEqual(history.runs_of("acme", unit, since), 2)          # G5 counts runs, not calls
        self.amend(unit)
        self.answer(3, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.assertEqual(self.calls()[3][0], self.talk_file(2))

    def test_a_refused_conversation_is_left_even_when_the_fresh_one_got_nowhere(self):
        """Neither the last step of this run nor the next run goes back to it."""
        unit = self.ran()
        self.amend(unit)
        self.answer(1, REFUSED, 0.6, is_error=True, session_id="sid-0")
        (self.fake / "code.1").write_text("1")
        (self.fake / "mute.2").write_text("")
        self.sleeps(2)
        self.out_of_time(unit)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0), None])
        self.assertEqual(self.last()["summary"], "run failed: timeout after 1s")
        self.answer(3, "STATUS: blocked\nx", 0.3)
        self.fresh(unit)

    def test_an_error_after_a_tool_call_does_not_start_over(self):
        unit = self.ran()
        self.amend(unit)
        self.does(1, TOOL_CALL)
        self.answer(1, "API Error: 500", 0.6, is_error=True)
        (self.fake / "code.1").write_text("1")
        self.orche("run", unit)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.last()["status"], "failed")
        self.answer(2, "STATUS: blocked\nx", 0.7)
        self.orche("run", unit)
        self.assertEqual(self.calls()[2][0], self.talk_file(0))

    def test_a_usage_limit_does_not_start_over(self):
        unit = self.ran()
        self.amend(unit)
        self.answer(1, "Claude usage limit reached. Your limit will reset at 3pm", 0.6, is_error=True)
        self.orche("run", unit)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.run_record(unit)["stop_reason"], "usage_limit")

    def test_a_conversation_that_hangs_without_a_token_is_left(self):
        """The TIMEBOX went by and nothing came: the next run does not try the same again."""
        unit = self.ran()
        self.amend(unit)
        (self.fake / "mute.1").write_text("")
        self.sleeps(1)
        self.out_of_time(unit)
        self.assertEqual(self.last()["summary"], "run failed: timeout after 1s")
        self.answer(2, "STATUS: blocked\nx", 0.3)
        self.fresh(unit)

    def test_a_fresh_conversation_is_found_where_it_was_made(self):
        """The old conversation was made under another config folder, and its account no longer goes on with it."""
        unit = self.ran()
        self.amend(unit)
        with self.elsewhere():
            (self.fake / "mute.1").write_text("")
            (self.fake / "code.1").write_text("1")
            (self.fake / "answer.1").unlink()
            self.answer(2, "STATUS: blocked\nx", 0.3)
            self.fresh(unit)
            self.amend(unit)
            self.answer(3, "STATUS: blocked\nx", 0.4)
            self.orche("run", unit)
        self.assertEqual(self.calls()[3][0], str(self.home / "other" / "projects" / "-w" / "sid-2.jsonl"))

    def test_a_call_that_used_nothing_leaves_the_last_conversation(self):
        """No login: neither the resumed nor the fresh call gets anywhere. Afterwards the unit still has its memory, and
        the revision it never read is told again."""
        unit = self.ran()
        self.amend(unit)
        for n in (1, 2):
            (self.fake / f"mute.{n}").write_text("")
            (self.fake / f"code.{n}").write_text("1")
            self.answer(n, "Invalid API key", 0.4, is_error=True, usage={})
        self.orche("run", unit)
        self.assertEqual(self.last()["status"], "failed")
        self.answer(3, "STATUS: blocked\nx", 0.6)
        self.orche("run", unit)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0), None, self.talk_file(0)])
        self.assertIn("Your brief is now rev 2; it replaces the rev 1 you had.", self.calls()[3][1])

    def test_a_crash_after_real_work_does_not_start_over(self):
        unit = self.ran()
        self.amend(unit)
        (self.fake / "answer.1").unlink()               # it worked (tokens were used), then died without a result
        (self.fake / "code.1").write_text("137")
        self.orche("run", unit)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.last()["summary"], "run failed: exit 137: no output")
        self.answer(2, "STATUS: blocked\nx", 1.3)
        self.orche("run", unit)
        self.assertEqual(self.calls()[2][0], self.talk_file(0))
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.4, 0.6, 0.3])

    def test_a_commit_somebody_else_made_since_is_not_the_units(self):
        unit = self.brief()
        self.does(0, COMMIT)
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.assertEqual(self.run_record(unit)["head_before"], self.head)
        subprocess.run(["sh", "-c", COMMIT], cwd=self.wt, check=True)       # another unit of the division
        moved = self.rev(self.wt)
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertEqual(self.run_record(unit)["head_before"], moved)

    def test_an_error_after_real_work_keeps_the_conversation(self):
        unit = self.brief()
        self.answer(0, "API Error: 500", 0.4, is_error=True)
        (self.fake / "code.0").write_text("1")
        self.orche("run", unit)
        self.answer(1, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertEqual([r for r, _s in self.calls()], [None, self.talk_file(0)])


class TimeOverTest(ResumeCase):
    def test_a_run_out_of_time_saves_its_work_and_says_what_is_left(self):
        unit = self.brief()
        self.sleeps(0)
        self.answer(1, "Saved.\nSTATUS: failed\nthe field is in, two tests are left\nleft: tests/coupon", 0.8)
        code, out, err = self.out_of_time(unit)
        self.assertEqual(code, 1, out + err)
        resumed, text = self.calls()[1]
        self.assertEqual(resumed, "sid-0")
        self.assertIn("Your time is over", text)
        self.assertEqual((self.last()["status"], self.last()["summary"]),
                         ("failed", "time over after 0m: the field is in, two tests are left\nleft: tests/coupon"))
        self.assertIn("left: tests/coupon", (self.units_dir() / unit / "REPORT.md").read_text())
        self.assertEqual([(h["kind"], h["stop_reason"], h["cost_usd"]) for h in self.history()],
                         [("work", "error", 0.6), ("finish", "end_turn", 0.2)])

    def test_a_last_step_that_proves_nothing_is_a_failed_run(self):
        """Every reader of a report (guard G2, the lists of what failed) knows a run out of time as `failed`; what the
        last step left out is said in its first line."""
        self.ledger()
        unit = self.brief()
        self.does(0, COMMIT)
        for n, said in ((0, "I saved the work."), (2, "Committed.\nSTATUS: done\ncoupon field added")):
            self.sleeps(n)
            self.answer(n + 1, said, 0.8 + n)
            self.out_of_time(unit)
            self.assertEqual(self.last()["status"], "failed")
            self.assertTrue(self.last()["summary"].startswith("time over after 0m: unverified: "), self.last()["summary"])

    def test_the_lock_says_until_when_the_call_may_run(self):
        """`orche status`, the lineage's deadline and a lost run's reservation read it: `started` + `timeout_s`."""
        unit = self.brief()
        lock = runs.run_dir("acme") / f"{unit}.lock"
        self.does(0, f"sleep 1.2; cp '{lock}' '{self.fake}/lock.0'\n")
        self.does(1, f"sleep 0.2; cp '{lock}' '{self.fake}/lock.1'\n")
        self.sleeps(0)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.8)
        with mock.patch.object(runner, "GRACE_S", 3), mock.patch.object(runner, "timebox_seconds", return_value=0):
            self.orche("run", unit)
        first, last = (json.loads((self.fake / f"lock.{n}").read_text()) for n in (0, 1))
        self.assertAlmostEqual(first["timeout_s"], 3, delta=2)
        self.assertAlmostEqual(last["timeout_s"], 3 + runner.WRAP_S, delta=4)

    def test_the_locks_time_counts_from_the_runs_start(self):
        lock = self.home / "u.lock"
        util.write_json(lock, {"started_ns": time.time_ns() - 600 * 10 ** 9, "timeout_s": 60})
        runs.update(lock, child_pid=7)
        self.assertEqual(json.loads(lock.read_text())["timeout_s"], 60)
        runs.update(lock, lasts=300, child_pid=8)
        data = json.loads(lock.read_text())
        self.assertAlmostEqual(data["timeout_s"], 900, delta=5)
        self.assertEqual(data["child_pid"], 8)

    def test_a_total_below_what_was_spent_counts_what_the_call_used(self):
        """A worker that was killed hard left no total, or less than the recorder saw it use: the next total says nothing
        about the next call alone. Its tokens do; the total after it is what the one after that goes on from."""
        unit = self.brief()
        self.sleeps(0)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.2)
        self.out_of_time(unit)
        self.assertEqual(self.progress(unit)["session"]["spent"], 0.2)
        self.answer(2, "STATUS: blocked\nx", 0.5)
        self.orche("run", unit)
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.6, 0.6, 0.3])

    def test_work_that_was_complete_is_done(self):
        self.ledger()
        unit = self.brief()
        self.does(0, COMMIT + ROW.format(verdict="unit-test-verified"))
        self.sleeps(0)
        self.answer(1, "STATUS: done\ncoupon field added", 0.8)
        code, out, err = self.out_of_time(unit)
        self.assertEqual(code, 0, out + err)
        self.assertEqual((self.last()["status"], self.last()["summary"].splitlines()[0]), ("done", "coupon field added"))

    def test_the_turn_cap_ends_the_same_way(self):
        unit = self.brief()
        self.answer(0, "", 0.7, is_error=True, subtype="error_max_turns", num_turns=61)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.8)
        self.orche("run", unit)
        self.assertEqual(self.calls()[1][0], "sid-0")
        self.assertEqual(self.last()["summary"], "time over after 61 turns: half of it is in")

    def test_the_last_step_is_short_and_runs_once(self):
        unit = self.brief()
        self.sleeps(0)
        self.sleeps(1)
        with mock.patch.object(runner, "WRAP_S", 2):
            self.out_of_time(unit)
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.last()["summary"], "time over after 0m: run failed: timeout after 2s")
        self.assertEqual([h["cost_usd"] for h in self.history()], [0.6, 0.6])      # each its own, both cut off
        argv = (self.fake / "calls" / "1.argv").read_text().splitlines()
        self.assertEqual(argv[argv.index("--max-turns") + 1], str(runner.WRAP_TURNS))

    def test_a_stop_during_the_last_step_is_a_stop(self):
        unit = self.brief()
        self.sleeps(0)
        self.sleeps(1)
        self.does(1, f"echo owner > '{runs.run_dir('acme') / unit}.stop'\n")
        self.out_of_time(unit)
        self.assertEqual((self.last()["status"], self.last()["summary"]), ("info", "stopped by Main"))

    def test_a_worker_that_never_started_a_conversation_just_fails(self):
        unit = self.brief()
        self.sleeps(0)
        (self.fake / "mute.0").write_text("")
        self.out_of_time(unit)
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.last()["summary"], "run failed: timeout after 1s")

    def test_a_mechanical_unit_out_of_time_does_not_escalate(self):
        unit = self.brief(tier="mechanical")
        self.sleeps(0)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.8)
        self.out_of_time(unit)
        self.assertEqual([h["kind"] for h in self.history()], ["work", "finish"])

    def test_the_spend_cap_does_not_keep_paid_work_from_being_saved(self):
        self.config({"claude_bin": str(self.claude), "delivery": "runner", "flow": {"max_unit_cost_usd": 0.1}})
        unit = self.brief()
        self.sleeps(0)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.8)
        self.out_of_time(unit)
        self.assertEqual(len(self.calls()), 2)

    def test_the_next_revision_goes_on_after_it(self):
        unit = self.brief()
        self.sleeps(0)
        self.answer(1, "STATUS: failed\nhalf of it is in", 0.8)
        self.out_of_time(unit)
        self.amend(unit, "continue: 30 more minutes", TIMEBOX="30m")
        self.answer(2, "STATUS: blocked\nx", 0.9)
        self.orche("run", unit)
        self.assertEqual(self.calls()[2][0], self.talk_file(0))


class RecorderSessionTest(support.TempHomeCase):
    WORK = json.dumps({"type": "assistant", "message": {"id": "m1", "model": "claude-opus-5-6", "content": [],
                                                        "usage": {"input_tokens": 100000, "output_tokens": 10000}}})
    OLD = {"id": "sid-1", "rev": 1, "model": "claude-opus-5-6", "spent": 0.4, "head": "abc", "end": "blocked"}

    def init(self, sid):
        return json.dumps({"type": "system", "subtype": "init", "session_id": sid})

    def recorder(self, old=None):
        self.path = self.home / "PROGRESS.json"
        if old:
            self.path.write_text(json.dumps({"session": old}))
        return progress.Recorder(self.path, "u@1", "2026-12-27T10:00:00+00:00", 1800, "claude-opus-5-6",
                                 session={"rev": 2, "base": "def"})

    def kept(self):
        return progress.read(self.path)["session"]

    def test_a_conversation_is_recorded_with_its_first_tokens(self):
        rec = self.recorder()
        rec.feed(self.init("sid-9"))
        self.assertEqual((rec.session, rec.own), ({}, None))
        rec.feed(self.WORK)
        self.assertEqual((rec.session["id"], rec.own), ("sid-9", 0.6))
        rec.close("blocked", "f00")
        self.assertEqual(self.kept(), {"id": "sid-9", "rev": 2, "base": "def", "model": "claude-opus-5-6", "spent": 0.6,
                                       "end": "blocked", "head": "f00"})

    def test_a_run_that_used_nothing_keeps_the_last_one(self):
        rec = self.recorder(self.OLD)
        rec.attempt("claude-opus-5-6", prior=0.4)
        rec.feed(self.init("sid-1"))
        rec.attempt("claude-opus-5-6")
        rec.feed(self.init("sid-9"))
        rec.close("failed", "f00")
        self.assertEqual((self.kept(), rec.session), (self.OLD, {}))

    def test_a_resumed_conversation_adds_to_what_it_spent(self):
        rec = self.recorder(self.OLD)
        rec.attempt("claude-opus-5-6", prior=0.4)
        rec.feed(self.init("sid-1"))
        rec.feed(self.WORK)
        self.assertEqual((rec.own, rec.session["spent"], rec.session["rev"]), (0.6, 1.0, 2))

    def test_a_second_conversation_in_the_same_run_takes_its_place(self):
        rec = self.recorder()
        rec.feed(self.init("sid-1"))
        rec.feed(self.WORK)
        rec.attempt("claude-sonnet-5-6")
        rec.feed(self.init("sid-9"))
        rec.feed(self.WORK)
        rec.close("info", None)
        self.assertEqual((self.kept()["id"], self.kept()["model"], self.kept()["end"]), ("sid-9", "claude-sonnet-5-6", "info"))


class DryRunTest(ResumeCase):
    def test_the_dry_run_shows_the_call_that_would_go_on(self):
        unit = self.brief()
        self.answer(0, "STATUS: blocked\nx", 0.4)
        self.orche("run", unit)
        self.amend(unit)
        before = (self.units_dir() / unit / progress.FILE).read_bytes()
        code, out, err = self.orche("--dry-run", "run", unit)
        self.assertEqual(code, 0, err)
        self.assertIn(f"--resume {self.talk_file(0)}", (out + err).replace("'", "").replace('"', "").replace(",", ""))
        self.assertEqual((self.units_dir() / unit / progress.FILE).read_bytes(), before)
        self.assertEqual(len(self.calls()), 1)

