"""A long list of standing orders is cut to what the task needs (runs/orders.py): a one-shot call picks the numbers,
the worker's prompt carries those orders, BRIEF.md keeps every one, and any failure leaves the whole list.

The fake `claude` answers pick n with pick.<n> (kept with its call under picks/) and a worker's call as in
test_resume.py.
"""
import json
import re
from unittest import mock

import support
from orche import brief, registry, roster, runs
from orche.runs import history, orders
from test_resume import TALK, ResumeCase

PICK = r'''d="{d}"
if grep -qx -- --system-prompt-file "$d/argv.txt"; then
  mkdir -p "$d/picks"; n=$(ls "$d/picks"/*.argv 2>/dev/null | wc -l | tr -d " ")
  cp "$d/argv.txt" "$d/picks/$n.argv"; cp "$d/stdin.txt" "$d/picks/$n.stdin"; cp system.md "$d/picks/$n.system"
  rm -f "$d/exit" "$d/reply.json" "$d/sleep"
  if [ -f "$d/pick.$n" ]; then cp "$d/pick.$n" "$d/reply.json"; else echo 1 > "$d/exit"; fi
  if [ -f "$d/pick-do.$n" ]; then sh "$d/pick-do.$n"; fi
  exit 0
fi
'''
STEPS = "\n## Add-on: tracker\nFor every task:\n1. Take the issue.\n2. Name it in every commit.\n9. Close it.\n"
HEAD = "# STANDING ORDERS: acme\n\n<!-- one order is one numbered line -->\n\n"
TAIL = "\n## Enforcement\n\n| class | seen |\n| --- | --- |\n| lint | 3 |\n"


def order(n):
    return f"{n}. Order {n} about area {n}: " + "the owner decided this and it stays so. " * 10


def listed(count):
    return HEAD + "\n".join(order(n) for n in range(1, count + 1)) + "\n" + TAIL


def told(text):
    """The numbers of the orders in a prompt."""
    return [int(n) for n in re.findall(r"^(\d+)\. Order", text, re.M)]


class CutTest(support.TempHomeCase):
    def test_only_the_orders_that_were_not_picked_go(self):
        text = orders.cut(listed(4), {1, 3})
        self.assertEqual(told(text), [1, 3])
        self.assertEqual(text, listed(4).replace(order(2) + "\n", "").replace(order(4) + "\n", ""))

    def test_an_order_goes_or_stays_with_the_indented_lines_under_it(self):
        text = listed(4).replace("\n3. ", "\n   and never on a Friday\n\ta tab\n3. ")
        self.assertIn("never on a Friday", orders.cut(text, {2}))
        self.assertEqual(orders.cut(text, {1, 3}), orders.cut(listed(4), {1, 3}))

    def test_an_add_ons_own_steps_are_no_orders(self):
        """dispatch.standing_text puts the add-ons' text behind the orders."""
        text = listed(4) + STEPS
        self.assertEqual(orders.numbers(text), {1, 2, 3, 4})
        self.assertEqual(orders.cut(text, {4}), orders.cut(listed(4), {4}) + STEPS)

    def test_nothing_picked_means_all_stay(self):
        self.assertEqual(orders.cut(listed(4), None), listed(4))


