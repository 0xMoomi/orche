"""The kill gate (lib/orche/killgate.py): a session ends only the programs it started."""
import json
import os
import re
import signal
import subprocess
import sys
import time
import unittest
import uuid
from unittest import mock

import support
from orche import killgate, procs, shell

RID = "acme-fix-20261226-1@5"
WORKER = ("ORCHE_SESSION=div-acme-build", f"ORCHE_RUN_ID={RID}")
MAIN = ("ORCHE_SESSION=main-acme",)


def row(pid, ppid, args, env=(), pgid=None):
    return procs.Proc(pid, ppid, pgid or pid, args, env, 1.0)


# One machine: Orca with Main's window, a run that Main dispatched (the worker), another project's run.
TABLE = [
    row(1, 0, "/sbin/launchd"),
    row(100, 1, "/Applications/Orca.app/Contents/MacOS/Orca"),
    row(101, 100, "/Applications/Orca.app/Contents/Frameworks/Orca Helper.app/Contents/MacOS/Orca Helper daemon"),
    row(110, 101, "claude --permission-mode bypassPermissions --name main-acme", MAIN),
    row(111, 110, "node /w/acme/node_modules/.bin/vite --port 5000", MAIN),
    row(112, 1, "node /w/acme/api.js", MAIN),
    row(113, 110, "python3 /x/orche/hooks/env_read_gate.py", MAIN),
    row(120, 1, "python3 /x/orche/bin/orche.py run acme-fix-20261226-1", MAIN),
    row(130, 120, "claude -p --model claude-opus-5-6", WORKER),
    row(150, 130, "python3 /x/orche/hooks/env_read_gate.py", WORKER),
    row(160, 1, "node /w/build/node_modules/.bin/next dev --port 3000", WORKER),
    row(161, 160, "/bin/sh -c next dev", None),
    row(162, 1, "python3 -m pytest tests/test_cart.py", WORKER),
    row(163, 1, "claude -p say hello", WORKER),
    row(165, 130, "/bin/zsh -c sleep 99", None),
    row(166, 165, "sleep 99", None),
    row(121, 1, "python3 /x/orche/bin/orche.py run beta-x-1"),
    row(170, 1, "node /w/beta/node_modules/.bin/next dev --port 3001",
        ("ORCHE_SESSION=div-beta-build", "ORCHE_RUN_ID=beta-x-1@9")),
    row(171, 1, "node /w/beta/server.js"),
    row(180, 1, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
]
LISTEN = {"3000": [160], "3001": [170], "3002": [160]}      # port: who listens there
CLIENTS = {"3002": [180]}                                   # port: who is connected to it


class KillCase(unittest.TestCase):
    """`reason` on that machine, seen from the worker's hook; `asked` keeps the lookups it ran."""

    def setUp(self):
        self.asked, self.table, self.comm = [], TABLE, {}      # comm: a program's name when its command line has another
        self.enter(mock.patch.object(shell, "RUNNER", self.run_fake))
        self.enter(mock.patch.object(procs, "table", lambda timeout=None: self.table))
        self.enter(mock.patch.dict(os.environ, {"ORCHE_RUN_ID": RID, "USER": "sam", "HOME": "/Users/sam"}))
        self.sees(150)

    def enter(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def sees(self, pid):
        self.enter(mock.patch.object(killgate, "HERE", lambda: pid))

    def run_fake(self, argv, *, timeout, input, env=None, cwd=None):
        self.asked.append(list(argv))
        out = {"pgrep": self.pgrep, "lsof": self.lsof, "fuser": self.fuser}[argv[0]](argv[1:])
        if out is None:
            return shell.Result(2, "", "usage", argv)
        return shell.Result(0 if out else 1, "".join(f"{p}\n" for p in sorted(out)), "", argv)

    def pgrep(self, args):
        """BSD's: options end at the first pattern, every later word is one more pattern; never an ancestor."""
        full = exact = parent = None
        while args and args[0].startswith("-") and len(args[0]) > 1:
            opt, args = args[0], args[1:]
            if opt[1] in "uP" and len(opt) > 2:     # `-P160`: the value in the same word
                opt, args = opt[:2], [opt[2:], *args]
            for ch in opt[1:]:
                if ch in "uP":
                    if ch == "P" and not args[0].isdigit():
                        return None
                    parent, args = (int(args[0]) if ch == "P" else parent), args[1:]
                elif ch not in "fxln":
                    return None
                full, exact = full or ch == "f", exact or ch == "x"
        up, pid, table = set(), killgate.HERE(), self.table or TABLE
        while pid > 0:
            up.add(pid)
            pid = next(p.ppid for p in table if p.pid == pid)
        hit = set()
        for p in table:
            text = p.args if full else self.comm.get(p.pid) or os.path.basename(p.args.split()[0])
            if p.pid not in up and (parent is None or p.ppid == parent) and (
                    not args or any((re.fullmatch if exact else re.search)(a, text) for a in args)):
                hit.add(p.pid)
        return hit

    def lsof(self, args):
        self.assertTrue(any(a.startswith("-") and "t" in a for a in args), args)
        ports = re.findall(r":(\d+)", " ".join(args))
        if not ports:
            return None
        clients = {} if "-sTCP:LISTEN" in args else CLIENTS
        return {pid for p in ports for pid in LISTEN.get(p, []) + clients.get(p, [])}

    def fuser(self, args):
        self.assertFalse([a for a in args if re.match(r"-[a-z]*[ks]|--kill|--silent", a)], args)
        return set(LISTEN.get(args[-1].split("/")[0], []))

    def reason(self, command, session="div-acme-build", tool="Bash"):
        return killgate.reason(tool, {"command": command}, session)

    def refused(self, *commands, **kw):
        for command in commands:
            with self.subTest(refused=command):
                self.assertTrue(str(self.reason(command, **kw)).startswith("[orche] "), self.reason(command, **kw))

    def passes(self, *commands, **kw):
        for command in commands:
            with self.subTest(passes=command):
                self.assertIsNone(self.reason(command, **kw))


class ByNameTest(KillCase):
    def test_a_pattern_that_also_hits_others_is_refused(self):
        """`next dev` runs for this worker and for another project's: neither ends, and the reason says how many
        others, which programs, and how to end only one's own."""
        text = self.reason('pkill -f "next dev"')
        self.assertIn("this would end 1 program that this session did not start (node). ", text)
        self.assertIn("`kill <its pid>`", text)     # macOS hides who started Apple's own programs
        self.assertIn("echo $!", text)
        self.assertNotIn("/w/beta", text)       # a command line can hold a secret: names only
        self.refused("pkill node", "pkill -x node", "killall node", "killall -9 node", 'killall "Google Chrome"',
                     "sudo pkill -f 'next dev'", "timeout 5 pkill -f 'next dev'", "cd /x && pkill -f 'next dev' || true",
                     "if pkill -f 'next dev'; then echo gone; fi", "/usr/bin/pkill -f 'next dev'")

    def test_a_pattern_that_hits_only_its_own_programs_passes(self):
        """Its own: what carries the run's tag, and what such a program started (161 hides its environment)."""
        self.passes("pkill -f test_cart.py", "pkill -f /w/build/", "pkill -f 'port 3000'", "pkill -f '^/bin/sh -c next'",
                    "pkill -x sleep",      # what its claude runs now, though macOS hides that environment
                    "killall pytest_that_is_not_there", "pkill -f nothing_runs_with_this_name")

    def test_the_words_after_the_pattern_are_patterns_on_macos(self):
        """What closed every window on 2026-12-25: `-u` and the user's name counted as patterns."""
        self.table = TABLE + [row(190, 1, "/bin/zsh /Users/sam/.zshrc", ())]
        self.refused('pkill -f "test_cart.py" -u "$USER"', "pkill -f test_cart.py -u ${USER}")
        self.assertEqual(self.asked[-1], ["pgrep", "-f", "test_cart.py", "-u", "sam"])
        self.passes('pkill -u "$USER" -f test_cart.py')

    def test_the_signal_is_not_part_of_the_search(self):
        self.passes("pkill -9 -f test_cart.py", "pkill -KILL -f test_cart.py", "pkill -SIGTERM -f test_cart.py",
                    "pkill --signal KILL -f test_cart.py", "pkill --signal=KILL -f test_cart.py")
        self.assertEqual(self.asked, [["pgrep", "-f", "test_cart.py"]] * 5)
        self.passes("pkill -P160", "pkill -USR1 -P 160")      # a parent, not a signal
        self.assertEqual(self.asked[5:], [["pgrep", "-P160"], ["pgrep", "-P", "160"]])
        self.refused("pkill -P1 -f node")

    def test_linux_reads_a_signal_anywhere_macos_only_first(self):
        self.enter(mock.patch.object(killgate, "BSD", False))
        self.passes("pkill -f test_cart.py -9", "pkill -f test_cart.py -TERM")
        self.assertEqual(self.asked, [["pgrep", "-f", "test_cart.py"]] * 2)
        self.enter(mock.patch.object(killgate, "BSD", True))
        self.reason("pkill -f test_cart.py -9")
        self.assertEqual(self.asked[-1], ["pgrep", "-f", "test_cart.py", "-9"])

    def test_what_pkill_only_prints_or_asks_is_not_part_of_the_search(self):
        """Linux: `pkill -c` counts and `-e` tells; `pgrep -c` would print a number that is no pid. `-q 5` is a value
        for the signal there and silence for `pgrep`. macOS: `-I` asks; after the pattern these are patterns."""
        self.enter(mock.patch.object(killgate, "BSD", False))
        self.refused("pkill -c -f 'next dev'", "pkill -cf 'next dev'", "pkill --count -f 'next dev'",
                     "pkill -f 'next dev' -c",
                     "pkill -q 5 -f test_cart.py", "pkill --queue 5 -f test_cart.py", "pkill -efq 5 test_cart.py")
        self.asked.clear()
        self.passes("pkill -ef test_cart.py", "pkill -e -c -f test_cart.py", "pkill --echo --count -f test_cart.py",
                    "pkill -9 -ecf test_cart.py", "pkill -f test_cart.py -e")
        self.assertEqual(self.asked, [["pgrep", "-f", "test_cart.py"]] * 5)
        self.asked.clear()
        self.reason("pkill -ucecil -f x")
        self.assertEqual(self.asked, [["pgrep", "-ucecil", "-f", "x"]])     # a value, not letters
        self.enter(mock.patch.object(killgate, "BSD", True))
        self.asked.clear()
        self.reason("pkill -I -f test_cart.py")
        self.reason("pkill -If test_cart.py -I -e")
        self.assertEqual(self.asked, [["pgrep", "-f", "test_cart.py"], ["pgrep", "-f", "test_cart.py", "-I", "-e"]])

    def test_a_program_under_another_name_in_its_command_line(self):
        """`killall postgres` ends `postgres: writer` as well: the system knows it by its own name."""
        self.table = TABLE + [row(191, 1, "zq: writer (1)"), row(192, 1, "/w/build/zr.x", WORKER)]
        self.comm = {191: "zq.x"}
        self.refused("killall zq.x", "kill $(pidof zq.x)")
        self.passes("killall zqxx", "killall zr.x", "killall 'zq (x'")

    def test_signal_zero_ends_nothing(self):
        self.passes("pkill -0 -f 'next dev'", "killall -0 node", "kill -0 100", "kill -s 0 100")

    def test_every_program_of_a_user_or_a_terminal_is_refused(self):
        self.refused("pkill -u sam", "killall -u sam", "pkill -f .", "pkill -v -f test_cart.py")

    def test_the_words_a_variable_stands_for(self):
        """A variable the same command sets is read; one nobody can read is refused, except the parent of -P."""
        self.passes("T=test_cart.py; pkill -f \"$T\"", "T=test_cart.py && pkill -f ${T}")
        self.refused("T='next dev'; pkill -f \"$T\"", "pkill -f \"$PATTERN\"", "pkill -f $(cat name.txt)")
        self.assertIn("could not tell", self.reason("pkill -f \"$PATTERN\""))
        for command in ("T=test_cart.py; T=$(cat name.txt); pkill -f $T", "T=\"test_cart$(cat name.txt)\"; pkill -f $T"):
            self.assertIn("could not tell", self.reason(command), command)
        self.passes("pkill -P $SERVER_PID", "pkill -TERM -P \"$!\"", "pkill -P $$ -f node", "pkill -P$SERVER_PID",
                    "pkill --parent $PID", "pkill -F dev.pid", "pkill -g $(cat dev.pid)")
        self.refused("pkill -P 1 -f node")

    def test_what_the_shell_says_about_itself_is_read(self):
        """`$(pwd)`, `$(whoami)` and `$(id -u)` say what $PWD, $USER and $UID do."""
        self.enter(mock.patch.object(os, "getcwd", lambda: "/w/build"))
        self.passes('pkill -f "$(pwd)/node_modules"', "pkill -f `pwd`/node_modules", "R=$(pwd); pkill -f $R/node_modules")
        self.assertEqual(self.asked, [["pgrep", "-f", "/w/build/node_modules"]] * 3)
        self.reason('pkill -u "$(whoami)" -f x; pkill -u $(id -un) -f x; pkill -u $(id -u) -f x')
        self.assertEqual([a[2] for a in self.asked[3:]], ["sam", "sam", str(os.getuid())])
        self.assertIn("could not tell", self.reason('cd /w/beta && pkill -f "$(pwd)/node_modules"'))

    def test_a_variable_set_with_export_or_local_is_read(self):
        for way in ("export", "local", "declare -r", "readonly", "typeset"):
            self.passes(f"{way} P=3000; lsof -ti:$P | xargs kill", f"f() {{ {way} P=test_cart.py; pkill -f $P; }}; f")
            self.refused(f"{way} P=3001; lsof -ti:$P | xargs kill", f"{way} P=$(pgrep -f 'next dev'); kill $P")
            self.assertIn("1 program", self.reason(f"{way} P=3001; lsof -ti:$P | xargs kill"))
        self.passes("if true; then P=3000; lsof -ti:$P | xargs kill; fi", "f() { P=3000; lsof -ti:$P | xargs kill; }; f")

    def test_braces_are_read_as_the_shell_expands_them(self):
        for ports, check in (("{3000..3001}", self.refused), ("{3000,3001}", self.refused), ("{3003..3010} 3000", self.passes),
                             ("300{0,3}", self.passes)):
            check(f"for p in {ports}; do lsof -ti:$p | xargs kill -9 2>/dev/null; done", f"npx kill-port {ports}")
        self.refused("kill $(lsof -ti:{3000,3001})", "lsof -ti:{3001..3003} | xargs kill", "killall {node,vite}")
        self.passes("kill $(lsof -ti:{3000,3003})", "pkill -f 'test_cart.{1,2}py'")      # a pattern's own braces
        self.assertIn("could not tell", self.reason("for p in {3000..3999}; do lsof -ti:$p | xargs kill; done"))
        self.assertIn("could not tell", self.reason("npx kill-port {3000..3999}"))

    def test_a_loop_over_plain_words_is_read_word_by_word(self):
        self.refused("for p in 3000 3001; do lsof -ti:$p | xargs kill -9 2>/dev/null; done",
                     "for t in test_cart.py 'next dev'; do pkill -f \"$t\"; done")
        self.passes("for p in 3000 3003; do lsof -ti:$p | xargs kill -9 2>/dev/null; done",
                    "for t in test_cart.py test_none.py; do pkill -f \"${t}\"; done")
        self.assertIn("could not tell", self.reason("for t in $NAMES; do pkill -f \"$t\"; done"))

    def test_a_lookup_that_fails_is_refused(self):
        """Only a machine too busy to answer is worth a second try: the rest fails the same way again."""
        text = self.reason("pkill -Z -f test_cart.py")
        self.assertIn("could not tell", text)
        self.assertNotIn("once more", text)
        with mock.patch.object(shell, "RUNNER", lambda argv, **kw: shell.Result(procs.TIMED_OUT, "", "", argv)):
            for command in ("pkill -f test_cart.py", "lsof -ti:3000 | xargs kill"):
                self.assertIn("once more", self.reason(command))
        self.table = None
        for command in ("pkill -f test_cart.py", "killall node"):
            self.assertIn("once more", self.reason(command))

    def test_a_port_lsof_cannot_read_is_no_free_port(self):
        """`lsof` ends with 1 for a port nobody holds and for words it cannot read; only its text tells them apart."""
        for err, want in (("lsof: unacceptable port specification in: -i :x\nlsof 4.91\n", "could not tell"),
                          ("lsof: WARNING: can't stat() fuse file system /run/user/1000/doc\n", ""), ("", "")):
            with mock.patch.object(shell, "RUNNER", lambda argv, **kw: shell.Result(1, "", err, argv)):
                self.assertIn(want, self.reason("lsof -ti:x | xargs kill") or "")
                self.assertEqual(bool(want), self.reason("lsof -ti:x | xargs kill") is not None, err)
        self.assertIn("could not tell", self.reason("lsof -ti:$(cat .port) | xargs kill"))
        self.assertIn("could not tell", self.reason("kill $(pgrep -f \"$(cat name.txt)\")"))
        self.passes("pgrep -P $(cat dev.pid) | xargs kill", "kill $(pgrep -P \"$(cat dev.pid)\")")


class ByLookupTest(KillCase):
    def test_pids_from_a_lookup_are_checked(self):
        for form in ("kill $({})", "kill -9 `{}`", "{} | xargs kill", "{} | xargs -r kill -9", "{} | xargs -I{{}} kill {{}}",
                     "for p in $({}); do kill $p; done", "P=$({}); kill $P", "{} | while read p; do kill \"$p\"; done",
                     "{} | head -1 | xargs kill", "kill -TERM $({} | head -1)", "{} | xargs -I % kill -9 %",
                     "{} | xargs -I % sh -c 'kill %'", "kill \"$({})\"", "xargs kill <<< \"$({})\"",
                     "while read -r p; do kill $p; done < <({})", "while read p; do kill $p; done <<< \"$({})\"",
                     "mapfile -t P < <({}); kill \"${{P[@]}}\"", "readarray -t P <<< \"$({})\"; kill ${{P[*]}}",
                     "read -r P <<< \"$({})\"; kill $P", "P=($({})); kill \"${{P[@]}}\"", "({}) | xargs kill",
                     "{{ {}; true; }} | xargs kill", "for i in 1 2; do {}; done | sort -u | xargs kill -9",
                     "local P=$({}); kill $P", "function stop {{ kill $({}); }}; stop",
                     "function stop {{ P=$({}); kill $P; }}; stop",
                     "P=$({}); echo $P | xargs kill", "P=$({}); Q=\"$P\"; kill $Q", "P=5; P=$({}); kill $P",
                     "P=\"\"; P+=\" $({})\"; kill $P", "P=$({}); Q=($P); kill \"${{Q[@]}}\"", "cat <({}) | xargs kill",
                     "kill $(sort <({}) | uniq)", "kill $(echo $({}))", "eval \"kill $({})\"", "bash -c \"kill $({})\"",
                     "trap \"kill $({})\" EXIT", "{} | sh -c 'xargs kill'", "{} | tee /tmp/l | xargs kill",
                     "while :; do kill $P; P=$({}); done", "P=`{}`\nif [ -n \"$P\" ]; then\n  kill $P\nfi"):
            self.refused(form.format("pgrep -f 'next dev'"), form.format("pidof node"), form.format("lsof -ti :3001"))
            self.passes(form.format("pgrep -f test_cart.py"), form.format("lsof -ti:3000"), form.format("cat dev.pid"))

    def test_a_lookup_may_print_its_pids_on_one_line(self):
        for out in ("160,171\n", "160 171\n", "160 node\n171 node\n"):
            with mock.patch.object(shell, "RUNNER", lambda argv, **kw: shell.Result(0, out, "", argv)):
                self.assertIn("1 program", self.reason("kill $(pgrep -f x)"), out)

    def test_a_loop_that_looks_up_ports_feeds_the_kill_after_it(self):
        for ports, check in (("3000 3001", self.refused), ("3000 3003", self.passes)):
            check(f"for p in {ports}; do lsof -ti:$p; done | xargs kill -9",
                  f"kill $(for p in {ports}; do lsof -ti:$p; done)")

    def test_a_port_is_its_listeners_when_the_command_says_so(self):
        """`lsof -ti :3002` lists the browser connected to the worker's own server too."""
        self.refused("lsof -ti :3002 | xargs kill")
        self.assertIn("-sTCP:LISTEN", self.reason("lsof -ti :3002 | xargs kill"))      # the way that ends the server only
        self.passes("lsof -ti tcp:3002 -sTCP:LISTEN | xargs kill",
                    "lsof -i :3002 | grep LISTEN | awk '{print $2}' | xargs kill -9",
                    "P=$(lsof -i :3002 | grep LISTEN | awk '{print $2}'); kill $P")
        self.refused("lsof -nP -iTCP:3002 -sTCP:LISTEN; lsof -ti:3002 | xargs kill")    # said of another lookup

    def test_a_question_about_one_program_names_no_other(self):
        """A loop that asks `lsof` where each program runs before it ends it: it counts where the pids come from."""
        self.passes("for p in $(pgrep -f test_cart.py); do lsof -a -p $p -d cwd -Fn | grep -q /w && kill $p; done",
                    "kill $(pgrep -f test_cart.py | while read p; do lsof -a -p $p -d cwd -Fn | grep -q /w && echo $p; done)",
                    *(f"kill $(pgrep -f test_cart.py | while read p; do lsof {asks} | grep -q w && echo $p; done)" for asks in
                      ('-p "$p"', "-p$p", "-Fn -p ${p}", "-ap $p -d cwd", "-Pan -p $p -i", "-a -d cwd -p$p")))
        self.refused("for p in $(pgrep -f 'next dev'); do lsof -a -p $p -d cwd -Fn | grep -q /w && kill $p; done",
                     "kill $(lsof -t -p $p -i :3001)",       # that or the port: `-a` asks for both
                     "kill $(lsof -t -p$p -d cwd)", "kill $(lsof -t -p $p /w)", "kill $(lsof -t -p)",
                     "kill $(lsof -a -p $p -i :$PORT -t)", "kill $(lsof -t -i :$PORT)")

    def test_the_parent_that_a_lookup_names_is_checked(self):
        self.refused("pkill -P $(pgrep -f 'next dev')", "for p in $(pgrep -f 'next dev'); do pkill -P $p; done",
                     "P=$(lsof -ti:3001); pkill -TERM -P $P")
        self.passes("pkill -P $(pgrep -f test_cart.py)", "pkill -P $(cat dev.pid)", "P=$(lsof -ti:3000); pkill -P $P")

    def test_a_script_made_of_pids_and_piped_into_a_shell(self):
        self.refused("pgrep -f 'next dev' | sed 's/^/kill /' | sh", "ps aux | awk '{print \"kill \" $2}' | bash")
        self.passes("pgrep -f test_cart.py | sed 's/^/kill /' | bash", "echo 'kill 160' | sh")

    def test_other_ways_to_end_a_port(self):
        self.refused("pnpm exec kill-port 3001", "yarn exec kill-port 3001", "killall --user sam", "killall -o 1h --user sam",
                     "fuser -k 3001/tcp", "npx kill-port 3001", "npx --yes kill-port 3000 3001", "bunx kill-port 3001",
                     "pnpm dlx kill-port 3001", "npm exec -- kill-port@2 3001", "kill-port 3001", "npx kill-port 3000,3001")
        self.passes("fuser -k 3000/tcp", "fuser -k -TERM 3000/tcp", "npx kill-port 3000", "fuser 3001/tcp",
                    "npx kill-port --port 3000,3003",
                    "npm run kill-port", "yarn kill-port")     # a script of the project's own: not read

    def test_a_silent_fuser_is_asked_aloud(self):
        for command in ("fuser -ks 3001/tcp", "fuser --kill --silent 3001/tcp", "fuser -k -s -TERM 3001/tcp"):
            self.assertIn("1 program", self.reason(command), command)

    def test_pids_read_off_ps_are_refused_with_the_checked_way(self):
        for command in ("ps aux | grep test_cart | grep -v grep | awk '{print $2}' | xargs kill -9",
                        "kill $(ps aux | grep '[t]est_cart' | awk '{print $2}')", "ps -u $UID -o pid,args | xargs kill",
                        "ps -U 501 -o pid= | xargs kill", "ps -u $(id -u) -o pid= | xargs kill", "ps -eopid,args | xargs kill",
                        "ps -u sam -o pid=,comm= | xargs kill", "ps -t ttys001 -o pid= | xargs kill"):
            self.assertRegex(self.reason(command), r"Run the list alone, .* `kill <pid> <pid>`.* `pkill -f ")
        self.passes("kill -- -$(ps -o pgid= -p $PID | tr -d ' ')", "ps -o pid= --ppid $$ | xargs kill",
                    "kill $(ps -o ppid= 160)", "kill $(ps -o pgid= $(cat dev.pid))", "kill $(ps -fp $PID -o ppid=)",
                    "ps -p160 -o ppid= | xargs kill")      # about one program the session knows: no list

    def test_looking_without_ending_passes(self):
        self.passes("pgrep -fl 'next dev'", "lsof -i :3001", "ps aux | grep node", "kill $PID; sleep 1; pgrep -f 'next dev'",
                    "kill $PID; ps aux | grep 'next dev'", "echo \"left: $(pgrep -f 'next dev')\"; kill $PID",
                    "N=$(ps aux | grep -c 'next dev'); echo $N; kill $PID", "N=$(pgrep -f 'next dev' | wc -l); kill $PID",
                    "pgrep -f 'next dev' | xargs ps -o args= -p; kill $PID", "P=$(pgrep -f 'next dev'); kill -0 $P",
                    "pgrep -f 'next dev' | while read l; do echo $l; done; kill $PID",
                    "[ -z \"$(lsof -ti:3001)\" ] && kill $PID",
                    "bash -c 'pgrep -f \"next dev\" | while read l; do echo $l; done; kill 160'",
                    "trap 'for p in $(pgrep -f \"next dev\"); do echo $p; done; kill 160' EXIT")


class ByPidTest(KillCase):
    def test_a_pid_the_session_names_passes(self):
        self.passes("kill 160", "kill -9 171", "kill $PID", "kill $!", "kill %1", "kill $(cat dev.pid)", "kill -l",
                    "kill -- -160", "kill 99999", "npm run dev & echo $! > dev.pid; kill $(cat dev.pid)", "kill -1 160")

    def test_a_program_that_says_it_is_anothers_is_not_ended_by_its_pid(self):
        """Its tag is readable: another run's (170), Main's server (111). One without a tag may be the run's own (161,
        macOS hides it) or the owner's (171)."""
        for pid in (170, 111, 112):
            self.assertIn("1 program", self.reason(f"kill {pid}"), pid)
            self.refused(f"kill -9 160 {pid}", f"kill -- -{pid}")
        self.table = TABLE + [row(195, 1, "node /w/build2/x.js", ("ORCHE_SESSION=div-acme-build", "ORCHE_RUN_ID=acme-y-1@3"))]
        self.refused("kill 195")        # the same division's other worker

    def test_orca_orche_and_other_claude_sessions_are_never_ended(self):
        for pid in (100, 101, 110, 120, 130):
            self.assertIn(str(pid), self.reason(f"kill {pid}"))
            self.refused(f"kill -9 {pid}", f"kill 160 {pid}", f"kill -- -{pid}")
        self.passes("kill 163")     # a claude this run started for a test
        self.refused("pkill claude", "pkill -f orche.py", "killall Orca")

    def test_every_program_at_once_is_refused(self):
        self.refused("kill -9 -1", "kill -- -1", "kill -TERM -1", "kill -s KILL -1")


class MachineTest(KillCase):
    def test_stopping_the_machine_is_refused(self):
        self.refused("sudo shutdown -h now", "reboot", "halt", "sudo poweroff", "systemctl reboot", "wsl.exe --shutdown",
                     "wsl --terminate Ubuntu", "wsl.exe -t Ubuntu", "taskkill.exe /F /IM node.exe", "taskkill /im node.exe")
        self.assertIn("whole machine", self.reason("reboot"))
        for command in ("cmd.exe /c wsl --shutdown", 'powershell.exe -NoProfile -Command "wsl --shutdown"',
                        "powershell.exe Restart-Computer -Force", "pwsh.exe -c 'Stop-Computer'"):
            self.assertIn("whole machine", self.reason(command), command)
        self.refused("cmd.exe /C 'taskkill /F /IM node.exe'", "powershell.exe -c 'Stop-Process -Name node -Force'")
        self.passes("powershell.exe -c 'Get-Process node'", "powershell.exe -c 'Stop-Process -Id 4242'")
        self.assertIn("/PID", self.reason("taskkill.exe /F /IM node.exe"))
        self.passes("wsl.exe -l -v", "taskkill.exe /PID 4242 /F", "xcrun simctl shutdown all", "systemctl --user status",
                    "git log --grep shutdown", "docker exec db pkill -f node")

    def test_a_function_of_that_name_is_no_program(self):
        self.passes("shutdown() { kill $PID; }; trap shutdown EXIT; npm test", "function reboot { npm start; }\nreboot",
                    "bash <<'EOF'\nhalt () { echo bye; }\nhalt\nEOF")
        self.refused("f() { reboot; }; f", "git commit -m 'pkill() is gone'; pkill node", "echo 'reboot()'; reboot")


class WhereItLooksTest(KillCase):
    def test_nested_shells_are_read(self):
        self.refused("bash -c \"pkill -f 'next dev'\"", "sh -lc 'killall node'", "eval \"pkill node\"",
                     "function stop { pkill node; }; stop", "stop() { pkill node; }; stop", "cat < <(pkill node)",
                     "bash <<'EOF'\npkill node\nEOF", "echo 'pkill node' | sh", "trap 'pkill node' EXIT; sleep 1",
                     "python3 -c \"import os; os.system('pkill -f node')\"", "echo $(pkill node)",
                     "pgrep -f 'next dev' | xargs -I{} sh -c 'kill {}'")

    def test_text_that_only_names_a_kill_passes(self):
        """And costs nothing: no lookup, no process table."""
        self.enter(mock.patch.object(procs, "table", mock.Mock(side_effect=AssertionError("not needed"))))
        self.passes("git commit -m 'fix: pkill node no more'", "grep -rn 'pkill -f' .", "echo pkill node",
                    "cat > stop.sh <<'EOF'\npkill node\nEOF", "orche dispatch <<'EOF'\nGOAL killall node\nEOF",
                    "cat skills/orche-main/SKILL.md", "man pkill", "which killall", "command -v pkill && echo yes",
                    "command -v shutdown", "command -V killall", "type pkill",
                    "git commit -m \"$(cat <<'EOF'\nfix: don't end others (the gate's rule)\n\n`pkill -f node` is refused.\nEOF\n)\"",
                    "python3 - <<'EOF'\ns = s.replace(\"subprocess.run('pkill -f node')\", \"x\")\nEOF",
                    "python3 - <<'EOF'\nopen('stop.js', 'w').write(\"execSync('pkill -f node')\")\nEOF")
        self.assertEqual(self.asked, [])

    def test_a_command_after_a_message_is_read(self):
        """The apostrophes and backticks of a heredoc's text open nothing; what an unquoted one runs is a command."""
        said = "git commit -m \"$(cat <<'EOF'\nfix: don't crash `x\nEOF\n)\""
        self.refused(f"{said} && pkill node", f"{said}\npkill node", "cat <<EOF\n$(pkill node)\nEOF", "cat <<EOF\n`pkill node`\nEOF",
                     "git commit -m \"$(cat <<EOF\nuse `pkill node`\nEOF\n)\"")
        self.passes("cat <<EOF\nnever \\`pkill node\\`, it's \\$(pkill node)\nEOF")

    def test_what_python_hands_to_a_shell(self):
        self.refused("python3 - <<'EOF'\nimport subprocess as sp\nsp.run(['pkill', '-f', 'next dev'], check=False)\nEOF",
                     "python3 -c \"import os; os.system('pkill -f \\'next dev\\'')\"",
                     "python3 -c \"from subprocess import run; run('pkill node', shell=True)\"",
                     "python3 -c \"os.system('pkill node'\"")        # no valid Python: read as text
        for call in ("run(f'pkill -f {name}', shell=True)", "run(['pkill', '-f', name])", "os.system('pkill -f ' + name)",
                     "os.system('pkill -f {}'.format(name))", "os.system('pkill -f %s' % name)",
                     "os.system(' '.join(['pkill', '-f', name]))"):
            self.assertIn("could not tell", self.reason(f'python3 -c "{call}"'), call)
        self.passes("python3 -c \"import os; os.system('pkill -f test_cart.py'); os.popen('pgrep node')\"")

    def test_only_an_orche_session_is_held(self):
        self.passes("pkill node", "kill -9 -1", "reboot", session=None)
        self.passes("pkill node", "reboot", session="")
        for session in ("main-acme", "staff-acme", "feat-acme-cart"):
            self.refused("reboot", session=session)
        self.assertIsNone(killgate.reason("Read", {"file_path": "/x/pkill"}, "main-acme"))
        self.refused("pkill -f 'next dev'", tool="Monitor")

    def test_a_session_whose_folder_is_gone(self):
        self.enter(mock.patch.object(os, "getcwd", mock.Mock(side_effect=FileNotFoundError)))
        self.passes("git commit -m 'no more pkill'", "pkill -f test_cart.py", "kill 160")
        self.assertIn("could not tell", self.reason("pkill -f $PWD/x"))

    def test_a_command_too_deep_to_read_is_refused(self):
        nested = "pkill node"
        for _ in range(7):
            nested = "bash -c " + json.dumps(nested)
        self.assertIn("could not tell", self.reason(nested))


class WindowTest(KillCase):
    """A window has no run tag: what its claude started, and what carries its session's name."""

    def setUp(self):
        super().setUp()
        del os.environ["ORCHE_RUN_ID"]
        self.sees(113)

    def test_a_window_ends_its_own_programs_only(self):
        self.passes("pkill -f vite", "pkill -f api.js", "kill $(pgrep -f vite)", session="main-acme")
        self.refused("pkill -f 'next dev'", "pkill -f server.js", session="main-acme")

    def test_a_window_ends_what_its_own_projects_runs_started_by_pid_only(self):
        """The owner may ask Main for that; another project's program stays."""
        self.passes("kill 160", "kill 171", session="main-acme")
        self.assertIn("1 program", self.reason("kill 170", session="main-acme"))

    def test_a_script_whose_shell_macos_hides(self):
        """`./dev.sh` runs in /bin/bash, whose environment macOS never shows; the server it started has the tag."""
        self.table = TABLE + [row(196, 1, "/bin/bash ./dev.sh", None), row(197, 196, "/bin/bash ./inner.sh", None),
                              row(198, 197, "node /w/acme/dev-server.js", MAIN), row(199, 1, "/bin/bash ./dev2.sh", None),
                              row(200, 199, "node /w/beta/dev-server.js", ("ORCHE_SESSION=main-beta",))]
        self.enter(mock.patch.object(killgate, "BSD", True))
        self.passes("pkill -f dev.sh", session="main-acme")
        self.refused("pkill -f dev2.sh", session="main-acme")
        self.enter(mock.patch.object(killgate, "BSD", False))       # Linux hides only what another user runs
        self.refused("pkill -f dev.sh", session="main-acme")

    def test_a_run_it_dispatched_is_not_its_own(self):
        """The runner inherits Main's session name; the worker's programs carry their run's tag."""
        self.refused("pkill -f orche.py", "kill 120", "pkill -f test_cart.py", session="main-acme")


@unittest.skipUnless(os.path.exists("/usr/bin/pgrep"), "no pgrep here")
class RealProcessTest(support.TempHomeCase):
    """The hook itself, with real programs, the real `ps` and the real `pgrep`."""

    def program(self, *words, code="import time; time.sleep(60)", **env):
        """A real program with `words` in its command line, on its own, away from this test's process tree."""
        clean = {k: v for k, v in os.environ.items() if not k.startswith("ORCHE_")}
        p = subprocess.Popen([sys.executable, "-c", code, *words], env={**clean, **env},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(p.wait)
        self.addCleanup(lambda: p.poll() is None and os.kill(p.pid, signal.SIGKILL))
        return p

    def hook(self, command, **env):
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("ORCA_", "CLAUDE"))}
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "hook_event_name": "PreToolUse"}
        # Under a process called `claude`, as in a session: this test may itself run inside a real one.
        res = subprocess.run(["claude", "-c", '"$@"; true', "sh", sys.executable,
                              str(support.ROOT / "hooks" / "env_read_gate.py")], executable="/bin/sh", text=True,
                             input=json.dumps(payload), env={**clean, **env}, capture_output=True, timeout=60)
        self.assertEqual((res.returncode, res.stderr), (0, ""))
        return json.loads(res.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if res.stdout else None

    def test_real_programs(self):
        mark, rid = f"killgate-{uuid.uuid4().hex}", f"acme-u-1@{time.time_ns()}"
        run = {"ORCHE_SESSION": "div-acme-build", "ORCHE_RUN_ID": rid}
        self.program(mark, "mine", ORCHE_RUN_ID=rid)
        self.program(mark, "theirs", ORCHE_RUN_ID="beta-u-1@7")
        time.sleep(0.5)
        self.assertIsNone(self.hook(f"pkill -f '{mark} mine'", **run))
        self.assertIsNone(self.hook(f"kill $(pgrep -f '{mark} mine')", **run))
        self.assertIsNone(self.hook(f"pkill -f '{mark} theirs'"))      # not an Orche session
        self.assertIn("1 program", self.hook(f"pkill -f {mark}", **run))
        self.assertIn("1 program", self.hook(f"pkill -9 -f '{mark} theirs'", **run))
        self.assertIsNone(self.hook(f"pkill -f '{mark} gone'", **run))
        line = (self.home / "logs" / "events.log").read_text().splitlines()[0]
        self.assertRegex(line, r"gate=env_read session=div-acme-build tool=Bash what=\[orche\] .* start \([Pp]ython")

    @unittest.skipUnless(sys.platform == "darwin", "Linux keeps the environment of a renamed program")
    def test_a_server_of_its_own_that_renamed_itself(self):
        """`next-server (v16)`, `npm run dev`: `ps -E` shows no environment of these, so a worker could not end its own
        server by its port or name, and `kill <pid>` ended another's."""
        mark, rid = f"killgate-{uuid.uuid4().hex}", f"acme-u-1@{time.time_ns()}"
        run = {"ORCHE_SESSION": "div-acme-build", "ORCHE_RUN_ID": rid}
        self.program(f"{mark} mine", code=support.RENAME, ORCHE_RUN_ID=rid)
        other = self.program(f"{mark} theirs", code=support.RENAME, ORCHE_RUN_ID="beta-u-1@7")
        end = time.monotonic() + 10
        while len(shell.run(["pgrep", "-f", f"^{mark}"], timeout=5).out.split()) < 2 and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIsNone(self.hook(f"pkill -f '^{mark} mine'", **run))
        self.assertIn("1 program", self.hook(f"pkill -f '^{mark}'", **run))
        self.assertIn("1 program", self.hook(f"kill {other.pid}", **run))

    @unittest.skipUnless(sys.platform == "darwin", "BSD pkill reads words after the pattern as patterns")
    def test_the_command_that_closed_every_window(self):
        mark, rid, user = f"killgate-{uuid.uuid4().hex}", f"acme-u-1@{time.time_ns()}", f"u{uuid.uuid4().hex}"
        self.program(mark, ORCHE_RUN_ID=rid)
        self.program("/Users", user)
        time.sleep(0.5)
        run = {"ORCHE_SESSION": "div-acme-build", "ORCHE_RUN_ID": rid, "USER": user}
        self.assertIsNone(self.hook(f"pkill -f '{mark}'", **run))
        self.assertIn("did not start", self.hook(f"pkill -f '{mark}' -u \"$USER\"", **run))


if __name__ == "__main__":
    unittest.main()
