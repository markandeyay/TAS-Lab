"""Causeway: a small deterministic runner with a known optimum.

The player runs right along a line of cells toward a goal. Four mechanics make the course
hard for greedy search while keeping the state space small enough to solve exactly:

* momentum      speed builds by one cell per frame up to a cap, so a lost frame costs more later;
* jump length   a jump lasts longer while the button is held; walls must be crossed in the
                air and low ceilings on the ground, so each jump has a right length;
* cyclic gates  a gate is open during part of a fixed cycle. Arriving one frame sooner is worth
                nothing unless it catches an earlier opening, and then it is worth a whole cycle;
* boost pads    standing still on a pad and pressing down raises the speed cap from then on,
                which is slower now and faster later.

Everything here is invented for this project. No commercial game's data or behavior is used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import lcm

from ..environment import Observation
from ..movie import Inputs, Movie

RIGHT, JUMP, DOWN = 1, 2, 4
ALPHABET = (0, RIGHT, JUMP, RIGHT | JUMP, DOWN)
BUTTON_NAMES = {RIGHT: "right", JUMP: "jump", DOWN: "down"}

TAKEOFF = 2     # frames in the air after leaving the ground
GRIP = 3        # extra frames a held jump button can add

# (cell, speed, frames of air left, grip left, boosted, frame)
State = tuple[int, int, int, int, bool, int]


@dataclass(frozen=True)
class Course:
    name: str
    length: int
    walls: frozenset[int] = frozenset()                  # cells enterable only in the air
    ceilings: tuple[tuple[int, int], ...] = ()           # cell ranges enterable only on the ground
    gates: tuple[tuple[int, int, int], ...] = ()         # (cell, period, open): open while frame % period < open
    pads: frozenset[int] = frozenset()
    top_speed: int = 3
    boosted_speed: int = 5
    horizon: int = 600
    _low: frozenset[int] = field(init=False, repr=False, compare=False)
    _gates: dict[int, tuple[int, int]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        cells = frozenset(c for first, last in self.ceilings for c in range(first, last + 1))
        object.__setattr__(self, "_low", cells)
        object.__setattr__(self, "_gates", {cell: (period, opened) for cell, period, opened in self.gates})
        if self.walls & cells:
            raise ValueError("a cell cannot be both a wall and under a ceiling")

    @property
    def cycle(self) -> int:
        """Frames after which every gate is back in the same phase."""
        return lcm(1, *(period for _, period, _ in self.gates))

    def start(self) -> State:
        return (0, 0, 0, 0, False, 0)

    def step(self, state: State, buttons: int) -> State:
        x, v, air, grip, boosted, t = state
        t += 1
        if air:
            if buttons & JUMP and grip:
                grip -= 1                     # still held: the jump lasts one frame longer
            else:
                grip = 0
                air -= 1
        else:
            if buttons & DOWN and v == 0 and x in self.pads:
                boosted = True
            cap = self.boosted_speed if boosted else self.top_speed
            v = min(v + 1, cap) if buttons & RIGHT else max(v - 1, 0)
            if buttons & JUMP:
                air, grip = TAKEOFF, GRIP
        for cell in range(x + 1, x + v + 1):
            gate = self._gates.get(cell)
            if (
                (cell in self.walls and not air)
                or (cell in self._low and air)
                or (gate is not None and t % gate[0] >= gate[1])
            ):
                v = air = grip = 0            # stopped dead in front of the obstacle
                break
            x = cell
        return (x, v, air, grip, boosted, t)


class Causeway:
    """The :class:`~taslab.environment.Environment` adapter for a :class:`Course`."""

    alphabet = ALPHABET

    def __init__(self, course: Course) -> None:
        self.course = course
        self.horizon = course.horizon
        self._state = course.start()

    def identity(self) -> dict[str, object]:
        c = self.course
        return {
            "game": "causeway", "rules": 1, "course": c.name, "length": c.length,
            "walls": sorted(c.walls), "ceilings": [list(r) for r in c.ceilings],
            "gates": [list(g) for g in c.gates], "pads": sorted(c.pads),
            "top_speed": c.top_speed, "boosted_speed": c.boosted_speed, "horizon": c.horizon,
        }

    def reset(self) -> None:
        self._state = self.course.start()

    def step(self, buttons: int) -> bool:
        self._state = self.course.step(self._state, buttons)
        return self._state[0] >= self.course.length

    def save(self) -> State:
        return self._state

    def load(self, snapshot: object) -> None:
        self._state = snapshot  # type: ignore[assignment]

    def observe(self) -> Observation:
        x, v, air, _, boosted, t = self._state
        kind = (x // 8, v, bool(air), boosted, t % self.course.cycle)
        return Observation(frame=t, progress=x, state=self._state, kind=kind)


def baseline(course: Course, pause_every: int = 9) -> Movie:
    """A plausible first attempt, and the reference every experiment starts from.

    It holds right, takes a full-length jump at every wall, ignores the pads, hesitates for a
    frame whenever an obstacle stops it and idles one frame in every ``pause_every``. It
    finishes the course and leaves room for improvement of every kind the course offers."""
    inputs: list[int] = []
    state = course.start()
    while state[0] < course.length and len(inputs) < course.horizon:
        x, v, air, _, _, _ = state
        wall_near = any(cell in course.walls for cell in range(x + 1, x + 2 * max(v, 1) + 2))
        if air or wall_near:
            buttons = RIGHT | JUMP
        elif pause_every and len(inputs) % pause_every == pause_every - 1:
            buttons = 0
        else:
            buttons = RIGHT
        after = course.step(state, buttons)
        stopped = after[0] == x and after[1] == 0 and not after[2]
        if stopped and inputs and inputs[-1] != 0:
            buttons, after = 0, course.step(state, 0)
        inputs.append(buttons)
        state = after
    if state[0] < course.length:
        raise ValueError(f"the baseline policy does not finish course {course.name!r}")
    return Movie(tuple(inputs))


def optimum(course: Course) -> tuple[int, Inputs]:
    """The fewest frames to the goal and one movie that achieves it, by breadth-first search.

    Two states with the same cell, speed, jump, boost and gate phase have the same future, so
    the search visits each such class once. This is the ground truth the search methods are
    measured against; it is feasible only because the game is small."""
    cycle = course.cycle
    start = course.start()
    key = start[:5] + (0,)
    parent: dict[tuple, tuple | None] = {key: None}
    frontier = [(key, start)]
    for frame in range(1, course.horizon + 1):
        following = []
        for key, state in frontier:
            for buttons in ALPHABET:
                after = course.step(state, buttons)
                if after[0] >= course.length:
                    inputs, at = [buttons], key
                    while parent[at] is not None:
                        at, pressed = parent[at]  # type: ignore[misc]
                        inputs.append(pressed)
                    return frame, tuple(reversed(inputs))
                after_key = after[:5] + (after[5] % cycle,)
                if after_key not in parent:
                    parent[after_key] = (key, buttons)
                    following.append((after_key, after))
        frontier = following
    raise ValueError(f"course {course.name!r} cannot be finished within its horizon")


_WALLS = frozenset({22, 64, 101, 150, 197})
_CEILINGS = ((25, 29), (67, 70), (153, 156))

COURSES = {
    course.name: course
    for course in (
        Course("sprint", 40, walls=frozenset({14, 27})),
        Course("jumps", 70, walls=frozenset({15, 38, 55}), ceilings=((18, 22), (41, 44), (58, 60))),
        Course("gates", 80, walls=frozenset({15, 40}), gates=((33, 14, 2), (58, 20, 3))),
        Course("pad", 110, walls=frozenset({60}), pads=frozenset({12})),
        # The demonstration course. The one pad sits where a player waiting at a gate stands.
        Course(
            "tour", 240, walls=_WALLS, ceilings=_CEILINGS,
            gates=((45, 10, 4), (90, 6, 2), (128, 10, 4), (176, 6, 2), (215, 10, 3)),
            pads=frozenset({127}),
        ),
        # Harder: the optimum needs a deliberate stop on the first pad, far from any gate.
        Course(
            "summit", 240, walls=_WALLS, ceilings=_CEILINGS,
            gates=((45, 8, 3), (90, 8, 3), (128, 8, 3), (176, 8, 3), (215, 8, 3)),
            pads=frozenset({10, 127}),
        ),
    )
}
