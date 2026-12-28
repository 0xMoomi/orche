"""Main's replies, kept for a reader outside its window (R-VIS-8): an add-on that follows this project from another
machine.

`flow/<p>/replies.jsonl`, written by the Stop hook of Main's window (dispatch._closing), one JSON row a reply, oldest
first: {project, at, by, tag, asks, whole, text[, cut]}. `at`: when it ended, to the microsecond, so that a reader can
tell the rows it saw; `by`: whom it answers (owner, also when they wrote into a turn Orche started; orche; unknown);
`tag`: its closing line's (none); `asks`: it puts a new question to the owner (the open question again is not new);
`whole`: it tells everything the owner had not seen until then (unseen.replied), so it stands for the replies before
it; `text`: masked, at most TEXT_MAX characters (`cut`). A reply to Staff alone is not kept.

A row is one append, so `tail -F` can follow the file; past MOST rows it is written anew with the newest KEEP, which
such a reader sees from its start.
"""
import json
import os

from .. import log, mask, units, util
from . import guard

FILE = "replies.jsonl"
KEEP, MOST = 100, 200
TEXT_MAX = 12000


def path(project):
    return guard.folder(project) / FILE


def keep(project, by, tag, text, asks, whole=False) -> None:
    """Append one reply. Never raises: the Stop hook goes on without it."""
    try:
        text = mask.redact(str(text or ""))[0].strip()
        row = {"project": project, "at": units.now().isoformat(timespec="microseconds"), "by": by, "tag": tag,
               "asks": bool(asks), "whole": bool(whole), "text": text[:TEXT_MAX]}
        if len(text) > TEXT_MAX:
            row["cut"] = True
        _append(path(project), json.dumps(row, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001
        log.log("hooks", f"replies: {project}: {type(exc).__name__}: {exc}")


def _append(file, line) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(file, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        size = os.lseek(fd, 0, os.SEEK_END)
        torn = size and os.pread(fd, 1, size - 1) != b"\n"      # a row cut short by a crash
        os.write(fd, (("\n" if torn else "") + line).encode("utf-8"))
    finally:
        os.close(fd)
    rows = file.read_bytes().split(b"\n")[:-1]      # on the newline alone: a reply may hold other line separators
    if len(rows) > MOST:
        util.atomic_write(file, b"".join(row + b"\n" for row in rows[-KEEP:]).decode("utf-8", "replace"), mode=0o600)
