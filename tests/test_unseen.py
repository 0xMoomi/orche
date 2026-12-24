"""What the owner has not seen in Main's window (lib/orche/flow/unseen.py, R-VIS-7): in a turn they did not start the
prompt hook lists everything they have not been told in a reply they saw, and asks Main for one whole report of it.
The hooks run in process on a clock the test moves; Orca is one flag, the unread dot of Main's workspace, which the
real `orche nudge --unread` and `--read` set and clear. The last class runs the real hook scripts."""
import datetime as dt
import importlib.util
import json
import os
import time
from unittest import mock

import support  # noqa: F401 - puts lib/ on sys.path
from orche import brief, deliver, dispatch, inbox, orca, procs, registry, roster, units
from orche.flow import guard, lineage, owner, unseen
from test_hooks import HOOKS, HookCase

MAIN, BUILD, STAFF = "main-acme", "div-acme-build", "staff-acme"
TASK_NOTE = "<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n</task-notification>"
FIELDS = {"TO": BUILD, "SCOPE": "x", "CONTEXT": "x", "ACCEPT": "x", "VERIFY": "x", "TIMEBOX": "30m", "FORBID": "x",
          "REPORT": "x", "TIER": "standard"}
AT = r"(\d\d-\d\d )?\d\d:\d\d"      # a time in the list, with its day when it is not today
_spec = importlib.util.spec_from_file_location("report_inject", HOOKS / "report_inject.py")
report_inject = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(report_inject)


