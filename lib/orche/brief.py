"""Briefs: the dispatch block grammar (brief / AMEND / STOP), unit ids, the unit folder and BRIEF.md revisions.
Callers route (roster) and deliver (dispatch); this module never does either.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from . import log, mask, shell, units, util, vendors

if TYPE_CHECKING:
    from . import roster

KEYS = ("TO", "GOAL", "SCOPE", "CONTEXT", "ACCEPT", "VERIFY", "TIMEBOX", "FORBID", "REPORT", "TIER", "ROLLBACK", "MODEL")
TIERS = ("mechanical", "standard", "hard")
REFUSE = "[orche] dispatch refused: "
UNITS = ".orche/units"          # a unit folder is <project root>/UNITS/<unit>
# An AMEND's cause, the first word of its SUPERSEDES note (K1): the owner changed or added something, the brief
# was wrong or short, a review or live run found the work wrong, the queue's red / conflict, a gate rule, an
# outage or timeout, a continuation after a dependency landed.
CAUSES = ("owner", "brief", "defect", "red", "conflict", "gate", "infra", "continue")

_REQUIRED = tuple(k for k in KEYS if k not in ("ROLLBACK", "MODEL"))
_UNIT_ID = re.compile(r"^[a-z0-9][a-z0-9-]*-\d{8}-\d+$")
_AMEND = re.compile(r"AMEND\s+(\S+)\s+rev\s+(\d+)")
_STOP = re.compile(r"STOP\s+(\S+)(?:\s+(.*))?")
_SUPERSEDES = re.compile(r"^SUPERSEDES\s+(.*)$")
_REV = re.compile(r"^rev:\s*(\d+)\s*$", re.MULTILINE)
_CAUSE = re.compile(r"^\s*(?:rev\s*\d+\s*:)?\s*([A-Za-z]+)")
_NOTE_TEXT = re.compile(r"^supersedes-note: (.*?)(?:\n(?=unit: )|\Z)", re.MULTILINE | re.DOTALL)
_MARK = re.compile(r"^## Brief\b.*$", re.MULTILINE)
_ORDER = re.compile(r"-(\d{8})-(\d+)$")
_FROM = re.compile(r"^to: \S+\s+from: (\S+)\s*$", re.M)
_LINEAGE = re.compile(r"^lineage: (\S+)\s+parent: (\S+)\s*$", re.M)
_MAIN_CHECKOUT = " (main checkout)"
_HEADER_END = "Work only inside `worktree`. SCOPE paths are relative to it."   # the standing orders follow this line


class Refusal(Exception):
    """A dispatch block, or a dispatch routing check, that goes back to its author (`orche dispatch` prints it, exit 2).
    str(exc) is the full message."""


def unit_id_error(unit):
    """None for a valid unit id, else "bad unit id '<u>' (want <proj>-<slug>-<yyyymmdd>-<n>)"."""
    if isinstance(unit, str) and _UNIT_ID.match(unit):
        return None
    return f"bad unit id {unit!r} (want <proj>-<slug>-<yyyymmdd>-<n>)"


def cause(note) -> str:
    """The cause word of an AMEND note (the SUPERSEDES text): its first word after `rev N:`, lower-cased,
    when it is one of CAUSES; else ""."""
    m = _CAUSE.match(str(note or ""))
    word = m.group(1).lower() if m else ""
    return word if word in CAUSES else ""


def notes(folder) -> dict:
    """{rev: its `supersedes-note:`, "" without one} of every revision N >= 2 in the unit folder
    (BRIEF.rev<N>.md), in order; {} when there is none or the folder cannot be read."""
    out = {}
    try:
        paths = list(Path(folder).glob("BRIEF.rev*.md"))
    except OSError:
        return out
    for path in paths:
        n = path.name[len("BRIEF.rev"):-len(".md")]
        if not n.isdigit() or int(n) < 2:
            continue
        m = _NOTE_TEXT.search(_text(path) or "")
        out[int(n)] = m.group(1) if m else ""
    return dict(sorted(out.items()))


def causes(folder) -> dict:
    """{rev: cause word, "" when untagged} of every revision N >= 2 in the unit folder (notes())."""
    return {n: cause(note) for n, note in notes(folder).items()}


def cause_refusal(unit, rev, note) -> str:
    """The refusal of an AMEND whose note does not start with a cause word: what to write, in this turn."""
    got = f"; got {_quote(note)}" if str(note or "").strip() else "; it has no SUPERSEDES line"
    return (f"{REFUSE}AMEND {unit}: start the SUPERSEDES note with its cause (owner, brief, defect, red, conflict, "
            f"gate, infra or continue), e.g. `SUPERSEDES rev {max(1, rev - 1)}: defect: the pre-review found the cap "
            f"off by one tier`{got}. Put the cause word first on that line and send the AMEND again now.")


def _refuse_unknown(names, allowed):
    bad = [k for k in dict.fromkeys(names) if k not in allowed]
    if bad:
        raise Refusal(f"{REFUSE}unknown keys {', '.join(bad)}. Allowed: {' '.join(allowed)}.")


def _missing(keys):
    return Refusal(f"{REFUSE}missing {', '.join(keys)}. Fill every field or drop the block.")


@dataclass(frozen=True)
class Block:
    """One parsed dispatch block. Construction validates it (Refusal), so every Block is relayable."""
    kind: str                       # "brief" | "amend" | "stop"
    fields: dict = field(default_factory=dict)   # KEY -> value; continuation lines joined with "\n"
    unit: str = ""                  # amend/stop: the unit id
    rev: int = 0                    # amend: the N the author wrote (advisory)
    note: str = ""                  # amend: the SUPERSEDES text; stop: the reason

    def __post_init__(self):
        if self.kind not in ("brief", "amend", "stop"):
            raise ValueError(f"unknown block kind {self.kind!r}")
        _refuse_unknown(self.fields, ("TO",) if self.kind == "stop" else KEYS)
        tier = str(self.fields.get("TIER", "")).strip()
        if tier and tier not in TIERS:
            raise Refusal(f"{REFUSE}TIER must be one of {'|'.join(TIERS)}, got {tier!r}.")
        if self.kind == "brief":
            missing = [k for k in _REQUIRED if not str(self.fields.get(k, "")).strip()]
            if missing:
                raise _missing(missing)
        else:
            err = unit_id_error(self.unit)
            if err:
                raise Refusal(f"{REFUSE}{err}.")
            if self.kind == "amend" and not cause(self.note):
                raise Refusal(cause_refusal(self.unit, self.rev, self.note))


def _is_comment(line):
    return line.lstrip().startswith("#")


_NOTE = "\0note"                 # _codec's cursor while plain text feeds the AMEND note / STOP reason
_DUP = "Write each key once; continue a value on the lines below it."
_FIX = "start each field with its exact KEY"


def _quote(text):
    """`text` as one quoted line of at most 60 chars, for refusals."""
    return '"%s"' % " ".join(str(text).split())[:60]


def _keylike(token):
    return token.upper() in KEYS or (len(token) > 1 and token.isupper() and token.replace("_", "").isalpha())


def _merged(n, text, key, kind):
    """G2: refuse a plain line that shows two blocks run together or a pasted code sample: a code
    fence anywhere, a valid STOP/AMEND verb line inside a brief or AMEND body, or a KEY line other
    than TO inside a STOP."""
    at = f"line {n} {_quote(text)}"
    if text.startswith(("```", "~~~")):
        raise Refusal(f"{REFUSE}{at} is a code fence inside a dispatch block; "
                      "code samples go indented by two spaces.")
    if kind != "stop":
        m = _STOP.fullmatch(text) or _AMEND.fullmatch(text)
        if m and unit_id_error(m.group(1)) is None:
            raise Refusal(f"{REFUSE}{at} starts another block; put it in its own dispatch block.")
    elif key in KEYS and key != "TO":
        raise Refusal(f"{REFUSE}{at} is a {key} line inside a STOP; a STOP takes only TO and the reason.")


def _codec(lines, kind="brief", skip=None):
    """The §5.3 line rules over `lines` after index `skip` (the AMEND/STOP verb line; None: all).
    A plain line whose first token is a key the kind allows (STOP: TO only) opens that field; any other
    plain line, and every line indented by two spaces (G1: even one starting with "#"), continues the
    current field. Before any key, AMEND text feeds the note, and a SUPERSEDES line restarts the note;
    every other plain line of a STOP is reason. Raises Refusal for the merged-block lines of
    _merged. Returns (names [(KEY, line no, text)] in text order,
    {KEY: value} with the last value winning, the note / reason lines joined by "\n", absorbed
    [(line no, text, KEY)] for plain lines that continued a field, and the first plain line of a brief
    before any key as (line no, text) or None)."""
    allowed = ("TO",) if kind == "stop" else KEYS
    names, fields, notes, absorbed, stray = [], {}, [], [], None
    cur = None if kind == "brief" else _NOTE

    def extend(piece):
        if cur == _NOTE:
            notes.append(piece)
        elif cur is not None:
            fields[cur] = f"{fields[cur]}\n{piece}" if fields[cur] else piece

    for n, raw in enumerate(lines, 1):
        if (skip is not None and n - 1 <= skip) or not raw.strip():   # up to the verb: blanks, comments
            continue
        if raw.startswith("  "):
            extend(raw[2:].rstrip())
            continue
        if _is_comment(raw):
            continue
        text = raw.strip()
        key, _, value = text.partition(" ")
        _merged(n, text, key, kind)
        m = _SUPERSEDES.match(text) if kind == "amend" else None
        if m:
            notes[:], cur = [m.group(1).strip()], _NOTE
        elif key in allowed:
            names.append((key, n, text))
            cur, fields[key] = key, value.strip()
        elif kind == "stop":
            cur = _NOTE
            notes.append(text)
        elif cur is None:
            stray = stray or (n, text)
        else:
            if cur != _NOTE:
                absorbed.append((n, text, cur))
            extend(text)
    return names, fields, "\n".join(notes), absorbed, stray


def parse(body: str) -> Block:
    """One block body -> a valid Block (§5.3). Raises Refusal (§5.4); the first fault wins:
    empty, verb syntax, a brief that opens with prose, duplicate keys, then the Block's own checks.
    Each refusal quotes the line at fault (60 chars) and says the fix."""
    lines = (body or "").splitlines()
    i = next((i for i, ln in enumerate(lines) if ln.strip() and not _is_comment(ln)), None)
    if i is None:
        raise _missing(_REQUIRED)
    verb, at = lines[i].strip(), f"line {i + 1} {_quote(lines[i])}"
    unit, rev, reason, skip = "", 0, "", i
    if verb.startswith("AMEND"):
        m = _AMEND.fullmatch(verb)
        if not m:
            raise Refusal(f"{REFUSE}AMEND needs 'AMEND <unit> rev <N>'; {at} does not match.")
        kind, unit, rev = "amend", m.group(1), int(m.group(2))
    elif verb.startswith("STOP"):
        m = _STOP.fullmatch(verb)
        if not m:
            raise Refusal(f"{REFUSE}STOP needs 'STOP <unit>'; {at} does not match.")
        kind, unit, reason = "stop", m.group(1), (m.group(2) or "").strip()
    else:
        kind, skip = "brief", None
    names, fields, note, absorbed, stray = _codec(lines, kind, skip)
    if stray:
        raise Refusal(f"{REFUSE}line {stray[0]} {_quote(stray[1])} is not a KEY line; a brief starts with TO.")
    keys = [k for k, _n, _t in names]
    dups = [k for k in dict.fromkeys(keys) if keys.count(k) > 1]
    if dups:
        n, text = next((n, t) for j, (k, n, t) in enumerate(names) if k in keys[:j])
        raise Refusal(f"{REFUSE}duplicate keys {', '.join(dups)}; line {n} {_quote(text)} repeats one. {_DUP}")
    if kind == "stop":
        note = "\n".join(p for p in (reason, note) if p)
    try:
        return Block(kind, fields, unit, rev, note)
    except Refusal as exc:
        msg = str(exc)
        if msg.startswith(f"{REFUSE}missing"):
            hint = next((a for a in absorbed if _keylike(a[1].split()[0])), None)
        elif msg.startswith(f"{REFUSE}TIER"):
            hint = next((a for a in absorbed if a[2] == "TIER"), None)
        else:
            hint = None
        if hint is None:
            raise
        raise Refusal(f"{msg} Line {hint[0]} {_quote(hint[1])} was read as part of {hint[2]}; {_FIX}.") from None


# ---- BRIEF.md: the unit folder, revisions, writer and reader -------------

@dataclass(frozen=True)
class Brief:
    """A unit's current BRIEF.md as read back. rev 0: the folder exists, BRIEF.md is missing or unreadable."""
    unit: str
    project: str                    # the registry key whose root holds the folder
    root: Path                      # that project root
    rev: int
    fields: dict                    # the `## Brief` section's KEY -> value ({} without the mark)
    text: str = field(repr=False)

    @property
    def folder(self) -> Path:
        return Path(self.root) / UNITS / self.unit

    @property
    def path(self) -> Path:
        return self.folder / "BRIEF.md"

    @property
    def to(self) -> str:
        return str(self.fields.get("TO", "")).strip()

    @property
    def sender(self) -> str:
        """The header's `from:` session (who sent this revision), or "" when the header has none."""
        m = _FROM.search(self.text)
        return m.group(1) if m else ""

    @property
    def lineage(self) -> str:
        """The header's `lineage:` id; a brief without one (written before lineages) is its own lineage."""
        m = _LINEAGE.search(self.text)
        return m.group(1) if m else self.unit

    @property
    def parent(self) -> str:
        """The header's `parent:` unit, or "" for `-` or a brief without the line (written before lineages)."""
        m = _LINEAGE.search(self.text)
        return m.group(2) if m and m.group(2) != "-" else ""

    @property
    def tier(self) -> str:
        tier = str(self.fields.get("TIER", "")).strip().lower()
        return tier if tier in TIERS else "standard"


