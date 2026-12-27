"""The owner's pictures go with the brief (R-DISPATCH-12).

The owner shows with a screenshot what they mean, and a worker sees only its brief. So `orche dispatch` copies the
pictures out of Main's own session file into the unit folder, `pictures/rev<N>-image<number>.<ext>`, and the brief's
header names them (line()). A block takes the ones it names (`[Image #3]`, as the owner's message shows them, however
old); a block that names none takes what the owner sent since Main's last brief or in the turn that runs, at most MOST
of the last FRESH_S.

Claude Code keeps a picture in the row of the message it came with: a `user` row, or an `attachment` row
(`queued_command`) when the owner typed it while Main was working; `imagePasteIds` are its numbers. They start at 1
again when the session is reopened: the newest picture of a number counts. Nothing here ever keeps a brief from going
out.
"""
import base64
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import log, units

FOLDER = "pictures"
MOST, FRESH_S = 10, 12 * 3600
_MARK = re.compile(r"\[Image #(\d+)\]")
_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
_NAME = re.compile(r"rev(\d+)-image(\d+)\.\w+")


@dataclass(frozen=True)
class Picture:
    number: int
    at: float           # when it was sent (epoch seconds)
    ext: str
    data: str = field(repr=False)       # base64


@dataclass(frozen=True)
class Sent:
    """What the owner sent Main: {number: its newest Picture}; those since `since` go to a block that names none."""
    pictures: dict
    since: float

    def of(self, text) -> tuple:
        """(the pictures for a block with this text, the numbers it names that are not there)."""
        named = numbers(text)
        if named:
            return [self.pictures[n] for n in named if n in self.pictures], [n for n in named if n not in self.pictures]
        new = sorted((p for p in self.pictures.values() if p.at >= self.since), key=lambda p: (p.at, p.number))
        return new[-MOST:], []


def numbers(text) -> list:
    """The picture numbers `text` names (`[Image #<n>]`), in order."""
    return sorted({int(n) for n in _MARK.findall(str(text or ""))})


def sent(since, text) -> Sent | None:
    """The owner's pictures in the session file of the Claude session this process runs under: those sent since `since`
    (epoch seconds) and those `text` names. None without such a file."""
    file = _session_file()
    if file is None:
        return None
    named, found = set(numbers(text)), {}
    for p in _all(file):
        if p.at >= since or p.number in named:
            found[p.number] = p
    return Sent(found, since)


def _session_file():
    """`<Claude's projects folder>/*/<session id>.jsonl`; Claude Code names the session to every command it runs."""
    from .hr import panes       # hr is a large package: only when a dispatch looks for pictures
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    return next(panes.claude_projects().glob(f"*/{sid}.jsonl"), None) if re.fullmatch(r"[A-Za-z0-9-]+", sid) else None


def _all(file):
    """Every picture of the owner's messages in `file`, oldest first."""
    with open(file, "rb") as fh:
        for raw in fh:
            if b'"imagePasteIds"' in raw:
                try:
                    yield from _of_row(json.loads(raw))
                except (ValueError, KeyError, TypeError, AttributeError):     # cut short, or a shape of another version
                    continue


def _of_row(row) -> list:
    part = row["attachment"] if row["type"] == "attachment" else row
    content = part["prompt"] if part is not row else row["message"]["content"]
    at = units.parse_iso(row["timestamp"].replace("Z", "+00:00")).timestamp()
    images = [x["source"] for x in content if x.get("type") == "image"]
    return [Picture(int(n), at, _EXT[s["media_type"]], s["data"].strip())
            for n, s in zip(part["imagePasteIds"], images)]


def save(folder, rev, pictures) -> None:
    """Write `pictures` into the unit folder as revision `rev`'s."""
    for p in pictures:
        path = Path(folder) / FOLDER / f"rev{rev}-image{p.number}.{p.ext}"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(p.data))
        except (OSError, ValueError) as exc:
            log.log("hooks", f"dispatch: picture {p.number} not saved in {folder}: {type(exc).__name__}: {exc}")


def new(folder, rev=0) -> list:
    """The unit's pictures that came after revision `rev`, oldest first."""
    try:
        found = [(int(m.group(1)), int(m.group(2)), p) for p in (Path(folder) / FOLDER).iterdir()
                 if (m := _NAME.fullmatch(p.name))]
    except OSError:
        return []
    return [p for n, _number, p in sorted(found) if n > rev]


def line(folder) -> str:
    """The header line of the unit's BRIEF.md; "" without a picture."""
    found = ", ".join(map(str, new(folder)))
    return found and "pictures from the owner (look at the ones this brief is about): " + found


def told(pictures, missing) -> str:
    """What `orche dispatch` adds to the block's line."""
    n = [str(p.number) for p in pictures]
    out = (f"; the owner's picture{'s' if len(n) > 1 else ''} {', '.join(n)} go{'' if len(n) > 1 else 'es'} with it"
           if n else "")
    if missing:
        out += (f"; {', '.join(f'[Image #{n}]' for n in missing)} {'are' if len(missing) > 1 else 'is'} not in this "
                f"conversation: the worker does not see {'them' if len(missing) > 1 else 'it'}")
    return out
