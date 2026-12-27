"""The owner's pictures go with the brief (lib/orche/pictures.py): `orche dispatch` copies them out of Main's own
session file into the unit folder, and the brief's header names them."""
import base64
import datetime as dt
import json
import os

from test_cmd_dispatch import BODY, GIFT, CmdDispatchBase

from orche import pictures
from orche.flow import lineage

NOW = dt.datetime.now(dt.timezone.utc)


def image(data, media="image/png"):
    return {"type": "image", "source": {"type": "base64", "media_type": media, "data": base64.b64encode(data).decode()}}


class PicturesTest(CmdDispatchBase):
    def setUp(self):
        super().setUp()
        self.talk = self.home / "claude" / "projects" / "-p" / "sess-1.jsonl"
        self.talk.parent.mkdir(parents=True)
        self.talk.write_text("")

    def row(self, *ids, ago=1, queued=False, media="image/png", mark=b""):
        """The owner's message with these pictures, `ago` minutes ago; `queued`: typed while Main was working."""
        blocks = [{"type": "text", "text": "look " + " ".join(f"[Image #{n}]" for n in ids)}]
        blocks += [image(b"picture %d" % n + mark, media) for n in ids]
        body = ({"type": "attachment", "attachment": {"type": "queued_command", "prompt": blocks, "imagePasteIds": list(ids)}}
                if queued else {"type": "user", "imagePasteIds": list(ids), "message": {"role": "user", "content": blocks}})
        at = (NOW - dt.timedelta(minutes=ago)).isoformat().replace("+00:00", "Z")
        with open(self.talk, "a") as fh:
            fh.write(json.dumps({"timestamp": at, "isSidechain": False, **body}, separators=(",", ":")) + "\n")

    def turn(self, ago):
        """The turn that runs started `ago` minutes ago (the prompt hook's record)."""
        lineage.write_turn("main-acme", True, [], at=NOW - dt.timedelta(minutes=ago))

    def dispatch(self, *bodies, **env):
        known = {p.name for p in self.units_dir().iterdir()} if self.units_dir().exists() else set()
        res = self.orche("dispatch", stdin="\n---\n".join(bodies), CLAUDE_CONFIG_DIR=str(self.home / "claude"),
                         **{"CLAUDE_CODE_SESSION_ID": "sess-1", **env})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        new = sorted((p for p in self.units_dir().iterdir() if p.name not in known), key=lambda p: p.stat().st_mtime_ns)
        return res.stdout, new

    def files(self, unit):
        return {p.name: p.read_bytes() for p in (unit / "pictures").iterdir()} if (unit / "pictures").exists() else {}

    def last_dispatch(self, ago):
        """Main dispatched something `ago` minutes ago."""
        path = self.home / "sessions" / "main-acme.dispatched.json"
        path.parent.mkdir(exist_ok=True)
        path.write_text("{}")
        at = (NOW - dt.timedelta(minutes=ago)).timestamp()
        os.utime(path, (at, at))

    def test_the_pictures_of_the_request_go_with_the_brief(self):
        self.row(1, 2)
        out, [unit] = self.dispatch(BODY)
        self.assertEqual(self.files(unit), {"rev1-image1.png": b"picture 1", "rev1-image2.png": b"picture 2"})
        self.assertIn(f"\npictures from the owner (look at the ones this brief is about): {unit}/pictures/rev1-image1.png, "
                      f"{unit}/pictures/rev1-image2.png\n", (unit / "BRIEF.md").read_text())
        self.assertIn("(rev 1, deliverer-started); the owner's pictures 1, 2 go with it\n", out)

    def test_a_message_typed_while_main_was_working_counts_too(self):
        self.row(3, queued=True, media="image/jpeg")
        out, [unit] = self.dispatch(BODY)
        self.assertEqual(self.files(unit), {"rev1-image3.jpg": b"picture 3"})
        self.assertIn("; the owner's picture 3 goes with it\n", out)

    def test_a_picture_goes_once_and_waits_for_the_next_dispatch(self):
        self.row(1, ago=50)
        self.last_dispatch(40)
        self.row(2, ago=30)             # two turns ago; nothing was dispatched since
        self.turn(5)
        _out, [unit] = self.dispatch(BODY)
        self.assertEqual(list(self.files(unit)), ["rev1-image2.png"])
        self.assertEqual(self.files(self.dispatch(GIFT)[1][0]), {})

    def test_a_second_dispatch_in_the_same_turn_gets_them_too(self):
        self.row(1, ago=5)
        self.turn(4)            # the prompt hook writes its record a moment after the message
        self.dispatch(BODY)
        self.assertEqual(list(self.files(self.dispatch(GIFT)[1][0])), ["rev1-image1.png"])

    def test_a_stop_does_not_use_up_a_picture(self):
        """"This is wrong, stop it" with a screenshot; the brief it belongs to comes a turn later."""
        _out, [unit] = self.dispatch(BODY)
        self.last_dispatch(60)
        self.row(4, ago=50)
        self.turn(49)
        out, _none = self.dispatch(f"STOP {unit.name} the owner said so")
        self.assertNotIn("picture", out)
        self.turn(1)
        self.assertEqual(list(self.files(self.dispatch(GIFT)[1][0])), ["rev1-image4.png"])

    def test_a_first_dispatch_that_only_stops_uses_up_nothing(self):
        _out, [unit] = self.dispatch(BODY)
        os.unlink(self.home / "sessions" / "main-acme.dispatched.json")
        self.row(4, ago=50)
        self.turn(49)
        self.dispatch(f"STOP {unit.name} the owner said so")
        self.turn(1)
        self.assertEqual(list(self.files(self.dispatch(GIFT)[1][0])), ["rev1-image4.png"])

    def test_a_block_that_names_pictures_gets_only_those(self):
        self.row(1, ago=3000)
        self.row(2, 3)
        out, units = self.dispatch(BODY.replace("GOAL      ", "GOAL      as in [Image #1]: "),
                                   GIFT.replace("GOAL      ", "GOAL      [Image #3] and [Image #2]: "))
        self.assertEqual([list(self.files(u)) for u in units], [["rev1-image1.png"], ["rev1-image2.png", "rev1-image3.png"]])
        self.assertIn("block 1: ", out)
        self.assertIn("; the owner's picture 1 goes with it\n", out)
        self.assertIn("; the owner's pictures 2, 3 go with it\n", out)

    def test_an_old_picture_one_block_names_is_not_another_ones(self):
        self.row(1, ago=3000)
        self.row(2)
        _out, units = self.dispatch(BODY.replace("GOAL      ", "GOAL      [Image #1] "), GIFT)
        self.assertEqual([list(self.files(u)) for u in units], [["rev1-image1.png"], ["rev1-image2.png"]])

    def test_a_number_used_again_means_the_newest(self):
        """Claude Code counts from 1 again when the session is reopened."""
        self.row(1, ago=900, mark=b" old")
        self.row(1, mark=b" new")
        _out, [unit] = self.dispatch(BODY.replace("GOAL      ", "GOAL      [Image #1] "))
        self.assertEqual(self.files(unit), {"rev1-image1.png": b"picture 1 new"})

    def test_a_named_picture_that_is_not_there_is_said(self):
        out, [unit] = self.dispatch(BODY.replace("GOAL      ", "GOAL      [Image #7] "))
        self.assertIn("; [Image #7] is not in this conversation: the worker does not see it\n", out)
        self.assertNotIn("pictures from the owner", (unit / "BRIEF.md").read_text())

    def test_a_changed_brief_brings_its_own_and_keeps_the_first(self):
        self.row(1)
        _out, [unit] = self.dispatch(BODY)
        self.turn(0)
        self.row(1, ago=-1, mark=b" second")
        self.dispatch(f"AMEND {unit.name} rev 2\nSUPERSEDES rev 1: owner: still wrong\nGOAL Smaller")
        self.assertEqual(self.files(unit), {"rev1-image1.png": b"picture 1", "rev2-image1.png": b"picture 1 second"})
        text = (unit / "BRIEF.md").read_text()
        self.assertIn(f"{unit}/pictures/rev1-image1.png, {unit}/pictures/rev2-image1.png\n", text)
        self.assertEqual(pictures.new(unit, 1), [unit / "pictures" / "rev2-image1.png"])

    def test_a_picture_of_yesterday_goes_only_when_it_is_named(self):
        self.row(20, ago=60 * 12 + 5)
        self.row(21)
        _out, [unit] = self.dispatch(BODY)
        self.assertEqual(list(self.files(unit)), ["rev1-image21.png"])

    def test_at_most_ten_go(self):
        for n in range(1, 13):
            self.row(n, ago=30 - n)
        _out, [unit] = self.dispatch(BODY)
        self.assertEqual(sorted(self.files(unit)), sorted(f"rev1-image{n}.png" for n in range(3, 13)))

    def test_nothing_here_keeps_a_brief_from_going_out(self):
        with open(self.talk, "a") as fh:
            fh.write('{"type":"user","imagePasteIds":[1],"message":\n')                                    # cut short
            fh.write('{"type":"user","imagePasteIds":[1],"timestamp":"x","message":{"content":"text"}}\n')
            fh.write('{"type":"user","imagePasteIds":null,"message":{"content":[{"type":"image"}]}}\n')
            fh.write('{"type":"attachment","attachment":["imagePasteIds"]}\n')
            fh.write('{"type":"user","imagePasteIds":[9],"timestamp":"2099-01-01T00:00:00Z","message":{"content":'
                     '[{"type":"image","source":{"media_type":"image/png","data":null}}]}}\n')
        self.row(2, media="image/svg+xml")          # no kind of picture a worker can look at
        self.row(5)
        rows = (({}, "bad rows before a good one"), ({"CLAUDE_CODE_SESSION_ID": "gone"}, "no file"),
                ({"CLAUDE_CODE_SESSION_ID": "*"}, "no session id"), ({"CLAUDE_CODE_SESSION_ID": ""}, "no session"))
        for n, (env, name) in enumerate(rows):
            out, [unit] = self.dispatch(BODY.replace("coupon", f"coupon{n}"), **env)
            self.assertEqual(list(self.files(unit)), [] if env else ["rev1-image5.png"], name)
            self.assertEqual("picture" in out, not env, name)
            os.unlink(self.home / "sessions" / "main-acme.dispatched.json")

    def test_only_main_carries_the_owners_pictures(self):
        self.row(1)
        _out, [unit] = self.dispatch(BODY.replace("TO        build", "TO        feat-acme-checkout"), ORCHE_SESSION="div-acme-build")
        self.assertEqual(self.files(unit), {})