def body(text) -> str:
    """What follows the last `## Brief` line of BRIEF.md `text`; "" without one. Searched from the end: a scan of
    every line for the mark costs more than the rest of the read, and a hook reads every brief of a project."""
    at = len(text)
    while (at := text.rfind("## Brief", 0, at)) >= 0:
        m = _MARK.match(text, at)
        if m:
            return text[m.end():]
    return ""


def standing(text) -> str:
    """The standing orders BRIEF.md `text` carries (_render): what stands between its header and its `persona:`
    line; "" when it has no such header."""
    head = text[:len(text) - len(body(text))]
    return head.partition(f"\n{_HEADER_END}\n")[2].rpartition("\npersona: ")[0].strip("\n")


def revision(folder, rev) -> str:
    """The text of BRIEF.rev<rev>.md in the unit folder, "" when it is missing or unreadable."""
    return _text(Path(folder) / f"BRIEF.rev{rev}.md") or ""


def _read(unit, project, root, text) -> Brief:
    """The Brief for BRIEF.md `text` (None: missing or unreadable -> rev 0)."""
    if text is None:
        return Brief(unit, project, Path(root), 0, {}, "")
    m = _REV.search(text)
    return Brief(unit, project, Path(root), int(m.group(1)) if m else 1, _codec(body(text).splitlines())[1], text)


