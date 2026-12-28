"""Main's kept replies (lib/orche/flow/replies.py, R-VIS-8): `flow/<p>/replies.jsonl`, one JSON row for each reply the
Stop hook of Main's window saw, for a reader outside that window. The hook runs as Claude Code runs it."""
import json
import os
from unittest import mock

import support  # noqa: F401 - puts lib/ on sys.path
from orche import units
from orche.flow import replies
from test_hooks import HookCase


class KeptReplyTest(HookCase):
    def path(self):
        return self.home / "flow" / "acme" / "replies.jsonl"

    def rows(self):
        return [json.loads(ln) for ln in self.path().read_text().splitlines()] if self.path().exists() else []

    def turn(self, **record):
        path = self.home / "sessions" / "main-acme.turn.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"owner": False, "lineages": [], "at": None, "started": None, **record}))

    def stop(self, text, session="main-acme", cwd=None):
        res = self.run_hook("dispatch_relay.py", self.payload("stop.json", last_assistant_message=text,
                                                              cwd=str(cwd or self.repo)), ORCHE_SESSION=session)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_each_reply_of_main_is_one_row_with_who_asked_and_what_it_closes_with(self):
        self.turn()
        self.stop("The build runs.\n\nRUNNING: build")
        self.turn(owner=True)
        self.stop("\ucfe0\ud3f0 \uc644\ub8cc.\n\nDONE: \ucfe0\ud3f0")
        rows = self.rows()
        self.assertEqual([(r["by"], r["tag"], r["asks"], r["text"]) for r in rows],
                         [("orche", "RUNNING", False, "The build runs.\n\nRUNNING: build"),
                          ("owner", "DONE", False, "\ucfe0\ud3f0 \uc644\ub8cc.\n\nDONE: \ucfe0\ud3f0")])
        self.assertEqual({r["project"] for r in rows}, {"acme"})
        self.assertLess(rows[0]["at"], rows[1]["at"])
        self.assertRegex(rows[0]["at"], r":\d\d\.\d{6}[+-]")      # finer than a second: a reader's cursor
        self.assertTrue(all(units.parse_iso(r["at"]) for r in rows))

    def test_a_question_is_new_once(self):
        self.turn()
        for text in ("OWNER: ship it?", "Still building.\nOWNER: ship it?", "OWNER: which colour?"):
            self.stop(text)
        self.assertEqual([r["asks"] for r in self.rows()], [True, False, True])

    def test_it_says_whether_it_stands_for_all_before_it(self):
        """What the owner has not seen was listed to that turn (R-VIS-7), and the reply names all its pull requests."""
        at = units.iso(units.now())
        for unseen, text in (({"n": 2, "prs": [41]}, "The coupon field is in (PR #41).\nDONE: it"),
                             ({"n": 2, "prs": [41]}, "The coupon field is in.\nDONE: it"),
                             ({"n": 0, "prs": []}, "RUNNING: PR #41"),
                             (None, "Two lines.\nRUNNING: x")):
            self.turn(at=at, **({"unseen": unseen} if unseen else {}))
            self.stop(text)
        self.assertEqual([r["whole"] for r in self.rows()], [True, False, False, False])

    def test_an_answer_to_words_written_into_a_turn_orche_started_is_the_owners(self):
        """The owner, or a relay of their words, wrote while Main worked on a report: the reply answers them."""
        self.turn(owner=False, asked=True)
        self.stop("The cart is broken since noon.\nRUNNING: the fix")
        self.assertEqual([r["by"] for r in self.rows()], ["owner"])

    def test_only_main_in_its_own_window(self):
        self.stop("OWNER: approve", session="div-acme-build", cwd=self.root / "acme-build")
        self.assertEqual(self.rows(), [])

    def test_secrets_are_masked_and_a_long_reply_is_cut(self):
        self.turn()
        self.stop("password = hunter2-hunter2\nRUNNING: x")
        self.stop("a" * (replies.TEXT_MAX + 50) + "\nRUNNING: x")
        first, second = self.rows()
        self.assertNotIn("hunter2", first["text"])
        self.assertEqual((len(second["text"]), second["cut"], first.get("cut")), (replies.TEXT_MAX, True, None))
        self.assertEqual(os.stat(self.path()).st_mode & 0o077, 0)      # the owner's alone


class KeepTest(support.TempHomeCase):
    def path(self):
        return self.home / "flow" / "acme" / "replies.jsonl"

    def keep(self, n):
        replies.keep("acme", "orche", "RUNNING", f"reply {n}", False)

    def texts(self):
        return [json.loads(ln)["text"] for ln in self.path().read_text().splitlines()]

    def test_the_file_is_cut_back_to_the_newest_now_and_then(self):
        self.assertGreaterEqual(replies.MOST, 2 * replies.KEEP)    # now and then, not with every reply
        for n in range(replies.MOST):
            self.keep(n)
        inode = self.path().stat().st_ino
        self.assertEqual(len(self.texts()), replies.MOST)      # appended to: who follows the file reads on
        self.keep(replies.MOST)
        self.assertNotEqual(self.path().stat().st_ino, inode)
        self.assertEqual(self.texts(), [f"reply {n}" for n in range(replies.MOST + 1 - replies.KEEP, replies.MOST + 1)])

    def test_a_line_separator_of_unicode_inside_a_reply_breaks_no_row(self):
        for n in range(replies.MOST):
            self.keep(n)
        replies.keep("acme", "orche", "RUNNING", "one\u2028two\u0085three\u2029four\x0bfive", False)
        rows = [json.loads(ln) for ln in self.path().read_text().split("\n") if ln]
        self.assertEqual((len(rows), rows[0]["text"], rows[-1]["text"][:7]),
                         (replies.KEEP, f"reply {replies.MOST + 1 - replies.KEEP}", "one\u2028two"))

    def test_a_row_cut_short_by_a_crash_costs_only_itself(self):
        self.keep(1)
        with open(self.path(), "a") as fh:
            fh.write('{"project": "acme", "at": "2026')
        self.keep(2)
        lines = self.path().read_text().splitlines()
        self.assertEqual((json.loads(lines[0])["text"], json.loads(lines[-1])["text"]), ("reply 1", "reply 2"))

    def test_a_failure_is_a_log_line(self):
        with mock.patch.object(replies.os, "open", side_effect=OSError("disk full")):
            self.keep(1)
        self.assertIn("replies: acme: OSError: disk full", (self.home / "logs" / "hooks.log").read_text())


if __name__ == "__main__":
    import unittest
    unittest.main()
