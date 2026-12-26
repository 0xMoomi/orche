"""The kill gate: an Orche session ends only programs it started (`hooks/env_read_gate.py` calls
`reason(tool, tool_input, session)` last; other sessions, with no ORCHE_SESSION, are not held).

A worker that ends its own test by name or pattern ends everything the pattern hits: another worker's test,
another project's server, every window. One misplaced option is enough on macOS, where `pkill` reads options only
up to the first pattern: `pkill -f "cart.test.ts" -u "$USER"` takes `-u` and the user's name for two more patterns,
and every program with the home folder in its command line gets SIGTERM. So the programs are looked up first,
without a signal, and the call is refused when one of them is not the session's own.

Checked, in Bash and Monitor (`orche.cmdscan`: command words only, shell strings and what inline code hands to a
shell included; a commit message, a search pattern or a file being written never count):
- `pkill`, by `pgrep` with the same words (one program on macOS, so its reading of the options is the real one);
  `killall` and `pidof`, by the names in the process table; `fuser -k` and `kill-port`, by `fuser` and `lsof`;
- `kill` that a lookup's output reaches (`pgrep`, `pidof`, `lsof`, `fuser`), by `$(…)`, `<(…)`, a pipe or the
  variables it names (_fed). Pids read off a process list (`ps`, `top`, `ss`, `netstat`) are refused: `pkill -f`, or
  the pids by number after a look at the list, says the same in a form that can be checked;
- `kill … -1`, every program of the user: refused;
- `kill <pid>`: passes, the session names one program it knows, unless that is Orca, Orche or an agent's Claude or
  Codex that this session did not start, or its tag says that another session or run started it (_anothers);
- what stops the machine (`shutdown`, `reboot`, `halt`, `poweroff`, `wsl --shutdown|--terminate`): refused, as are
  `taskkill /IM` and `Stop-Process -Name`, which end Windows programs nobody can look up from here.
Signal 0 ends nothing and passes. A plain assignment in the same command is read (`P="cart"; pkill -f "$P"`), as are
$USER, $LOGNAME, $HOME, $UID, $PWD and what prints them (`$(pwd)`, `$(whoami)`, `$(id -u)`); a pattern or port nobody
can read is refused, except beside `-P`, `-g` or `-F` (a parent, a group or a pid file: the shell's own) and in
`lsof -p $P` (_about_one).

Its own programs (_kin): of a run, those that carry its ORCHE_RUN_ID; of a window, those its claude started and
those that carry its session's name, but no run it dispatched and nothing of Orca, Orche or an agent. Of both, all
that its claude runs now, with the descendants and the groups they lead (procs.family), and on macOS, which hides the
environment of its own programs, a script's /bin/bash above a program that has the tag. Never what the session itself
runs in. The tags are read from the processes' environment here and go nowhere.

Refuses when it cannot tell (words nobody can read, a lookup that failed, a command nested too deep), and asks for a
second try when the machine was too busy to answer.

Known gaps (a guard against accidents, not a sandbox): a script file (`./stop.sh`, `npm run stop`), another machine
(`ssh host pkill …`), pids kept in a file by an earlier lookup, an interpreter's own kill (`os.kill`, `process.kill`),
other tools that end programs (`npx fkill`, `tmux kill-server`, `docker stop $(docker ps -q)`, `launchctl`, `osascript
-e 'quit app …'`), and a Codex worker: no hook reads its commands, its own sandbox refuses the signal.

Stdlib only and free of new syntax (the hook also runs on old interpreters).
"""
import os
import re
import sys

from . import cmdscan, jevgate      # the rest on use: every hook call imports this module

OTHERS = ("[orche] not run: this would end {what} that this session did not start ({names}). End only your own: by "
          "the pid you kept (`npm run dev & echo $! > dev.pid`, later `kill $(cat dev.pid)`), or by a pattern with "
          "your own folder in it and the options before it (macOS reads every word after it as one more pattern). "
          "If one of them is yours after all: `kill <its pid>`. For a port, `lsof -ti tcp:<port> -sTCP:LISTEN` names "
          "its server only, without the browsers connected to it; a port whose server is not yours is taken: use a "
          "free one.")
UNSURE = ("[orche] not run: Orche could not tell which programs this would end. Write the pattern or the port "
          "out (no variable, no `$(…)`), the signal and the options before it, or end one program by the pid you kept "
          "when you started it.")
