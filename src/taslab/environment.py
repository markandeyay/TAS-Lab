"""The adapter interface between the engine and anything that can be replayed deterministically."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Callable, Hashable, Mapping, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Observation:
    """What the engine may read at a frame boundary.

    ``state`` is compared across replays to detect divergence, so it should hold every value
    the adapter can observe cheaply. ``progress`` orders runs that have not finished: larger is
    closer to the goal. ``kind`` is an optional coarse label of the state; search methods that
    preserve diversity keep one candidate per label. It is written to the journal, so it must
    be built from numbers, strings, booleans, None and tuples of those.
    """

    frame: int
    progress: int
    state: tuple
    kind: Hashable = ()


@runtime_checkable
class Environment(Protocol):
    """A deterministic system driven by one button mask per frame.

    The contract the rest of the engine relies on:

    * ``reset()`` followed by the same inputs always produces the same observations;
    * ``load(save())`` restores a state from which execution continues exactly as it would
      have without the round trip;
    * ``identity()`` names everything that determines behavior (game, version, settings), so
      that results obtained under one identity are never compared with another.
    """

    alphabet: tuple[int, ...]
    """The button masks a movie may contain."""

    horizon: int
    """Frames after which an unfinished run is abandoned."""

    def identity(self) -> Mapping[str, object]:
        """Everything that determines behavior, as plain JSON values."""

    def reset(self) -> None:
        """Return to the power-on state."""

    def step(self, buttons: int) -> bool:
        """Advance one frame. True once the goal has been reached."""

    def save(self) -> object:
        """An opaque snapshot of the current state, valid for this environment's identity."""

    def load(self, snapshot: object) -> None:
        """Restore a state returned by ``save`` on an environment with the same identity."""

    def observe(self) -> Observation:
        """The current frame boundary, as the engine may see it."""


EnvironmentFactory = Callable[[], Environment]


def canonical(value: object) -> bytes:
    """Deterministic JSON bytes, the basis of every digest in an evidence record."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()