def _text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def load(folder, project, root) -> Brief | None:
    """The Brief of the unit folder `folder` under `root`, the root of `project` (find() without its lookups, for
    a caller that walks them all); None for a bad id."""
    return None if unit_id_error(folder.name) else _read(folder.name, project, root, _text(folder / "BRIEF.md"))


def find(reg, unit, *, project=None) -> Brief | None:
    """The unit's Brief, or None for a bad id or when no registered project root holds its folder.
    Without `project`, the longest project key whose slug prefixes the id wins; `project` restricts
    the search to that root."""
    if unit_id_error(unit):
        return None
    if project is not None:
        keys = [project]
    else:
        keys = sorted((k for k in reg.get("projects", {}) if unit.startswith(util.slugify(k) + "-")),
                      key=len, reverse=True)
    for key in keys:
        root = units.project_root(reg, key)
        if root is not None and (root / UNITS / unit).is_dir():
            return _read(unit, key, root, _text(root / UNITS / unit / "BRIEF.md"))
    return None


def _order(unit):
    m = _ORDER.search(unit)
    return (m.group(1), int(m.group(2)), unit) if m else ("", 0, unit)


def newest(reg, project, session) -> Brief | None:
    """The project's readable brief addressed to `session` with the newest BRIEF.md mtime, or None.
    A tie goes to the later unit id: its date, then its counter `n` compared as a number (so -10 beats
    -9), then the id text. Never raises."""
    try:
        root = units.project_root(reg, project)
        if root is None or not (root / UNITS).is_dir():
            return None
        best, best_key = None, None
        for folder in (root / UNITS).iterdir():
            b = load(folder, project, root) if folder.is_dir() else None
            if b is None or b.rev == 0 or b.to != session:
                continue
            try:
                key = (b.path.stat().st_mtime_ns, _order(b.unit))
            except OSError:
                continue
            if best_key is None or key > best_key:
                best, best_key = b, key
        return best
    except Exception:   # the contract is "never raises": a malformed registry entry fails in project_root
        return None