BUSY = "[orche] not run: the machine was too busy to say which programs this would end. Run it once more."
WINDOWS_NAME = ("[orche] not run: this ends Windows programs by name, and nobody can look up from here whose they are. "
                "End one by its pid (`taskkill /PID <pid> /F`).")
LISTED = ("[orche] not run: pids read off a process list cannot be checked. Run the list alone, then name the ones "
          "you mean: `kill <pid> <pid>`. `pkill -f '<pattern>'`, with the options before the pattern, and `lsof -ti "
          "tcp:<port> -sTCP:LISTEN | xargs kill` can be checked.")
APP = ("[orche] not run: pid {pid} is Orca, Orche or an agent that this session did not start, and other work "
       "depends on it. To stop a unit, Main sends `STOP <unit> <reason>` with orche dispatch.")
ALL = ("[orche] not run: `kill … -1` ends every program of this user, all other sessions included. Name the "
       "pids you started.")
MACHINE = ("[orche] not run: this stops the whole machine, with every session on it. When that is needed, ask the "
           "owner.")

HERE = os.getpid
BSD = sys.platform == "darwin"      # a signal and the options end at the first pattern; Linux reads them anywhere
DEPTH = 4
LOOK_S = 4.0        # one lookup (`pgrep`, `lsof`, `fuser`)
WAYS = 12           # words of a `for` read one by one
PREFILTER = re.compile(r"\b(?:p?kill|killall|taskkill|fuser|shutdown|reboot|halt|poweroff|wsl|stop-process|"
                       r"(?:stop|restart)-computer)\b", re.IGNORECASE)
UNREAD = re.compile(r"\$[A-Za-z_{(@*#?!$0-9-]")      # an expansion nobody filled in (`foo$` is a pattern)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
NAMES = re.compile(r"\$\{?(\w+)")                    # `${P[@]}` too
SIGNAL = re.compile(r"-(?:\d+|[A-Z]{2,}\d*)")       # `-9`, `-KILL`, `-USR1`; not `-P123`, an option and its value
KEPT = re.compile(r"(?:-[A-Za-z]*([PgF])|--(parent|pgroup|pidfile)=?)(.*)")     # what names the shell's own
SAID = {"pwd": "PWD", "whoami": "USER", "id -un": "USER", "id -u": "UID"}
ASKED = re.compile(r"\$\(\s*(pwd|whoami|id -un?)\s*\)|`\s*(pwd|whoami|id -un?)\s*`")
SETS = ("export", "local", "declare", "readonly", "typeset")
RUNS = cmdscan.SHELLS + ("eval", "trap", "done")    # may end what it is given: `sh -c "kill $(…)"`, `done < <(…)`
ENDS = ("", "done", "fi", "esac")                   # a `}`, a `)`, the end of a loop: `done | xargs kill`
WINDOWS = ("cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe")
LISTS = ("ps", "top", "ss", "netstat")
LOOKUPS = ("pgrep", "pidof", "lsof", "fuser") + LISTS
RUNNERS = ("npx ", "bunx ", "pnpm dlx", "pnpm exec", "yarn dlx", "yarn exec", "npm exec", "bun x")
BRACES = re.compile(r"\{(?:(\d+)\.\.(\d+)|([^{}\s]*,[^{}\s]*))\}")
# The code texts an interpreter hands to a shell: `os.system('…')`, `execSync("…")`, `subprocess.run(["pkill", …])`.
HANDED = re.compile(r"(?:system|popen|exec\w*|spawn\w*|run|call|check_\w+)\s*\(\s*[frb]*(['\"`])(.+?)\1", re.I | re.S)
HANDED_LIST = re.compile(r"\[\s*(['\"](?:[^'\"\s]*/)?(?:pkill|killall)['\"][^\]]*)\]")
QUOTED = re.compile(r"(['\"])(.*?)\1")
CALLS = re.compile(r"system|popen|run|call|check_\w+|get(?:status)?output|exec\w+|spawn\w*|create_subprocess_\w+", re.I)
# Orca, Orche and the agents, by the command line's program.
APPS = re.compile(r"^(?:\S*/)?(?:claude|codex|orca|orcad|orca-ide)(?:\s|$)|^\S*/Orca\.app/|/orcad/|/claude/versions/|"
                  r"/claude-code/|(?:^|/)orche(?:\.py)?(?:\s|$)")