class OrdersCase(ResumeCase):
    LONG = listed(40)       # about 17 KB

    def setUp(self):
        super().setUp()
        self.action(PICK.format(d=self.fake) + TALK.format(d=self.fake))

    def long(self, standing=LONG):
        fields = {"TO": "div-acme-build", "GOAL": "Add coupon field", "SCOPE": "src/**", "CONTEXT": "none", "ACCEPT": "works",
                  "VERIFY": "true", "TIMEBOX": "20m", "FORBID": "merge", "REPORT": "status", "TIER": "standard"}
        return brief.write(brief.Block("brief", fields), roster.Roster(registry.load()).member("div-acme-build"), "main-acme",
                           standing, timeout=0).unit

    def picks(self, n, result, **kw):
        (self.fake / f"pick.{n}").write_text(json.dumps({
            "type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "result": result,
            "total_cost_usd": 0.05, "stop_reason": "end_turn", "usage": {"input_tokens": 2, "output_tokens": 30}, **kw}))

    def asked(self):
        folder = self.fake / "picks"
        return [((folder / f"{i}.argv").read_text().splitlines(), (folder / f"{i}.stdin").read_text(),
                 (folder / f"{i}.system").read_text()) for i in range(len(list(folder.glob("*.argv"))))]

    def ran(self, unit, n=0, total=0.4):
        self.answer(n, "STATUS: blocked\nx", total)
        code, out, err = self.orche("run", unit)
        self.assertEqual(code, 0, out + err)
        return self.calls()[-1]


class PickTest(OrdersCase):
    def test_the_worker_gets_the_picked_orders_and_the_place_of_the_others(self):
        unit = self.long()
        path = self.units_dir() / unit / "BRIEF.md"
        before = path.read_bytes()
        self.picks(0, "[1, 7, 33]")
        _resumed, stdin = self.ran(unit)
        self.assertEqual(told(stdin), [1, 7, 33])
        self.assertIn("## Enforcement\n", stdin)            # what is no numbered order stays
        self.assertIn(f"3 of the project's 40 standing orders were picked for this task. Every order is in {path}", stdin)
        self.assertIn("GOAL      Add coupon field\n", stdin)
        self.assertEqual(path.read_bytes(), before)
        self.assertRegex(self.events(), rf"orders picked unit={unit} kept=3 of=40 usd=0.05 s=\d+\n")

    def test_the_pick_is_one_small_call_that_sees_the_task_and_every_order(self):
        unit = self.long()
        self.picks(0, "[1]")
        self.ran(unit)
        [(argv, stdin, system)] = self.asked()
        self.assertEqual([argv[argv.index(f) + 1] for f in ("--model", "--effort", "--max-turns", "--tools")],
                         ["claude-opus-5-6", "low", "1", ""])
        self.assertEqual(told(system), list(range(1, 41)))
        self.assertTrue(stdin.startswith("TASK for div-acme-build\n"), stdin[:60])
        self.assertIn("GOAL      Add coupon field\n", stdin)
        self.assertEqual(told(stdin), [])

    def test_the_system_text_is_the_same_for_every_task_so_the_next_pick_reads_it_from_the_cache(self):
        for n, goal in enumerate(("Add coupon field", "Fix the total")):
            self.picks(n, "[1]")
            unit = self.long()
            if n:
                self.amend(unit, GOAL=goal, standing=self.LONG)
            self.ran(unit, n)
        (_a, one, system), (_b, two, again) = self.asked()
        self.assertEqual(system, again)
        self.assertNotEqual(one, two)

    def test_only_orders_are_picked_from(self):
        unit = self.long(self.LONG.rstrip() + "\n" + STEPS)
        self.picks(0, "[7]")
        _resumed, stdin = self.ran(unit)
        self.assertIn("1 of the project's 40 standing orders", stdin)
        self.assertIn(STEPS.strip(), stdin)
        self.assertNotIn("Take the issue", self.asked()[0][2])

    def test_a_short_list_is_not_picked_from(self):
        unit = self.long(listed(20))
        _resumed, stdin = self.ran(unit)
        self.assertEqual((told(stdin), self.asked()), (list(range(1, 21)), []))
        self.assertNotIn("were picked for this task", stdin)

    def test_any_failure_leaves_every_order(self):
        rows = (("exit 1", None, {}), ("prose", "I would pick the first one.", {}), ("nothing", "[]", {}),
                ("unknown numbers", "[900, 901]", {}), ("no numbers", '["a", null, {"b": 1}]', {}),
                ("an error", "[1]", {"is_error": True}))
        for n, (name, result, kw) in enumerate(rows):
            if result is not None:
                self.picks(n, result, **kw)
            _resumed, stdin = self.ran(self.long(), n)
            self.assertEqual(told(stdin), list(range(1, 41)), name)
            self.assertNotIn("were picked for this task", stdin, name)
        self.assertEqual((self.home / "logs" / "hooks.log").read_text().count("the worker gets every one"), len(rows))

    def test_a_pick_that_breaks_does_not_break_the_run(self):
        real = orders.headless.run

        def run(call, *args, **kw):
            if call.context == "blank":
                raise OSError("no space left")
            return real(call, *args, **kw)
        with mock.patch.object(orders.headless, "run", run):
            _resumed, stdin = self.ran(self.long())
        self.assertEqual(told(stdin), list(range(1, 41)))

    def test_numbers_are_read_from_a_reply_with_words_around_them(self):
        unit = self.long()
        self.picks(0, 'Here they are:\n```json\n[1, "7", 900]\n```')
        self.assertEqual(told(self.ran(unit)[1]), [1, 7])

    def test_the_call_counts_as_spend_but_not_as_a_run(self):
        unit = self.long()
        self.picks(0, "[1]")
        self.ran(unit)
        self.assertEqual([(h["kind"], h["status"], h["cost_usd"], h["model"]) for h in self.history()],
                         [("orders", "done", 0.05, "claude-opus-5-6"), ("work", "blocked", 0.4, "claude-opus-5-6")])
        self.assertEqual(history.runs_of("acme", unit, None), 1)

    def test_a_stop_during_the_pick_starts_no_worker(self):
        unit = self.long()
        self.picks(0, "[1]")
        marker = runs.run_dir("acme") / f"{unit}.stop"
        (self.fake / "pick-do.0").write_text(f"mkdir -p '{marker.parent}'\necho owner > '{marker}'\n")
        self.orche("run", unit)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.run_record(unit)["stop_reason"], "stopped")