def _allocate(root, proj, goal) -> str:
    """`<proj>-<slug>-<yyyymmdd>-<n>`: slug = the first 4 (redacted) GOAL words, n = next free for the
    project today. The folder is created here, exclusively, so concurrent relays never share an id."""
    date = f"{units.now().date():%Y%m%d}"
    goal = mask.redact(goal)[0]         # the id lands in paths, pointers, nudges and events.log
    slug = util.slugify(" ".join(goal.split()[:4])) or "unit"
    base = Path(root) / UNITS
    base.mkdir(parents=True, exist_ok=True)
    pat = re.compile(rf"^{re.escape(util.slugify(proj))}-.+-{date}-(\d+)$")
    n = 1 + max([int(m.group(1)) for m in (pat.match(p.name) for p in base.iterdir()) if m] or [0])
    while True:
        unit = f"{util.slugify(proj)}-{util.slugify(slug)}-{date}-{n}"
        try:
            (base / unit).mkdir()
            return unit
        except FileExistsError:
            n += 1


def _where(target, timeout):
    """(worktree, branch, root) for the header. A unit with no recorded worktree is shown as the project
    root marked `(main checkout)`, never `.`; `timeout` bounds the main checkout's `git branch` call
    (at or below 0 it is skipped and the branch is `-`)."""
    root = str(target.home)
    owner = target.owns_worktree
    if owner and target.worktree is not None:
        return str(target.worktree), target.branch or "-", root
    recorded = target.branch if owner else ""
    res = (shell.git(root, "branch", "--show-current", timeout=timeout)
           if root and timeout > 0 and not recorded else None)
    branch = recorded or (res.out.strip() if res is not None and res.ok else "") or "-"
    return root + (_MAIN_CHECKOUT if owner else ""), branch, root