CLAUDE = re.compile(r"^(?:\S*/)?claude(?:\s|$)|/claude/versions/|/claude-code/")


class Busy(Exception):
    """A lookup ran out of time."""


def _name(args) -> str:
    return os.path.basename(args[0]).lower() if args else ""


# ---- what the command runs ----------------------------------------------------------------------

def _known(text) -> dict:
    """The variables a command's words are read with before it sets its own."""
    known = {k: os.environ[k] for k in ("USER", "LOGNAME", "HOME") if os.environ.get(k)}
    known["UID"] = str(os.getuid())
    if not re.search(r"\b(?:cd|pushd)\b", text):
        try:
            known["PWD"] = os.getcwd()
        except OSError:
            pass
    return known


def _fill(word, known) -> str:
    return VARIABLE.sub(lambda m: known.get(m[1] or m[2], m[0]), word)


def _spread(word) -> list:
    """`word` with its braces expanded: `{3000..3002}`, `{a,b}`; more than WAYS words: one that nobody can read."""
    m = BRACES.search(word)
    if m is None:
        return [word]
    parts = m[3].split(",") if m[3] else [str(n) for n in range(int(m[1]), int(m[2]) + 1)[:WAYS + 1]]
    out = [w for part in parts for w in _spread(word[:m.start()] + part + word[m.end():])]
    return out if 0 < len(out) <= WAYS else ["$("]


def _lists(args) -> bool:
    """`args` prints a list of processes; `ps` about a pid or a parent (`-p`, `--ppid`, a bare pid) prints no list."""
    if _name(args) != "ps":
        return _name(args) in LISTS
    for before, w in zip(args, args[1:]):
        pid = w == "" or w.isdigit() or UNREAD.search(w)
        if re.match(r"-[aAcdefhHjlmrTvwxX]*p|--p?pid", w) or (pid and not re.fullmatch(r"-\w*[uUgGtoO]", before)):
            return False
    return True


def _text(node) -> str:
    """The words a Python expression stands for, `$_` for what is only known when it runs."""
    import ast
    import shlex
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, (ast.List, ast.Tuple)):
        return " ".join(w if "$_" in w else shlex.quote(w) for w in map(_text, node.elts))
    if isinstance(node, ast.JoinedStr):
        return "".join(map(_text, node.values))
    if isinstance(node, ast.BinOp):
        return _text(node.left) + _text(node.right)
    if isinstance(node, ast.Call):      # `'pkill -f {}'.format(x)`, `' '.join([…])`
        text = getattr(node.func, "value", None)
        return "".join(map(_text, [text] * isinstance(text, ast.Constant) + node.args)) + "$_"
    return "$_"


def _handed(code, python) -> list:
    """The commands inline interpreter code hands to a shell or a process: in Python by its calls, else (and in Python
    that does not parse) by the look of them."""
    import shlex
    if python:
        import ast
        try:
            calls = [n for n in ast.walk(ast.parse(code)) if isinstance(n, ast.Call) and n.args]
        except (SyntaxError, ValueError):
            pass
        else:
            return [_text(n.args[0]) for n in calls
                    if CALLS.fullmatch(getattr(n.func, "attr", None) or getattr(n.func, "id", ""))]
    out = [m[2] for m in HANDED.finditer(code)]
    return out + [shlex.join(q[2] for q in QUOTED.finditer(m[1])) for m in HANDED_LIST.finditer(code)]


def _assigned(cmd) -> list:
    """[(variable, value)] of the assignments a command starts with: `P=…`, `then P=…`, `export P=…`, `local -r P=…`;
    no value for `P+=…`."""
    out = []
    for word in cmd.words[2 if cmd.words[:1] == ["function"] else 0:]:
        if word in cmdscan.KEYWORDS + SETS or word.startswith("-"):
            continue
        if not cmdscan.ASSIGNMENT.match(word):
            break
        var, _eq, value = word.partition("=")
        out.append((var.rstrip("+"), "" if var.endswith("+") else value))
    return out


def _sets(cmd) -> set:
    """The variables a command sets: its assignments, that of a `for`, those of a `read` or a `mapfile`."""
    args = cmdscan.argv(cmd)
    more = args[1:2] if _name(args) == "for" else args[1:] if _name(args) in ("read", "mapfile", "readarray") else []
    return {var for var, _value in _assigned(cmd)} | set(more)


