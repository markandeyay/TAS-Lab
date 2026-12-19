"""Edit operators on input sequences. Pure functions from one sequence to another.

Inputs come in runs: stretches of one button mask. Deleting any frame of a run gives the same
sequence, so the distinct single-frame deletions number one per run, not one per frame.
"""

from __future__ import annotations

import random
from typing import Callable, Iterator

from ..movie import Inputs, runs

# -- exhaustive neighborhoods, for scans ------------------------------------


def removals(inputs: Inputs) -> Iterator[Inputs]:
    """One frame less of each run: everything after happens a frame sooner."""
    for start, _, _ in runs(inputs):
        yield inputs[:start] + inputs[start + 1:]


def boundary_shifts(inputs: Inputs) -> Iterator[Inputs]:
    """Each change of input made one frame earlier or one frame later, length unchanged."""
    for start, length, mask in runs(inputs)[1:]:
        yield inputs[:start - 1] + (mask,) + inputs[start:]              # earlier
        if length > 1:
            yield inputs[:start] + (inputs[start - 1],) + inputs[start + 1:]    # later


def substitutions(inputs: Inputs, alphabet: tuple[int, ...]) -> Iterator[Inputs]:
    """Every sequence that differs in exactly one frame."""
    for index, current in enumerate(inputs):
        for mask in alphabet:
            if mask != current:
                yield inputs[:index] + (mask,) + inputs[index + 1:]


def single_edits(inputs: Inputs, alphabet: tuple[int, ...]) -> list[Inputs]:
    """The union of the three neighborhoods above, without duplicates, in a fixed order."""
    out = dict.fromkeys(removals(inputs))
    out.update(dict.fromkeys(boundary_shifts(inputs)))
    out.update(dict.fromkeys(substitutions(inputs, alphabet)))
    out.pop(inputs, None)
    return list(out)


# -- random moves, for stochastic search -------------------------------------

Move = Callable[[random.Random, Inputs, tuple[int, ...]], "Inputs | None"]


def _resize(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """One run a frame longer or shorter; everything after moves with it."""
    start, _, mask = rng.choice(runs(inputs))
    if rng.random() < 0.5:
        return inputs[:start] + (mask,) + inputs[start:]
    return inputs[:start] + inputs[start + 1:]


def _transfer(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """A frame taken from one run and given to another up to three runs away: same length,
    different timing."""
    table = runs(inputs)
    if len(table) < 2:
        return None
    i = rng.randrange(len(table))
    j = min(max(i + rng.choice((-3, -2, -1, 1, 2, 3)), 0), len(table) - 1)
    if i == j:
        return None
    giver, taker = table[i][0], table[j]
    shorter = inputs[:giver] + inputs[giver + 1:]
    at = taker[0] - 1 if taker[0] > giver else taker[0]
    return shorter[:at] + (taker[2],) + shorter[at:]


def _slide(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """A stretch of input performed one or two frames sooner or later."""
    if len(inputs) < 6:
        return None
    a = rng.randrange(2, len(inputs) - 2)
    b = rng.randrange(a + 1, min(a + 12, len(inputs)))
    k = rng.choice((1, 2))
    if rng.random() < 0.5:
        return inputs[:a - k] + inputs[a:b] + inputs[a - k:a] + inputs[b:]
    if b + k > len(inputs):
        return None
    return inputs[:a] + inputs[b:b + k] + inputs[a:b] + inputs[b + k:]


def _stretch(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """Two to six consecutive frames set to one input."""
    if len(inputs) < 2:
        return None
    a = rng.randrange(len(inputs) - 1)
    b = min(a + rng.randrange(2, 7), len(inputs))
    return inputs[:a] + (rng.choice(alphabet),) * (b - a) + inputs[b:]


def _insert(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """One to four frames of one input put in; everything after comes later."""
    a = rng.randrange(len(inputs) + 1)
    return inputs[:a] + (rng.choice(alphabet),) * rng.randrange(1, 5) + inputs[a:]


def _set(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """One frame set to one input."""
    a = rng.randrange(len(inputs))
    return inputs[:a] + (rng.choice(alphabet),) + inputs[a + 1:]


def _swap(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """Two neighboring runs change places."""
    table = runs(inputs)
    if len(table) < 2:
        return None
    (a, n, _), (b, m, _) = table[i := rng.randrange(len(table) - 1)], table[i + 1]
    return inputs[:a] + inputs[b:b + m] + inputs[a:a + n] + inputs[b + m:]


MOVES: dict[str, Move] = {
    "resize": _resize, "transfer": _transfer, "slide": _slide, "stretch": _stretch,
    "insert": _insert, "set": _set, "swap": _swap,
}
_NAMES = sorted(MOVES)


def random_move(rng: random.Random, inputs: Inputs, alphabet: tuple[int, ...]) -> Inputs | None:
    """One move drawn uniformly, or two in succession a third of the time.

    Pairs matter: some improvements need two coordinated changes, each harmful alone.
    Returns None when the draw does not fit or changes nothing."""
    if not inputs:
        return None
    out = MOVES[rng.choice(_NAMES)](rng, inputs, alphabet)
    if out and rng.random() < 1 / 3:
        out = MOVES[rng.choice(_NAMES)](rng, out, alphabet)
    return out if out and out != inputs else None