class WindowCase(HookCase):
    def setUp(self):
        super().setUp()
        (self.home / "config.json").write_text(json.dumps({"delivery": "pane", "inbox": {"wake": True, "quiet_s": 0}}))
        self.clock = units.now().replace(microsecond=0) - dt.timedelta(hours=9)
        self.turns, self.dot, self.down, self.looks, self.nudges = 0, False, None, 0, []
        for target, name, value in ((units, "now", lambda: self.clock), (orca, "worktree", self.worktree),
                                    (procs, "spawn_orche", self.spawn)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    # -- Orca and the detached nudger --
    def worktree(self, sub, *args, timeout=None):
        self.assertIn(f"id:repo-acme::{self.repo}", args)
        self.looks += sub == "show"
        if self.down:
            raise self.down
        if sub == "set":
            self.dot = "--unread" in args
        return {"worktree": {"isUnread": self.dot}}

    def spawn(self, args, _log):
        """`orche nudge`, a second after the hook that started it: what it does to the dot; no pane is typed into."""
        self.nudges.append(args)
        if args[1] in ("--unread", "--read"):
            before = self.marked()
            deliver.mark_unread(args[-1], read=args[1] == "--read")
            if self.marked() is not None and self.marked() != before:
                os.utime(guard.folder("acme") / unseen.MARKED, (self.clock.timestamp() + 1,) * 2)

    def marked(self):
        path = guard.folder("acme") / unseen.MARKED
        return path.stat().st_mtime if path.exists() else None

    def look(self):
        """The owner opens Main's workspace: Orca clears the dot."""
        self.dot = False

    # -- time, units, reports --
    def later(self, minutes):
        self.clock += dt.timedelta(minutes=minutes)
        return self.clock

    def unit(self, goal, lin=None, parent=None, pr=None, to=BUILD):
        """A brief of Main's, sent now; `lin`: a further unit of that request; `pr`: its run opened that one."""
        b = brief.write(brief.Block("brief", {**FIELDS, "GOAL": goal}), roster.Roster(registry.load()).member(BUILD),
                        MAIN, "", timeout=0, lineage=lin, parent=parent)
        b.path.write_text(b.path.read_text().replace(BUILD, to))
        os.utime(b.path, (self.clock.timestamp(),) * 2)
        if pr is not None:
            (b.folder / "RUN.json").write_text(json.dumps({"pr": pr}))
        return b.unit

    def report(self, unit, status="done", summary="It works", lin=None, frm=BUILD, **extra):
        ptr = inbox.make(unit, frm, MAIN, status, summary=summary, lineage=lin or unit, **extra)
        ptr["at"] = units.iso(self.clock)
        return inbox.post(ptr)

    # -- Main's two hooks --
    def prompt(self, text=inbox.WAKE_TEXT, same_turn=False, after=1):
        """The prompt hook `after` minutes later: the owner's words, Orche's wake (the default) or another prompt
        nobody typed; `same_turn`: Claude Code delivers it inside the running turn."""
        self.later(after)
        self.turns += 0 if same_turn else 1
        r = roster.Roster(registry.load())
        who = r.identify(str(self.repo), env={"ORCHE_SESSION": MAIN})
        payload = {"prompt": text, "session_id": "s1", "prompt_id": f"p{self.turns}"}
        before = guard.last_seen("acme")
        report_inject._owner_seen(payload, who)
        self.typed = guard.last_seen("acme") != before
        if self.typed:
            os.utime(guard.folder("acme") / "owner-seen", (self.clock.timestamp(),) * 2)
        return inbox.handle_prompt(payload, time.monotonic(), r, who)

    def reply(self, text, minutes=1, **payload):
        """Main's reply ends `minutes` after its turn began (the Stop hook). One that tells nothing goes back once
        (dispatch._unfinished): here Main then ends with the same words."""
        self.later(minutes)
        stop = {"last_assistant_message": text, "cwd": str(self.repo), "session_id": "s1", **payload}
        with mock.patch.dict(os.environ, {"ORCHE_SESSION": MAIN}), mock.patch.object(owner, "_orca"):
            code, _msg = dispatch.handle_stop(stop)
            if code:
                code, _msg = dispatch.handle_stop({**stop, "stop_hook_active": True})
        self.assertEqual(code, 0)

    def finished(self, goal, summary="Finished", minutes=30, **kw):
        """A request finishes `minutes` later and Orche wakes Main: the text Main gets."""
        self.later(minutes)
        self.report(self.unit(goal, **kw), summary=summary)
        return self.prompt()

    # -- what Main was shown --
    def order(self, text):
        return text.rstrip("\n").splitlines()[-1]

    def listed(self, text):
        """The list's lines, without its title; [] when the prompt has none."""
        if unseen.TITLE not in text:
            return []
        return text[text.index(unseen.TITLE):text.index("\n\n[orche] Act now")].splitlines()[1:]

    def goals(self, text):
        """The goals the list says are finished, newest first."""
        rows = self.listed(text)
        k = next((i for i, row in enumerate(rows) if row.startswith("Reported since")), len(rows))
        out = []
        for row in rows[k + 1:]:
            if not row.startswith("- "):
                break
            out.append(row[2:].split(": ")[0].split(" ", 2 if row[4] == "-" else 1)[-1])
        return out

    def hooks_log(self):
        path = self.home / "logs" / "hooks.log"
        return path.read_text() if path.exists() else ""


class ListTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.prompt("Please do these three tonight, I am going to bed.")
        self.reply("RUNNING: three jobs")

    def test_a_night_ends_in_one_whole_list_and_typing_starts_a_new_one(self):
        first = self.finished("Add a coupon field", "Coupon field added", pr=41)
        self.assertEqual((self.listed(first), self.order(first)), ([], inbox.REPORT_LINE))   # nothing else is unseen
        self.reply("The coupon field is in (PR #41).\nDONE: coupon field")
        second = self.finished("Fix the tax rounding", "Rounding fixed", pr=42)
        self.assertEqual(self.order(second), inbox.WHOLE_LINE)
        rows = self.listed(second)
        self.assertEqual(rows[0], unseen.DATA)
        self.assertRegex(rows[1], rf"^The owner last looked at this window at {AT}\.$")
        self.assertRegex(rows[2], rf"^- your report of {AT} may be unread: this reply takes its place, so carry over ")
        self.assertEqual(rows[3], "Reported since, newest first (2):")
        self.assertRegex(rows[4], rf"^- {AT} Fix the tax rounding: 1 unit \(1 done\), PR #42\. Rounding fixed "
                                  r"\[acme-.*\]$")
        self.assertRegex(rows[5], r" Add a coupon field: 1 unit \(1 done\), PR #41\. Coupon field added \[acme-.*\]$")
        self.assertTrue(rows[6].startswith(f"Records: {self.repo}/.orche/units/"), rows)
        self.assertEqual(lineage.read_turn(MAIN)["unseen"], {"n": 3, "prs": [41, 42]})
        self.reply("Two things are done: rounding (PR #42) and the coupon field (PR #41).\nDONE: two things")
        self.assertIn("main reply project=acme by=orche tag=DONE lines=2 unseen=3 left_out=0\n", self.events())
        third = self.finished("Shorten the footer")
        self.assertEqual(self.goals(third), ["Shorten the footer", "Fix the tax rounding", "Add a coupon field"])
        self.assertEqual(sum("may be unread" in r for r in self.listed(third)), 1)     # one report replaced the other
        self.reply("Footer, rounding (PR #42), coupon field (PR #41).\nDONE: three things")
        self.assertNotIn(unseen.TITLE, self.prompt("Good morning", after=300))   # their own turn is about their message
        self.reply("DONE: all of it, good morning")
        fourth = self.finished("Rename the plan page", pr=43)
        self.assertEqual(self.goals(fourth), ["Rename the plan page"])          # with the answer they may have missed
        self.assertRegex(self.listed(fourth)[2], rf"^- your answer of {AT} to the owner's own message may be unread$")

    def test_what_is_not_finished_is_listed_however_it_stands(self):
        """A failed unit beside one past its time limit; a request that only waits for its lead's closing report."""
        self.finished("Add a coupon field")
        self.reply("Done.\nDONE: coupon field")
        page = self.unit("Ship the referral page")
        self.unit("Write the referral copy", lin=page)
        self.report(page, "failed", "The build broke")
        lead = self.unit("Move the images")
        files = self.unit("Copy the files", lin=lead, parent=lead)
        inbox.write(inbox.make(self.unit("Draw the logo"), MAIN, BUILD, "stop", via="dispatch"))
        self.report(lead, summary="Split into pieces", via="runner")
        self.later(5)
        self.report(files, lin=lead, summary="Files copied")
        text = self.finished("Fix the tax rounding", minutes=5)
        self.assertEqual(self.goals(text), ["Fix the tax rounding", "Add a coupon field"])
        rows = self.listed(text)
        self.assertIn("Still running (2):", rows)
        self.assertIn("- Ship the referral page: 1 of 2 units not finished; so far 1 failed", rows)
        self.assertIn("- Move the images: its lead's closing report is due; so far 2 done", rows)
        self.assertFalse([r for r in rows if "Draw the logo" in r], rows)       # stopped from above, before a report
        self.reply("Two things.\nDONE: two")
        rows = self.listed(self.finished("Shorten the footer", minutes=60))
        self.assertIn("- Ship the referral page: 1 of 2 units not finished, 1 past the time limit; so far 1 failed",
                      rows)
        self.reply("Three things.\nDONE: three")
        self.look()
        self.finished("Rename the plan page", minutes=3 * 24 * 60)
        self.reply("Renamed.\nDONE: plan page")
        rows = self.listed(self.finished("Sort the menu"))
        self.assertTrue(rows)
        self.assertFalse([r for r in rows if "referral" in r or "images" in r], rows)   # nobody works on those any more

    def test_an_unread_answer_and_every_open_wait_are_listed(self):
        """The answer to the owner's own message counts until they saw it; the open question stays word for word."""
        self.prompt("How much does the image store cost?")
        self.reply("About two dollars a month.\nIt needs a bucket first.\nRUNNING: the images")
        self.report(self.unit("Move the images"), "blocked", "No bucket", owner="create the images bucket")
        self.report(self.unit("Read the logs"), "blocked", "The log server is down")
        text = self.prompt()
        self.assertRegex(self.listed(text)[2], rf"^- your answer of {AT} to the owner's own message may be unread$")
        self.assertEqual(self.order(text), inbox.WHOLE_LINE)
        self.reply("The store costs two dollars. The images wait for a bucket.\n"
                   "OWNER: create the images bucket? I recommend yes; default wait")
        rows = self.listed(self.finished("Fix the tax rounding"))
        self.assertEqual(rows[3], "Reported since, newest first (2):")       # what only waits for the owner is below
        self.assertRegex(rows[5], r" Read the logs: 1 unit \(1 blocked\)\. The log server is down \[")
        k = rows.index("Waits for the owner (2):")
        self.assertRegex(rows[k + 1], rf"^- asked {AT}, still open: OWNER: create the images bucket\? I recommend yes; "
                                      r"default wait$")
        self.assertRegex(rows[k + 2], rf"^- asked {AT}: create the images bucket$")

    def test_a_question_that_replaced_an_open_one_leaves_both_in_the_list(self):
        self.finished("Add a coupon field")
        self.reply("The field is in.\nOWNER: 10 or 20 percent off? I recommend 10; default 10")
        owner.parked("acme", "u1", "the spend cap: raise it to 60 dollars?", self.later(5))
        rows = self.listed(self.finished("Fix the tax rounding"))
        k = rows.index("Waits for the owner (2):")
        self.assertRegex(rows[k + 1], rf"^- asked {AT}, still open: OWNER: the spend cap: raise it to 60 dollars\?$")
        self.assertEqual(rows[k + 2],
                         "- asked before that, still open: OWNER: 10 or 20 percent off? I recommend 10; default 10")
        both = "the spend cap: raise it to 60 dollars? 10 or 20 percent off? I recommend 10; default 10"
        self.reply(f"The tax and the field are done.\nOWNER: {both}")
        rows = self.listed(self.finished("Shorten the footer"))
        self.assertTrue(rows[rows.index("Waits for the owner (1):") + 1].endswith(f"still open: OWNER: {both}"), rows)

    def test_a_question_or_a_step_brings_the_list_by_itself(self):
        """No request finished besides the wake's own, but something new waits for the owner."""
        page = self.unit("Ship the page")
        owner.parked("acme", page, "the spend cap: raise it to 60 dollars?", self.later(5))
        text = self.finished("Add a coupon field")
        self.assertEqual((self.goals(text), self.order(text)), (["Add a coupon field"], inbox.WHOLE_LINE))
        self.assertIn("Waits for the owner (1):", self.listed(text))
        self.reply("The field is in.\nOWNER: raise the cap to 60? I recommend yes; default no")
        self.prompt("Yes, raise it", after=5)
        self.reply("RUNNING: the page")
        self.unit("Write the page text", lin=page)              # the request goes on beside the step
        self.report(page, "blocked", "Needs a word", owner="approve the page text")
        self.prompt()
        self.reply("RUNNING: the page")                         # Main said nothing of the step it was shown
        text = self.finished("Fix the tax")
        self.assertEqual((self.goals(text), self.order(text)), (["Fix the tax"], inbox.WHOLE_LINE))
        self.assertRegex("\n".join(self.listed(text)), rf"\n- asked {AT}: approve the page text\n")
        owner.parked("acme", page, "approve the page text?", self.later(1))
        rows = self.listed(self.finished("Fix the header"))
        self.assertIn("Waits for the owner (1):", rows)         # one unit's step and question are one wait

    def test_steps_asked_before_the_owner_looked_are_only_counted(self):
        """They saw them then, and some projects hold dozens for weeks: Main's open question alone stays in full."""
        for what in ("create the bucket", "pay the invoice"):
            self.report(self.unit(f"Wait to {what}"), "blocked", "Waits", owner=what)
        self.prompt()
        self.reply("Two things wait for you.\nOWNER: create the bucket? I recommend yes; default wait")
        self.prompt("Later today.")
        self.reply("Fine.\nIt all waits.\nOWNER: create the bucket? I recommend yes; default wait")
        self.report(self.unit("Wait for the logo"), "blocked", "Waits", owner="send the logo")
        rows = self.listed(self.finished("Fix the tax rounding"))
        k = rows.index("Waits for the owner (4):")
        self.assertIn("still open: OWNER: create the bucket? I recommend yes; default wait", rows[k + 1])
        self.assertTrue(rows[k + 2].endswith(": send the logo"), rows)
        self.assertEqual(rows[k + 3], "- and 2 from before that: orche status --project acme")

    def test_a_turn_without_reports_that_the_owner_did_not_start_gets_the_list_too(self):
        """Claude Code's own turn for a finished background task, and a wake whose reports another turn took: their
        reply is the newest in the window as well."""
        self.finished("Add a coupon field", pr=41)
        self.reply("The coupon field is in (PR #41).\nDONE: coupon field")
        for text in (TASK_NOTE, inbox.WAKE_TEXT):
            with self.subTest(prompt=text):
                out = self.prompt(text, after=5)
                self.assertNotIn("## Inbox", out)
                self.assertEqual(self.goals(out), ["Add a coupon field"])
                self.assertEqual(self.order(out), inbox.WHOLE_LINE)
                self.assertIs(lineage.read_turn(MAIN)["owner"], False)
                self.reply("The coupon field is in (PR #41).\nDONE: coupon field")
        self.look()
        self.assertEqual(self.prompt(TASK_NOTE, after=5), "")           # nothing to tell again

    def busy_night(self, jobs, goal):
        """`jobs` requests finish, are told and not seen; then one more: (the text, its list, what it owes)."""
        for i in range(jobs):
            self.later(1)
            self.report(self.unit(f"Job {i} {goal}", pr=100 + i), summary="Result text " * 30)
        while inbox.pending(MAIN):
            self.prompt()
            self.reply("More is done.\nDONE: more")
        text = self.finished("The last job")
        self.assertLessEqual(len(text), inbox.BUDGET)
        rows = self.listed(text)
        self.assertLessEqual(len("\n".join(rows)), unseen.ROOM)
        return text, rows, lineage.read_turn(MAIN)["unseen"]

    def test_a_busy_night_names_every_finished_request(self):
        """The newest ones with their result, the others by goal and pull request, within the list's room."""
        text, rows, owed = self.busy_night(15, "for the shop")
        self.assertIn("Reported since, newest first (16):", rows)
        self.assertEqual(self.goals(text), ["The last job", *(f"Job {i} for the shop" for i in reversed(range(15)))])
        for i in range(15):
            self.assertEqual(sum(f" Job {i} for the shop:" in r and f"PR #{100 + i}" in r for r in rows), 1, i)
        self.assertTrue([r for r in rows if " The last job: 1 unit (1 done). Finished [acme-" in r], rows)
        self.assertTrue([r for r in rows if r.endswith(" Job 0 for the shop: 1 done, PR #100")], rows)
        self.assertFalse([r for r in rows if "more:" in r])
        self.assertEqual(owed["prs"], list(range(100, 115)))

    def test_a_list_too_long_to_name_them_all_says_how_many_more(self):
        _text, rows, owed = self.busy_night(40, "with a long goal line that goes on " * 3)
        self.assertIn("Reported since, newest first (41):", rows)
        shown = sum(" Job " in r for r in rows)
        self.assertGreater(shown, unseen.MAX_ROWS)
        self.assertIn(f"- and {40 - shown} more: orche status --project acme", rows)
        self.assertEqual(len(owed["prs"]), shown)               # only the named ones are owed

    def test_a_report_left_pending_for_size_is_not_told_by_that_turn(self):
        for i in range(60):
            self.report(self.unit(f"Job {i}"), summary="Result text " * 30)
            self.later(1)
        for same_turn in (False, True):         # also when a wake inside the turn reads the inbox again
            self.assertIn("left pending for size", self.prompt(same_turn=same_turn))
            oldest = min(inbox.pointer_time(p, x) for p, x in inbox.pending(MAIN))
            turn = lineage.read_turn(MAIN)
            self.assertEqual(units.parse_iso(turn["read" if same_turn else "at"]), oldest)

    def test_the_daily_brief_joins_the_whole_report(self):
        def daily():
            ptr = inbox.make("daily-brief", "orche", MAIN, "info", urgent=True, summary="daily brief: 1 landed")
            ptr["at"] = units.iso(self.later(1))
            inbox.write(ptr)
            return self.order(self.prompt())
        self.finished("Add a coupon field")
        self.reply("Done.\nDONE: coupon field")
        self.assertEqual(daily(), inbox.WHOLE_LINE + " " + inbox.DAILY_WHOLE)
        self.reply("All of it.\nDONE: all")
        self.look()
        self.assertEqual(daily(), inbox.REPORT_LINE + " " + inbox.DAILY_LINE)

    def test_staffs_errands_are_not_mains_to_tell(self):
        """Staff tells its errands: they are in no section, and a turn whose reply goes to Staff gets no list."""
        self.finished("Add a coupon field")
        self.reply("Done.\nDONE: coupon field")
        self.report(self.unit("Look up the weather", to=STAFF), frm=STAFF, summary="Sunny")
        self.unit("Draft a note", to=STAFF)
        with mock.patch.object(inbox, "_turn_errands", return_value=({"x": "item"}, True)):
            self.assertNotIn(unseen.TITLE, self.finished("Fix the tax rounding"))
        with mock.patch.object(dispatch, "_forward", return_value=True):
            self.reply("For Staff.\nDONE: rounding")
        text = self.finished("Rename the page")
        self.assertEqual(self.goals(text), ["Rename the page", "Fix the tax rounding", "Add a coupon field"])
        self.assertNotIn("Draft a note", text)

    def test_a_prompt_inside_a_turn_without_a_report_adds_nothing(self):
        self.finished("Add a coupon field")
        self.assertEqual(self.prompt(TASK_NOTE, same_turn=True), "")


class SeenTest(WindowCase):
    """What counts as seen: the owner's own prompt, or Orche's own unread dot gone again; and only of the newest
    reply, which stands for the ones above it when it told everything."""

    def setUp(self):
        super().setUp()
        self.prompt("Please do these tonight.")
        self.reply("RUNNING: the jobs")
        self.finished("Add a coupon field", pr=41)

    def told(self):
        self.reply("The coupon field is in (PR #41).\nDONE: coupon field")

    def still_unseen(self, minutes=30):
        """Whether the coupon field is listed again at the next wake."""
        return "Add a coupon field" in self.goals(self.finished("Fix the tax", minutes=minutes))

    def told_in_their_own_turn(self, goal):
        """A request finishes, the owner's own prompt takes its report in, Main's answer tells it and they write
        again: whether the next wake lists it once more."""
        self.later(5)
        self.report(self.unit(goal))
        self.prompt("What about the footer?")
        self.reply(f"The footer is next. {goal}: done.\nRUNNING: the footer")
        self.prompt("Good")
        self.reply("RUNNING: the footer")
        return goal in self.goals(self.finished(f"After {goal.lower()}"))

    # -- a look --
    def test_no_dot_where_orche_set_one_means_they_looked(self):
        self.told()
        self.assertTrue(self.dot)                                       # the Stop hook had it set
        self.look()
        self.assertFalse(self.still_unseen())
        self.assertIn("window seen project=acme by=look", self.events())

    def test_the_dot_still_on_means_not_seen(self):
        self.told()
        self.assertTrue(self.still_unseen())
        self.assertEqual(self.looks, 1)

    def test_a_dot_that_orche_did_not_set_after_that_reply_proves_nothing(self):
        """Orca was down when the newest reply ended: the mark on file is an older one."""
        self.told()
        self.finished("Fix the header")
        self.down = orca.OrcaError("no runtime", "runtime_unavailable")
        self.reply("The header and the coupon field are in (PR #41).\nDONE: two")
        self.down, self.looks = None, 0
        self.look()
        self.assertTrue(self.still_unseen())
        self.assertEqual(self.looks, 0)                                 # Orca is not even asked

    def test_orca_down_or_an_odd_answer_means_not_seen(self):
        self.told()
        self.down = orca.OrcaError("no runtime", "runtime_unavailable")
        self.assertTrue(self.still_unseen())
        self.assertIn("unseen: look at acme: OrcaError", self.hooks_log())
        self.down = None
        self.reply("The tax and the coupon field (PR #41).\nDONE: two")
        self.dot = None
        self.assertIn("Add a coupon field", self.goals(self.finished("Rename the page")))

    def test_no_time_left_in_the_hook_means_not_seen(self):
        self.told()
        self.look()
        with mock.patch.object(orca, "hook_deadline", return_value=time.monotonic()):
            self.assertTrue(self.still_unseen())
        self.assertEqual(self.looks, 0)

    def test_an_answer_to_the_owner_counts_until_they_type_or_look_later(self):
        """Orche sets no dot after the owner's own turn, so a missing one says nothing (they may have left right
        after asking): the answer is told again until they open the workspace after a later reply."""
        self.told()
        self.prompt("And the footer?")
        self.assertEqual(self.nudges[-1], ["nudge", "--read", "--", MAIN])          # they are here: the dot goes
        self.assertIsNone(self.marked())
        self.reply("The footer is next.\nIt takes an hour.\nRUNNING: the footer")
        unseen.mark("acme")                                             # a nudger of an earlier turn came late
        self.assertIn("to the owner's own message may be unread",
                      "\n".join(self.listed(self.finished("Fix the tax"))))
        self.assertEqual(self.looks, 0)
        self.reply("The footer takes an hour. The tax is fixed.\nDONE: tax")
        self.look()
        self.assertEqual(self.listed(self.finished("Fix the header")), [])

    def test_a_one_line_answer_to_the_owner_may_be_unread_too(self):
        self.told()
        self.prompt("Did the tax run?")
        self.reply("DONE: yes, at nine, with no error")
        self.assertIn("to the owner's own message may be unread", self.finished("Fix the header"))

    # -- typing --
    def test_an_answer_tells_the_reports_its_own_turn_took_in(self):
        """Unless something else is untold: then the next whole report tells them once more."""
        self.told()
        self.assertFalse(self.told_in_their_own_turn("Fix the tax"))
        self.reply("It is done.\nDONE: it")
        self.prompt("Wait")                                             # cut off with Esc, no report taken in
        self.assertFalse(self.told_in_their_own_turn("Fix the header"))
        self.reply("RUNNING: the jobs")                                 # this one told nothing of its report
        self.assertTrue(self.told_in_their_own_turn("Sort the menu"))
        self.reply("All of it.\nDONE: all")                             # the whole report closed the gap
        self.assertFalse(self.told_in_their_own_turn("Rename the page"))

    def test_typing_shows_they_saw_the_newest_reply(self):
        self.told()
        self.prompt("Thanks")
        self.assertTrue(self.typed)
        self.reply("RUNNING: the jobs")
        self.prompt("One more thing")                                   # after an answer of their own turn: no dot
        self.reply("RUNNING: one more thing")
        self.assertEqual(self.nudges.count(["nudge", "--read", "--", MAIN]), 1)
        self.assertFalse(self.still_unseen())

    def test_a_message_right_behind_a_reply_was_typed_before_it(self):
        self.told()
        self.prompt("One more thing", after=0)                          # Claude Code held it until the turn ended
        self.reply("It is on its way.\nRUNNING: one more thing")
        self.prompt("Good")                                             # that answer did not say what was above it
        self.reply("RUNNING: one more thing")
        self.assertTrue(self.still_unseen())

    def test_a_closing_line_on_top_of_an_unread_report_does_not_make_it_seen(self):
        self.told()
        self.prompt(TASK_NOTE)
        self.reply("RUNNING: the jobs")                                 # one line, against the order
        self.prompt("Good morning")
        self.reply("Good morning.\nNothing else happened.\nRUNNING: the jobs")
        self.assertTrue(self.still_unseen())

    def test_a_closing_line_alone_tells_nothing(self):
        """Main answered a finished request with one line and the owner looked, or even wrote: it is still untold."""
        self.reply("RUNNING: the other jobs")
        self.look()
        self.prompt("Good morning")
        self.reply("Good morning.\nWhat next?\nRUNNING: the jobs")
        self.prompt("Nothing")
        self.reply("RUNNING: the jobs")
        self.assertTrue(self.still_unseen())

    def test_a_reply_that_leaves_out_a_pull_request_does_not_tell_the_list(self):
        self.told()
        self.finished("Fix the tax", pr=42)
        self.reply("The tax is fixed (PR #42).\nDONE: tax")
        self.assertIn(" unseen=3 left_out=1\n", self.events())
        rows = self.listed(self.prompt(TASK_NOTE))
        self.assertEqual(sum("may be unread" in r for r in rows), 2)    # it did not take the other's place
        self.prompt("Good morning")
        self.reply("Good morning.\nWhat next?\nRUNNING: the jobs")
        self.prompt("Nothing")                                          # their answer told nothing of it either
        self.reply("Fine.\nBye.\nRUNNING: the jobs")
        self.assertEqual(self.goals(self.finished("Fix the header")),
                         ["Fix the header", "Fix the tax", "Add a coupon field"])
        self.reply("Header, tax (PR #42), coupon field (PR #41).\nDONE: three")
        self.prompt("Thanks")                                           # the whole report closed the gap
        self.reply("RUNNING: the jobs")
        self.assertEqual(self.listed(self.finished("Rename the page")), [])

    def test_a_list_that_failed_costs_neither_the_prompt_nor_the_report(self):
        self.told()
        with mock.patch.object(lineage, "waiting", side_effect=OSError("disk")):
            text = self.finished("Fix the tax")
        self.assertIn("status done", text)
        self.assertEqual(self.order(text), inbox.REPORT_LINE)
        self.assertIn("unseen: list for acme: OSError: disk", self.hooks_log())
        self.reply("The tax is fixed.\nDONE: tax")
        self.prompt("Thanks")
        self.reply("RUNNING: the jobs")
        self.assertIn("Add a coupon field", self.goals(self.finished("Rename the page")))

    def test_a_turn_that_took_reports_in_and_never_replied_told_nothing(self):
        self.told()
        for how in ("esc", "esc twice", "esc before a silent turn"):
            with self.subTest(how):
                self.finished(f"Job cut by {how}")                      # its report is out of the inbox now
                if how != "esc":
                    self.prompt(TASK_NOTE)
                if how.endswith("turn"):
                    self.reply("RUNNING: the jobs")
                self.prompt("What about the footer?")
                self.reply("It is next.\nIt takes an hour.\nRUNNING: the footer")
                self.prompt("Good")
                self.reply("RUNNING: the footer")
                self.assertIn(f"Job cut by {how}", self.goals(self.finished("Rename the page")))
                self.reply("All of it, with PR #41.\nDONE: all")

    def test_an_api_error_on_top_hides_the_report_above_it(self):
        self.told()
        self.finished("Fix the header")
        self.later(1)
        with mock.patch.dict(os.environ, {"ORCHE_SESSION": MAIN}):
            dispatch.handle_stop_failure({"cwd": str(self.repo), "session_id": "s1"})
        self.assertTrue(self.dot)
        self.look()
        self.assertTrue(self.still_unseen())

    def test_a_reply_that_went_to_staff_hides_the_report_above_it(self):
        self.told()
        with mock.patch.object(inbox, "_turn_errands", return_value=({"x": "item"}, True)):
            self.report(self.unit("Look up the weather", to=STAFF), frm=STAFF, summary="Sunny")
            self.prompt()
        with mock.patch.object(dispatch, "_forward", return_value=True):
            self.reply("Sunny all day.\nDONE: weather")
        self.look()                                                     # they saw Staff's answer on top
        text = self.finished("Fix the tax")
        self.assertEqual(self.goals(text), ["Fix the tax", "Add a coupon field"])
        self.assertEqual(sum("may be unread" in r for r in self.listed(text)), 1)       # the report, not that answer
        self.assertEqual((self.looks, unseen.read("acme").get("gap")), (0, None))

    def test_a_report_read_inside_a_seen_turn_is_not_listed_again(self):
        """A wake delivered into the running turn moves the turn's read time: its reply covers that report too."""
        self.later(5)
        self.report(self.unit("Fix the tax"), summary="Fixed")
        self.assertEqual(self.goals(self.prompt(same_turn=True)), ["Fix the tax", "Add a coupon field"])
        self.reply("Both are in (PR #41).\nDONE: both")
        self.look()
        self.assertEqual(self.listed(self.finished("Rename the page")), [])

    def test_a_message_typed_into_orches_turn_comes_first_and_is_answered_there(self):
        self.told()
        self.finished("Fix the tax")
        self.assertEqual(self.prompt("Hello?", same_turn=True), "")                 # no order over their words
        self.report(self.unit("Read the logs"), summary="Read")
        text = self.prompt("How much is the image store?", same_turn=True)
        self.assertEqual((self.listed(text), self.order(text)), ([], inbox.OWNER_LINE))
        turn = lineage.read_turn(MAIN)
        self.assertEqual((turn["owner"], turn["asked"], turn["staff_only"]), (False, True, False))
        self.reply("Two dollars a month, as PR #41 says.\nRUNNING: the jobs")
        self.prompt("Good morning", after=60)                           # they saw the answer, not the list's facts
        self.reply("RUNNING: the jobs")
        self.assertEqual(self.goals(self.finished("Rename the page")),
                         ["Rename the page", "Read the logs", "Fix the tax"])

    def test_before_the_first_record_the_owners_last_prompt_counts(self):
        window = guard.folder("acme") / unseen.WINDOW
        window.unlink()
        self.assertTrue(self.still_unseen())
        window.unlink(missing_ok=True)
        (guard.folder("acme") / "owner-seen").unlink()
        self.assertEqual(self.listed(self.finished("Rename the page")), [])

    def test_a_damaged_record_costs_neither_the_question_nor_the_prompt(self):
        window = guard.folder("acme") / unseen.WINDOW
        window.unlink()
        window.mkdir()                                                  # it can be neither read nor written
        self.reply("One thing.\nOWNER: ship it? I recommend yes; default yes")
        self.assertEqual(owner.open_ask("acme")["text"], "ship it? I recommend yes; default yes")
        self.assertIn("unseen: reply of acme: ", self.hooks_log())
        self.assertIn("## Inbox", self.finished("Fix the tax"))
        self.assertIn("status done", self.finished("Fix the header"))
        self.prompt("Good morning")
        self.assertTrue(self.typed)

    # -- prompts nobody typed --
    def test_a_prompt_main_scheduled_for_itself_is_not_the_owners_word(self):
        """Claude Code hands it over like typed text; only the Stop hook's list of the session's timers tells."""
        long = "Check the deploy and the queue.\n" + "Step by step. " * 90
        crons = [{"id": "a", "schedule": "23,53 * * * *", "prompt": "Check the merge queue."},
                 {"id": "b", "schedule": "0 9 * * *", "prompt": f"{long[:1000]}… [+{len(long) - 1000} chars]"}]
        self.reply("The coupon field is in (PR #41).\nDONE: coupon field", session_crons=crons)
        for text in ("Check the merge queue.", long):
            with self.subTest(text[:20]):
                out = self.prompt(text)
                self.assertFalse(self.typed)
                self.assertEqual(self.goals(out), ["Add a coupon field"])
                self.assertEqual(self.order(out), inbox.WHOLE_LINE)
                self.assertIs(lineage.read_turn(MAIN)["owner"], False)
                self.reply("The queue is empty. The coupon field is in (PR #41).\nDONE: coupon field")
        for text in ("Check the merge queue. Now.", long[:900], "Good morning"):
            with self.subTest(text[:30]):
                self.prompt(text)
                self.assertTrue(self.typed)
                self.reply("RUNNING: the jobs")                         # no list in the payload: the timers stay
        self.reply("RUNNING: the jobs", session_crons=[])               # cancelled, or fired for the last time
        self.prompt("Check the merge queue.")
        self.assertTrue(self.typed)

    def test_a_message_from_another_session_is_not_the_owners_word(self):
        self.told()
        self.prompt('<cross-session-message from="x">\nhello\n</cross-session-message>')
        self.assertFalse(self.typed)
        self.prompt('\n\n<pasted_content id="1">\nhello\n</pasted_content>')
        self.assertTrue(self.typed)


class HookScriptsTest(HookCase):
    """The two real hook scripts, with the files they leave behind."""

    def pointer(self, unit, summary):
        inbox.write(inbox.make(unit, BUILD, MAIN, "done", summary=summary, lineage=unit))

    def unit(self, goal):
        return brief.write(brief.Block("brief", {**FIELDS, "GOAL": goal}),
                           roster.Roster(registry.load()).member(BUILD), MAIN, "", timeout=0).unit

    def prompt(self, text, prompt_id):
        res = self.run_hook("report_inject.py", self.payload("prompt.json", prompt=text, prompt_id=prompt_id),
                            ORCHE_SESSION=MAIN)
        self.assertEqual(res.returncode, 0, res.stderr)
        return res.stdout

    def stop(self, text, **over):
        res = self.run_hook("dispatch_relay.py", self.payload("stop.json", last_assistant_message=text, **over),
                            ORCHE_SESSION=MAIN)
        self.assertEqual(res.returncode, 0, res.stderr)

    def window(self, ended=None):
        """window.json; `ended`: first move its newest reply's end that many seconds into the past."""
        path = self.home / "flow" / "acme" / "window.json"
        data = json.loads(path.read_text())
        if ended:
            then = units.iso(units.now() - dt.timedelta(seconds=ended))
            data["unread"] = [{**u, "end": then} for u in data["unread"]]
            data["reply"]["end"] = then
            path.write_text(json.dumps(data))
        return data

    def test_an_answer_a_first_and_a_second_report(self):
        self.prompt("Please do two things.", "p1")
        stamp = self.home / "flow" / "acme" / "owner-seen"
        a_minute_ago = time.time() - 60
        os.utime(stamp, (a_minute_ago, a_minute_ago))
        self.stop("Two jobs are out.\nBuild has both.\nRUNNING: two jobs")
        self.pointer(self.unit("Add a coupon field"), "Coupon field added")
        out = self.prompt(inbox.WAKE_TEXT, "p2")
        self.assertIn("to the owner's own message may be unread", out)
        self.assertTrue(out.rstrip("\n").endswith(inbox.WHOLE_LINE), out)
        self.stop("The coupon field is in.\nDONE: coupon field",
                  session_crons=[{"id": "a", "prompt": "Check the queue."}])
        data = self.window()
        self.assertEqual((data["reply"]["by"], data["reply"]["tells"], len(data["unread"])), ("orche", True, 1))
        before = stamp.stat().st_mtime
        for n, text in enumerate((TASK_NOTE, "Check the queue.")):      # neither is the owner's word
            self.assertTrue(self.prompt(text, f"p3{n}").rstrip("\n").endswith(inbox.WHOLE_LINE))
            self.assertEqual(stamp.stat().st_mtime, before)
            self.assertNotIn("looked", self.window())
        data = self.window(ended=60)
        self.prompt("Thanks", "p4")
        self.assertGreater(stamp.stat().st_mtime, before)
        after = self.window()
        self.assertEqual((after["looked"], after["since"], after["unread"]),
                         (data["reply"]["end"], data["reply"]["turn"], []))

    def test_a_main_moved_to_the_background_keeps_its_window_and_a_copy_has_none(self):
        """`/bg` and `←` on an empty prompt move the conversation the owner reads to a background session that keeps
        Main's name; `/fork` copies it to one with another name."""
        self.pointer(self.unit("Add a coupon field"), "Coupon field added")
        job = {"ORCHE_SESSION": "main-other", "CLAUDE_JOB_DIR": "/tmp/job"}
        for name, seen in (("main-acme ⑂ try it", False), (MAIN, True)):
            with self.subTest(name=name):
                (self.root / "t.jsonl").write_text(json.dumps({"type": "custom-title", "customTitle": name}) + "\n")
                res = self.run_hook("report_inject.py", self.payload("prompt.json", prompt=inbox.WAKE_TEXT,
                                                                     prompt_id="p1"), **job)
                self.assertEqual((res.returncode, "Coupon field added" in res.stdout), (0, seen), res.stderr)
                res = self.run_hook("dispatch_relay.py", self.payload(
                    "stop.json", last_assistant_message="The coupon field is in.\nDONE: coupon field"), **job)
                self.assertEqual((res.returncode, (self.home / "flow" / "acme" / "window.json").exists()), (0, seen))
        self.assertEqual(self.window()["reply"]["by"], "orche")
