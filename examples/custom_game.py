"""A complete game adapter in one file: a counter that must reach a target.

Each frame the player presses INC (add one), DBL (double) or nothing. The goal is to reach
the target exactly; overshooting resets the counter to zero. The reference movie only ever
increments, so the search has to discover doubling.

Run an experiment on it without installing anything:

    python -m taslab --plugin examples.custom_game run --game counter/45 --budget 20000 --out runs/counter
    python -m taslab --plugin examples.custom_game verify runs/counter
"""

from functools import partial

from taslab.environment import Observation
from taslab.games import Game, register_game
from taslab.movie import Movie

INC, DBL = 1, 2


class Counter:
    alphabet = (0, INC, DBL)
    horizon = 400

    def __init__(self, target: int) -> None:
        self.target = target
        self.reset()

    def identity(self) -> dict:
        return {"game": "counter", "rules": 1, "target": self.target, "horizon": self.horizon}

    def reset(self) -> None:
        self.value, self.frame = 0, 0

    def step(self, buttons: int) -> bool:
        self.frame += 1
        if buttons == INC:
            self.value += 1
        elif buttons == DBL:
            self.value *= 2
        if self.value > self.target:
            self.value = 0
        return self.value == self.target

    def save(self) -> tuple[int, int]:
        return (self.value, self.frame)

    def load(self, snapshot: tuple[int, int]) -> None:
        self.value, self.frame = snapshot

    def observe(self) -> Observation:
        return Observation(frame=self.frame, progress=self.value, state=(self.value, self.frame))


def make(target: int) -> Counter:
    return Counter(target)


def reference(target: int) -> Movie:
    return Movie((INC,) * target)


def optimum(target: int) -> int:
    """Fewest presses: one per binary digit after the first, plus one per set bit."""
    return target.bit_length() - 1 + bin(target).count("1")


register_game(Game(
    name="counter/45",
    summary="reach 45 by incrementing and doubling",
    make=partial(make, 45),
    reference=partial(reference, 45),
    optimum=partial(optimum, 45),
))