def _render(unit, rev, supersedes, note, to, frm, at, standing, fields, lineage, parent, model=None, shown="") -> str:
    worktree, branch, root = at
    lines = [f"rev: {rev}"]
    if supersedes:
        lines.append(f"supersedes: rev {supersedes}")
        if note:
            lines.append(f"supersedes-note: {note}")
    lines += [f"unit: {unit}",
              f"to: {to}   from: {frm}",
              f"lineage: {lineage}   parent: {parent or '-'}",
              f"worktree: {worktree}   branch: {branch}"]
    if model:   # a division/feature target: the TIER's rung under the division's model (ladder.py)
        from . import config, ladder
        cfg, tier = config.load(), str(fields.get("TIER", "")).strip()
        pin = str(fields.get("MODEL") or "").strip() or None
        lines.append(f"model: {ladder.header(cfg, model, tier, pin)}   "
                     f"effort: {ladder.rung(cfg, model, tier, pin).effort} (TIER {tier or '-'})")
    lines += [f"project root: {root}   (brief + REPORT.md live under project root/{UNITS}/{unit}/)",
              *([shown] if shown else []), _HEADER_END]
    lines += ["", standing.rstrip(), "", f"persona: .claude/agents/{to}.md", "", f"## Brief {unit}"]
    for key in KEYS:
        if key in fields:
            first, *more = str(fields[key]).split("\n")
            lines.append(f"{key:<9} {first}".rstrip())
            lines += [f"  {m}" for m in more]
    return "\n".join(lines) + "\n"


