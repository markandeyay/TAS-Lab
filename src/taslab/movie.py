"""Input movies: one button mask per frame, with a canonical encoding and identity."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterable

Inputs = tuple[int, ...]

MAGIC = b"taslab-movie 1"
MAX_FRAMES = 10_000_000
MAX_MASK = 2**32 - 1
MAX_BYTES = len(MAGIC) + 1 + MAX_FRAMES * 11     # every row at its longest: ten digits and a newline


class MovieError(ValueError):
    """The bytes are not a canonical movie."""


@dataclass(frozen=True, slots=True)
class Movie:
    """An immutable input sequence. Frame ``i`` holds the buttons applied from state ``i`` to ``i + 1``."""

    inputs: Inputs

    def __post_init__(self) -> None:
        if not isinstance(self.inputs, tuple):
            object.__setattr__(self, "inputs", tuple(self.inputs))
        if len(self.inputs) > MAX_FRAMES:
            raise MovieError("too many frames")
        for mask in self.inputs:
            if type(mask) is not int or not 0 <= mask <= MAX_MASK:
                raise MovieError(f"invalid button mask {repr(mask)[:40]}")

    def __len__(self) -> int:
        return len(self.inputs)

    def encode(self) -> bytes:
        """Canonical bytes: a header line, then one decimal mask per line, LF endings."""
        return MAGIC + b"\n" + "".join(f"{mask}\n" for mask in self.inputs).encode("ascii")

    @classmethod
    def decode(cls, data: bytes) -> "Movie":
        """Parse canonical bytes. Anything that would not re-encode to the same bytes is
        rejected, so a movie has exactly one byte representation and one SHA-256."""
        if len(data) > MAX_BYTES:
            raise MovieError("movie file too large")
        if not data.endswith(b"\n"):
            raise MovieError("truncated movie")
        header, *rows = data[:-1].split(b"\n")
        if header != MAGIC:
            raise MovieError("not a taslab movie")
        for number, row in enumerate(rows):
            # Checked before int(): a row of millions of digits would be slow to convert.
            if not 1 <= len(row) <= 10 or not row.isdigit():
                raise MovieError(f"malformed row {number + 2}")
        movie = cls(tuple(int(row) for row in rows))
        if movie.encode() != data:
            raise MovieError("non-canonical encoding")
        return movie

    @property
    def sha256(self) -> str:
        return inputs_sha256(self.inputs)


def inputs_sha256(inputs: Inputs) -> str:
    """SHA-256 of the canonical encoding of ``inputs``, without building a Movie."""
    return hashlib.sha256(MAGIC + b"\n" + "".join(f"{mask}\n" for mask in inputs).encode("ascii")).hexdigest()


def runs(inputs: Iterable[int]) -> list[tuple[int, int, int]]:
    """Maximal stretches of one input as ``(start, length, mask)``."""
    out: list[tuple[int, int, int]] = []
    for index, mask in enumerate(inputs):
        if out and out[-1][2] == mask:
            start, length, _ = out[-1]
            out[-1] = (start, length + 1, mask)
        else:
            out.append((index, 1, mask))
    return out
