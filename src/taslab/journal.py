"""An append-only, hash-chained record of an experiment.

Each line is one JSON record that names the SHA-256 of the line before it. Changing,
inserting, removing or reordering a completed line breaks its link to the next one. The
append-only discipline makes recovery simple: after a crash, whatever complete lines exist
are trusted and a partial last line is discarded.

The chain shows that a file is internally consistent. It does not show who wrote it: someone
who rewrites every line can produce another consistent file with a different final hash.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Iterator

from .environment import canonical

GENESIS = "0" * 64
_KEYS = {"seq", "kind", "prev", "body"}


class JournalCorrupt(Exception):
    """A complete record is malformed or does not continue the chain."""


class JournalBusy(Exception):
    """Another process has the journal open for writing."""


def read(path: Path | str) -> tuple[list[dict], str, int]:
    """Parse and check a journal without modifying it.

    Returns the records, the chain head and the number of bytes in a partial last line."""
    data = Path(path).read_bytes()
    complete, newline, torn = data.rpartition(b"\n")
    records: list[dict] = []
    head = GENESIS
    for number, line in enumerate(complete.split(b"\n") if newline else []):
        try:
            record = json.loads(line)
            well_formed = (
                isinstance(record, dict)
                and set(record) == _KEYS
                and type(record["seq"]) is int and record["seq"] == number
                and type(record["kind"]) is str
                and type(record["body"]) is dict
                and record["prev"] == head
                and canonical(record) == line
            )
        except (ValueError, TypeError, RecursionError):
            well_formed = False
        if not well_formed:
            raise JournalCorrupt(f"{path}: record {number} is malformed or does not continue the chain")
        records.append(record)
        head = hashlib.sha256(line).hexdigest()
    return records, head, len(torn)


def _lock(file) -> None:
    """Take an exclusive lock that the operating system releases when the process ends.

    On Windows the locked byte lies far beyond the end of the file, so readers are not
    blocked; on POSIX the lock is advisory."""
    try:
        if os.name == "nt":
            import msvcrt
            file.seek(2**40)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise JournalBusy("the journal is open in another process") from None


class Journal:
    """A journal opened for appending by one process. Existing records are checked first."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._file = self.path.open("ab")
        try:
            _lock(self._file)
            self.records, self.head, torn = read(self.path)
            if torn:
                # A write was interrupted. Nothing after the last newline was ever acknowledged.
                self._file.truncate(self.path.stat().st_size - torn)
        except BaseException:
            self._file.close()
            raise

    def append(self, kind: str, body: dict) -> dict:
        record = {"seq": len(self.records), "kind": kind, "prev": self.head, "body": body}
        line = canonical(record)
        self._file.write(line + b"\n")
        # Flushed to the operating system on every record, so a killed process loses nothing.
        # Forced to disk only by sync(): one fsync per record would dominate a fast search.
        self._file.flush()
        self.records.append(record)
        self.head = hashlib.sha256(line).hexdigest()
        return record

    def sync(self) -> None:
        self._file.flush()
        os.fsync(self._file.fileno())

    def close(self) -> None:
        if not self._file.closed:
            self.sync()
            self._file.close()

    def of_kind(self, kind: str) -> Iterator[dict]:
        return (record["body"] for record in self.records if record["kind"] == kind)

    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