class GoOnTest(OrdersCase):
    def test_a_changed_brief_tells_only_the_orders_the_conversation_lacks(self):
        unit = self.long()
        for n, (picked, new) in enumerate((("[1, 3]", [1, 3]), ("[1, 5]", [5]), ("[3]", []))):
            if n:
                self.amend(unit, standing=self.LONG)
            self.picks(n, picked)
            resumed, stdin = self.ran(unit, n, 0.4 + n / 10)
            self.assertEqual((resumed is not None, told(stdin)), (n > 0, new))
        self.assertEqual(self.progress(unit)["session"]["orders"], [1, 3, 5])

    def test_the_same_revision_asks_nothing(self):
        unit = self.long()
        self.picks(0, "[1, 3]")
        self.ran(unit)
        _resumed, stdin = self.ran(unit, 1, 0.5)
        self.assertEqual((len(self.asked()), told(stdin)), (1, []))
        self.assertEqual(self.progress(unit)["session"]["orders"], [1, 3])

    def test_a_list_that_grew_long_tells_the_new_orders_the_task_needs(self):
        unit = self.long(listed(20))
        self.ran(unit)
        self.assertIsNone(self.progress(unit)["session"]["orders"])     # it has every one of them
        self.amend(unit, standing=self.LONG)
        self.picks(0, "[2, 33]")
        self.assertEqual(told(self.ran(unit, 1, 0.5)[1]), [33])
        self.assertEqual(self.progress(unit)["session"]["orders"], [*range(1, 21), 33])

    def test_a_conversation_that_cannot_go_on_starts_over_with_the_orders_it_had(self):
        unit = self.long()
        self.picks(0, "[1, 3]")
        self.ran(unit)
        (self.fake / "mute.1").write_text("")
        (self.fake / "code.1").write_text("1")
        self.answer(1, "", 0.4, is_error=True, subtype="error_during_execution", num_turns=0, usage={})
        self.answer(2, "STATUS: blocked\nx", 0.3)
        self.orche("run", unit)
        resumed, stdin = self.calls()[-1]
        self.assertEqual((resumed, told(stdin), len(self.asked())), (None, [1, 3], 1))