def _commands(text, known, depth=0) -> list:
    """[(Command, argv)] of all that `text` runs, in order, the plain assignments on the way filled in; a command that
    names the variable of a `for` over plain words comes once for each word."""
    if depth > DEPTH:
        raise cmdscan.TooDeep()
    out, loops, found = [], {}, cmdscan.scan(text)
    asks = {id(cmd.inside) for cmd in found}        # a `$(…)` in the value: nobody can read it
    for cmd in found:
        ways, words = [known], cmdscan.argv(cmd)
        for var, values in loops.items():
            if any(var in m for w in words for m in VARIABLE.findall(w)):
                ways = [{**known, var: value} for value in values]
        for way in ways:
            args = [_fill(w, way) for w in words]
            name = _name(args)
            out.append((cmd, args))
            inner = cmdscan.shell_code(name, args, cmd)
            if jevgate.INTERPRETERS.match(name):
                inner = [c for code in cmdscan.interpreter_code(name, args, cmd)
                         for c in _handed(code, jevgate.PYTHON.match(name))]
            elif name in WINDOWS:
                at = next((i for i, w in enumerate(args) if w.lower() in ("/c", "/k", "-c", "-command")), 0)
                inner = [" ".join(args[at + 1:])]
            for code in inner:
                out += _commands(code, dict(way), depth + 1)
        if name == "for" and args[2:3] == ["in"]:
            values = [v for w in args[3:] for v in _spread(w)]
            if 0 < len(values) <= WAYS and not _unread(values):
                loops[args[1]] = values
        for var, value in _assigned(cmd):
            value = _fill(value, known)
            known.pop(var, None)
            if value and id(cmd) not in asks:
                known[var] = value
    return out


def _fed(commands, kills) -> list:
    """[(Command, argv)] of every lookup whose output reaches one of `kills` (ids of commands), walking back from it:
    what stands in its `$(…)` or `<(…)`, what is piped into it (all before it, when a group or a loop ends there), and
    what sets a variable it names, and so on from each of these."""
    takers, names, size = set(kills), set(), None
    takers |= {id(cmd) for cmd, args in commands      # and a bare `$(…)` or `$P`, the inside of `P=(…)`
               if _name(args) in RUNS or (cmd.words and cmd.words[0][:1] in ("", "$"))}
    while size != (len(takers), len(names)):
        size = len(takers), len(names)
        for at, (cmd, args) in reversed(list(enumerate(commands))):
            if id(cmd) in takers or id(cmd.inside) in takers or _sets(cmd) & names:
                takers.add(id(cmd))
                if _name(args) not in RUNS:     # the code of those is here as commands of its own
                    names.update(NAMES.findall(" ".join(cmd.words)))
                if cmd.pipe_in is not None:
                    takers.add(id(cmd.pipe_in))
                    if _name(cmdscan.argv(cmd.pipe_in)) in ENDS:
                        takers.update(id(c) for c, _a in commands[:at])
    return [(cmd, args) for cmd, args in commands if id(cmd) in takers and _name(args) in LOOKUPS]


def _listening(cmd, commands) -> bool:
    """A lookup, or a filter down its own pipe, says LISTEN: the servers of a port, not who is connected to it."""
    down = [cmd]
    while down[-1] is not None:
        down.append(next((c for c, _a in commands if c.pipe_in is down[-1]), None))
    return any("LISTEN" in w for c in down[:-1] for w in c.words)


# ---- which programs that is ---------------------------------------------------------------------

def _unread(words) -> bool:
    return any(not w or UNREAD.search(w) for w in words)


def _unsignalled(rest):
    """`rest` without its signal; None for signal 0, which ends nothing."""
    out, i = [], 0
    while i < len(rest):
        w = rest[i]
        i += 1
        if w == "--signal":
            sig, i = (rest[i] if i < len(rest) else ""), i + 1
        elif w.startswith("--signal="):
            sig = w.split("=", 1)[1]
        elif SIGNAL.fullmatch(w) and not (BSD and out):
            sig = w[1:]
        else:
            out.append(w)
            continue
        if sig == "0":
            return None
    return out