def write(block: Block, target: "roster.Member", sender: str, standing: str, *, prior: Brief | None = None,
          timeout: float = 0.5, lineage: str | None = None, parent: str | None = None,
          model: str | None = None, shown=()) -> Brief:
    """Write the next revision of a brief for `target` (a roster.Member) from `sender` (a session):
    BRIEF.rev<N>.md, then BRIEF.md. A "brief" block allocates a new unit folder (rev 1); an "amend"
    block needs `prior` (find()) and merges its fields over prior.fields. TO is always target.session.
    Raises ValueError for a STOP block, an AMEND without prior, a brief with prior, or a target without
    a project root. `lineage`/`parent` head a new brief (default: the new unit starts its own lineage,
    no parent); an AMEND keeps the prior's. `model` (a division/feature target's) adds the `model:` line. `shown`
    (pictures.Picture): saved in the unit folder; the header names every picture there."""
    if block.kind == "stop":
        raise ValueError("a STOP block writes no brief")
    if block.kind == "amend" and prior is None:
        raise ValueError(f"AMEND {block.unit} needs the prior Brief")
    if block.kind == "brief" and prior is not None:
        raise ValueError("a new brief takes no prior Brief")
    if target.home is None:
        raise ValueError(f"{target.session} has no project root")
    from . import pictures      # only a dispatch writes: the hooks that read briefs do without it
    if block.kind == "amend":
        unit, project, root = prior.unit, prior.project, Path(prior.root)
        rev, supersedes = prior.rev + 1, prior.rev
        if block.rev != rev:
            log.log("hooks", f"dispatch: AMEND {unit} said rev {block.rev}; using {rev}")
        fields = {**prior.fields, **block.fields, "TO": target.session}
        lineage, parent = prior.lineage, prior.parent
    else:
        project, root = target.project, Path(target.home)
        unit = _allocate(root, project, block.fields["GOAL"])
        rev, supersedes = 1, 0
        fields = {**block.fields, "TO": target.session}
        lineage = lineage or unit
    folder = root / UNITS / unit
    pictures.save(folder, rev, shown)
    text = _render(unit, rev, supersedes, block.note if block.kind == "amend" else "", target.session, sender,
                   _where(target, timeout), standing, fields, lineage, parent, model, pictures.line(folder))
    util.atomic_write(folder / f"BRIEF.rev{rev}.md", text)
    util.atomic_write(folder / "BRIEF.md", text)
    return _read(unit, project, root, text)
