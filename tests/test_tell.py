"""News for the owner that no unit of this project reported (`addons.note(tell=True)`, R-ADDON-5): Main's reply has to
tell it, and it counts as unseen until a reply did. On the clock and the hooks of test_unseen.WindowCase."""
from unittest import mock

import support  # noqa: F401 - puts lib/ on sys.path
from orche import addons, inbox
from orche.flow import lineage, unseen
from test_unseen import MAIN, WindowCase

NEWS = "Coupons are live on the other machine (PR #7).\n\nDONE: coupons"


class TellTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.prompt("Good night.")
        self.reply("RUNNING: nothing here")

    def note(self, summary="acme: its Main there replied", body=NEWS, **kw):
        path = addons.note("acme", "peer", summary, body=body, tell=True, **{"urgent": True, **kw})
        self.assertTrue(path)
        return path

    def test_the_whole_reply_is_shown_with_the_order_to_tell_it(self):
        self.note(body=NEWS + "\n" + "x" * 3000)
        text = self.prompt()
        self.assertIn("- unit addon-peer · from addon-peer · status info · URGENT\n"
                      "  TELL THE OWNER what is new in it\n", text)
        self.assertIn(NEWS + "\n" + "x" * 3000 + "\n", text)
        self.assertEqual(self.order(text), inbox.REPORT_LINE + " " + inbox.TELL_LINE)
        self.assertEqual(lineage.read_turn(MAIN)["tell"], 1)

    def test_a_closing_line_alone_goes_back_once(self):
        self.note()
        self.prompt()
        self.reply("RUNNING: nothing here")
        self.assertEqual(self.events().count("main sent back project=acme tag=RUNNING lines=1 unseen=1\n"), 1)
        self.assertTrue(unseen.read("acme")["gap"])            # told nothing of it even then

    def test_what_a_reply_told_is_carried_over_until_the_owner_saw_it(self):
        self.note()
        self.prompt()
        self.reply("Coupons are live on the other machine.\nDONE: coupons")
        self.assertNotIn("main sent back", self.events())
        self.note(body="The tax fix is live.\nDONE: tax")
        text = self.prompt(after=60)
        self.assertRegex(self.listed(text)[2], r"^- your report of .* may be unread: this reply takes its place")
        self.assertEqual(self.order(text), inbox.WHOLE_LINE + " " + inbox.TELL_LINE)
        self.reply("Coupons and the tax fix are live there.\nDONE: both")
        self.look()
        self.finished("Shorten the footer")
        self.assertNotIn("tell", lineage.read_turn(MAIN))

    def test_what_no_reply_told_is_listed_again(self):
        """The turn that was shown it ended by Esc or an API error, or with a closing line alone even when sent back."""
        self.note(summary="acme: [there · 09:12 · a result]")
        self.prompt()                                           # no Stop hook ran for this turn
        path = unseen.read("acme")["news"][0]["path"]
        text = self.finished("Shorten the footer")
        self.assertIn(f"acme: [there · 09:12 · a result]: read {path}", "\n".join(self.listed(text)))
        self.assertEqual(self.order(text), inbox.WHOLE_LINE)
        self.assertEqual(lineage.read_turn(MAIN)["unseen"]["n"], 2)      # the finished request and the news
        self.reply("RUNNING: nothing here")
        self.assertIn(path, self.finished("Rename the plan page"))
        self.reply("RUNNING: nothing here")
        self.prompt("Is the footer short?")
        self.reply("RUNNING: nothing here")                             # one line to the owner told no news either
        self.assertIn(path, self.finished("Move the logo"))
        self.reply("Coupons are live on the other machine, the footer is short, the page renamed.\nDONE: three")
        self.assertNotIn(path, self.finished("Sort the menu"))

    def test_the_owners_turn_tells_what_it_was_shown_and_leaves_the_rest_listed(self):
        self.note(summary="the first")
        self.prompt()                                           # ended by Esc
        self.note(summary="the second", quiet=True)
        self.prompt("How is it going there?")
        self.reply("The tax fix is live there.\nRUNNING: nothing here")
        self.assertEqual([n["what"] for n in unseen.read("acme")["news"]], ["the first"])
        self.note(summary="the third", quiet=True)
        self.prompt("Is the logo up?")
        self.reply("Yes.")                                      # one line about something else
        self.assertEqual([n["what"] for n in unseen.read("acme")["news"]], ["the first", "the third"])

    def test_a_quiet_one_wakes_nobody_and_comes_with_the_owners_next_message(self):
        before = len(self.nudges)
        path = self.note(quiet=True, urgent=False)
        self.assertEqual([a for a in self.nudges[before:] if "--unread" not in a], [])
        self.assertTrue(path.is_file())
        text = self.prompt("How is it going there?")
        self.assertIn(NEWS, text)
        self.assertIn(inbox.TELL_LINE, self.order(text))
        self.assertFalse(path.exists())                        # read: a caller sees it is gone

    def test_each_note_of_an_add_on_wakes_main_not_only_the_first(self):
        """Its notes share one unit name, revision and status, which between units means the same report again."""
        for n in range(3):
            before = len(self.nudges)
            self.note(summary=f"note {n}", body=f"news {n}\nDONE: {n}")
            self.assertEqual(len(self.nudges), before + 1, n)
        self.assertFalse([p for _x, p in inbox.pending(MAIN) if p.get("quiet") or p.get("repeat")])

    def test_more_than_fits_waits_for_the_next_prompt_and_nothing_is_lost(self):
        for n in range(40):
            self.note(summary=f"note {n:02d} " + "s" * 60, body=f"news {n:02d}\nDONE: {n}")
        seen = []
        for _round in range(4):
            text = self.prompt()
            here = [n for n in range(40) if f"news {n:02d}" in text or f"note {n:02d} " in text]
            self.assertEqual((lineage.read_turn(MAIN).get("tell", 0), len(unseen.read("acme").get("news") or [])),
                             (len(here), min(len(here), unseen.MAX_NEWS)))       # what waits was not shown yet
            seen += here
            self.reply("What is new there.\nRUNNING: nothing here")
        self.assertEqual(sorted(seen), list(range(40)))
        self.assertEqual(inbox.pending(MAIN), [])

    def test_a_note_that_is_gone_while_main_reads_its_inbox_costs_nothing_else(self):
        """An add-on replaced it between the reading of the inbox and its end."""
        gone = self.note(summary="replaced")
        report = self.report(self.unit("Shorten the footer"), summary="Footer short")
        with mock.patch.object(inbox, "fit", side_effect=lambda items, *a, _fit=inbox.fit, **k:
                               (_fit(items, *a, **k), gone.unlink(missing_ok=True))[0]):
            text = self.prompt()
        self.assertIn("Footer short", text)
        self.assertFalse(report.exists())

    def test_an_ordinary_note_is_as_before(self):
        addons.note("acme", "demo", "2 things to look at", body="- one\n- two", urgent=True)
        text = self.prompt()
        self.assertEqual(self.order(text), inbox.REPORT_LINE)
        self.assertNotIn("TELL THE OWNER", text)
        self.reply("RUNNING: nothing here")
        self.assertNotIn("main sent back", self.events())


if __name__ == "__main__":
    import unittest
    unittest.main()