def _of_the_shell(rest) -> bool:
    """`-P`, `-g` or `-F` before any pattern, with a value only the shell can read: the shell's own children, its
    group, or the pid file it wrote."""
    for i, w in enumerate(rest):
        kept = KEPT.fullmatch(w)
        if kept:
            value, more = ([kept[3]], rest[i + 1:]) if kept[3] else (rest[i + 1:i + 2], rest[i + 2:])
            return bool(value) and (_unread(value) or "F" in w or "pidfile" in w) and not _unread(more)
        if not w.startswith("-"):
            return False
    return False


def _ran(argv):
    """The pids a lookup prints; None when it could not read its words; Busy when it ran out of time."""
    from . import procs, shell
    res = shell.run(argv, timeout=LOOK_S)
    if res.code == procs.TIMED_OUT:
        raise Busy()
    if res.code not in (0, 1) or re.search(r"^lsof: (?!WARNING)", res.err or "", re.M):    # 1: nothing found
        return None
    out = set()
    for line in res.out.splitlines():      # one pid and a name (`pgrep -l`), or pids alone
        out |= {int(n) for n in re.findall(r"\d+", line)[:None if re.fullmatch(r"[\d\s,;]*", line) else 1]}
    return out


def _listeners(ports):
    found = [_ran(["lsof", "-t", f"-iTCP:{p}", "-sTCP:LISTEN"]) for p in ports]
    return None if not found or None in found else set().union(*found)


def _as_pgrep(rest):
    """`pkill`'s words for `pgrep`, without those that only say what to print or to ask (`-I`; Linux `-e`, `-c`);
    None for the one they read differently (Linux `-q`)."""
    out = []
    for i, w in enumerate(rest):
        flags = re.match(r"-[aAcefHiILlnoqvwx]*", w)      # up to a letter that takes a value
        if BSD and not flags:
            return out + rest[i:]
        if flags:
            if not BSD and ("q" in flags[0] or w.startswith("--queue")):
                return None
            w = re.sub("[Iec]", "", flags[0]) + w[flags.end():]
        if w not in ("-", "--echo", "--count"):
            out.append(w)
    return out


def _named(rest, rows):
    """The programs of `killall`'s or `pidof`'s words, by the name in their command line and by the system's own name
    for them; every one when no name limits them."""
    names, i = [], 0
    while i < len(rest):
        w = rest[i]
        i += 1
        if re.fullmatch(r"-[utoyZn]|--(?:user|older-than|younger-than|context|ns)", w) or (
                w == "-s" and SIGNAL.fullmatch("-" + "".join(rest[i:i + 1]))):
            i += 1
        elif not w.startswith("-"):
            names.append(w)
    if not names:
        return {p.pid for p in rows}
    regex = any(re.fullmatch(r"-[a-z]*[mr][a-z]*|--regexp", w) for w in rest)
    want = [re.compile(n if regex else r"(?:^|/)" + re.escape(n) + r"(?:\s|$)") for n in names]
    known = _ran(["pgrep", *([] if regex else ["-x"]),
                  "|".join(n if regex else re.sub(r"([][\\.^$*+?(){}|])", r"\\\1", n) for n in names)])
    return None if known is None else known | {p.pid for p in rows if any(w.search(p.args) for w in want)}


def _about_one(rest) -> bool:
    """`lsof -p $P`: a question about a program the session's own words name, so no other comes of it. What else picks
    programs there (a port, a file, `-d cwd`) counts beside it, unless `-a` asks for both."""
    for i, w in enumerate(rest):
        asks = re.fullmatch(r"-[abClnOPRtVw]*p(.*)", w)
        if asks:
            asked, more = ([asks[1]], rest[i + 1:]) if asks[1] else (rest[i + 1:i + 2], rest[i + 2:])
            more = rest[:i] + more
            both = any(re.match(r"-[bClnOPRtVw]*a", x) for x in rest)
            return _unread(asked) and not _unread(more) and (
                both or all(re.match(r"-(?:F|[bClnOPRtVw]+$)", x) for x in more))
    return False


def _hits(args, rows, listening):
    """The pids that `args`, a lookup or what ends by name, pattern or port, stands for; None: cannot tell."""
    name, rest = _name(args), args[1:]
    if name in LISTS:
        return set()        # `ps` about one program (_lists)
    if name == "pkill":
        rest = _as_pgrep(rest)
        if rest is None:
            return None
    if (name in ("pkill", "pgrep") and _of_the_shell(rest)) or (name == "lsof" and _about_one(rest)):
        return set()
    if name not in ("pkill", "pgrep"):      # in a pattern, braces are its own
        rest = [v for w in rest for v in _spread(w)]
    if _unread(rest):
        return None
    if name in ("pkill", "pgrep"):
        return _ran(["pgrep", *rest])
    if name in ("killall", "pidof"):
        if rows is None:
            raise Busy()
        return _named(rest, rows)
    if name == "lsof":
        if any(re.fullmatch(r"[-+]r\d*", w) for w in rest):
            return None     # repeats until it is stopped
        terse = [] if any(re.match(r"-[a-hj-zA-Z]*t", w) for w in rest) else ["-t"]
        only = ["-sTCP:LISTEN"] if listening and not any(w.startswith("-sTCP") for w in rest) else []
        return _ran(["lsof", *terse, *rest, *only])
    if name == "fuser":
        rest = [re.sub(r"[kis]", "", w) if re.fullmatch(r"-[a-z]+", w) else w for w in rest if not SIGNAL.fullmatch(w)]
        return _ran(["fuser", *(w for w in rest if w not in ("-", "--kill", "--interactive", "--silent"))])
    return _listeners(re.findall(r"\d+", " ".join(rest)))      # kill-port


def _kin(rows, session) -> set:
    """The pids of the programs this session started, this very check among them."""
    from . import procs
    by, up, pid = {p.pid: p for p in rows}, [], HERE()
    while pid in by and pid not in up:
        up.append(pid)
        pid = by[pid].ppid
    claude = next((i for i, pid in enumerate(up) if CLAUDE.search(by[pid].args)), None)
    top = 1 if claude is None else claude       # from here up, the session itself and what it runs in
    rid = os.environ.get(procs.ENV)
    if rid:
        roots = {p.pid for p in rows if procs.carries(p.env, rid)}
    else:
        roots = {p.pid for p in rows if procs.value(p.env, "ORCHE_SESSION") == session
                 and procs.value(p.env, procs.ENV) is None and not APPS.search(p.args)}
    for pid in list(roots) if BSD else ():      # macOS hides the environment of /bin/bash: `./dev.sh`, by its children
        p = by.get(by[pid].ppid)
        while p and p.pid > 1 and not p.env and not APPS.search(p.args):
            roots.add(p.pid)
            p = by.get(p.ppid)
    if claude is not None:
        roots |= procs.descendants(rows, up[claude])
    return procs.family(rows, roots - set(up[top:])) - set(up[top:])


def _anothers(p, session) -> bool:
    """A program that is not the session's own says in its tag whose it is. Main may end what its own project's runs
    started: the owner asks it to."""
    from . import procs
    who = procs.value(p.env, "ORCHE_SESSION")
    if session.startswith("main-"):
        return who is not None and not re.match(r"[a-z]+-" + re.escape(session[len("main-"):]) + r"(?:-|$)", who)
    return who is not None or procs.value(p.env, procs.ENV) is not None


def _others(programs) -> str:
    names = [os.path.basename((p.args.split() or ["?"])[0]) for p in programs]
    return OTHERS.format(what=f"{len(names)} program{'s' if len(names) > 1 else ''}",
                         names=", ".join(sorted(set(names), key=lambda n: (-names.count(n), n))[:3]))


# ---- the rules ----------------------------------------------------------------------------------

def _stops_machine(name, rest) -> bool:
    if name in ("shutdown", "reboot", "halt", "poweroff", "stop-computer", "restart-computer"):
        return True
    if name == "systemctl":
        return any(w in ("reboot", "poweroff", "halt") for w in rest)
    return name in ("wsl", "wsl.exe") and rest[:1] in (["--shutdown"], ["--terminate"], ["-t"], ["--unregister"])


def _on_windows(name, rest) -> bool:
    """Ends Windows programs by name or filter."""
    words = [w.lower().lstrip("/-") for w in rest]
    return ("im" in words or "fi" in words) if name in ("taskkill", "taskkill.exe") else (
        name == "stop-process" and "id" not in words)


def _targets(rest):
    """What `kill`'s words name; None when they end nothing (`-l`, signal 0)."""
    sig = ""
    if rest and rest[0].startswith("-") and rest[0] != "--":
        opt, rest = rest[0], rest[1:]
        if opt in ("-l", "-L", "--list", "--table"):
            return None
        sig = opt.split("=")[-1].lstrip("-")
        if opt in ("-s", "-n", "--signal"):
            sig, rest = "".join(rest[:1]), rest[1:]
    return None if sig == "0" else [w for w in rest if w != "--"]


def _ends(name, args) -> bool:
    """`args` ends programs by name, pattern or port."""
    if name in ("pkill", "killall"):
        return True
    return name == "fuser" and any(w == "--kill" or re.fullmatch(r"-[a-z]*k[a-z]*", w) for w in args[1:])


def _ports(args):
    """`kill-port`'s argv, run by itself or fetched by a package runner, else None."""
    runs = " ".join(args[:2]).startswith(RUNNERS)
    return next((args[i:] for i, w in enumerate(args[:4] if runs else args[:1])
                 if re.fullmatch(r"kill-port(?:@\S+)?", os.path.basename(w))), None)


def _check(text, session):
    text = ASKED.sub(lambda m: "${" + SAID[m[1] or m[2]] + "}", text)
    commands = _commands(text, _known(text))
    wanted, pids, kills = [], [], set()     # wanted: [(argv, the listeners of a port only)]
    takes = {id(cmd.inside) for cmd, _args in commands}     # the commands with a `$(…)` in their words
    defined = {cmd.defines for cmd, _args in commands}      # functions of the command itself

    def words(cmd, args):
        """`args`, with a word nobody can read when a `$(…)` is among them (not a pid the shell itself keeps)."""
        return [*args, ""] if id(cmd) in takes and not _of_the_shell(args[1:]) else args

    for cmd, args in commands:
        name = _name(args)
        if name in defined:
            continue
        if _stops_machine(name, args[1:]):
            return MACHINE
        if _on_windows(name, args[1:]):
            return WINDOWS_NAME
        if name == "kill":
            targets = _targets(args[1:])
            if targets is None:
                continue
            if "-1" in targets:
                return ALL
            pids += [int(w) for w in targets if re.fullmatch(r"-?\d+", w)]
            kills.add(id(cmd))
        elif name in cmdscan.SHELLS and cmd.pipe_in is not None and all(w.startswith("-") for w in args[1:]):
            kills.add(id(cmd))      # it runs what it reads: `… | awk '{print "kill " $2}' | sh`
        elif _ports(args):
            wanted.append((words(cmd, _ports(args)), True))
        elif _ends(name, args):
            rest = _unsignalled(args[1:])
            if rest is not None:
                wanted.append((words(cmd, [args[0], *rest]), False))
                if _of_the_shell(rest):
                    kills.add(id(cmd))      # `pkill -P $(pgrep …)`: whose parent is it
    if kills:
        wanted += [(words(cmd, args), _listening(cmd, commands)) for cmd, args in _fed(commands, kills)]
    if any(_lists(args) for args, _listening_only in wanted):
        return LISTED
    if not wanted and not pids:
        return None
    from . import procs
    rows, hits = procs.table(), set()
    for args, listening in wanted:
        found = _hits(args, rows, listening)
        if found is None:
            return UNSURE
        hits |= found
    if rows is None:
        if hits or pids:
            raise Busy()
        return None
    by = {p.pid: p for p in rows}
    own = _kin(rows, session)
    others = [by[pid] for pid in hits if pid in by and pid not in own]
    if others:
        return _others(others)
    for pid in pids:
        group = [p for p in rows if (p.pid == abs(pid) or (pid < 0 and p.pgid == -pid)) and p.pid not in own]
        if any(APPS.search(p.args) for p in group):
            return APP.format(pid=abs(pid))
        if any(_anothers(p, session) for p in group):
            return _others([p for p in group if _anothers(p, session)])
    return None


def reason(tool, tool_input, session):
    """Why this call must not run (it would end a program that `session` did not start), else None."""
    if tool not in ("Bash", "Monitor") or not session:
        return None
    text = str(tool_input.get("command") or "")
    if not PREFILTER.search(text):
        return None
    try:
        return _check(text, session)
    except Busy:
        return BUSY
    except Exception:  # noqa: BLE001 - cmdscan.TooDeep, RecursionError, a bad pattern, anything: fail closed
        return UNSURE
