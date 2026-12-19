"""The registry of games an experiment can name."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from typing import Callable

from ..environment import EnvironmentFactory
from ..movie import Movie
from . import causeway


@dataclass(frozen=True)
class Game:
    """A named environment together with the movie experiments start from.

    ``make`` must be picklable (a module-level function or a ``functools.partial`` of one) so
    that worker processes can build their own environment. ``optimum``, when the game can
    compute it, returns the fewest frames in which the goal can be reached."""

    name: str
    summary: str
    make: EnvironmentFactory
    reference: Callable[[], Movie]
    optimum: Callable[[], int] | None = None


GAMES: dict[str, Game] = {}


def register_game(game: Game) -> None:
    if game.name in GAMES:
        raise ValueError(f"a game named {game.name!r} is already registered")
    GAMES[game.name] = game


def get_game(name: str) -> Game:
    try:
        return GAMES[name]
    except KeyError:
        raise KeyError(f"unknown game {name!r}; known games: {', '.join(sorted(GAMES))}") from None


def _make_causeway(course: str) -> causeway.Causeway:
    return causeway.Causeway(causeway.COURSES[course])


def _reference(course: str) -> Movie:
    return causeway.baseline(causeway.COURSES[course])


def _optimum(course: str) -> int:
    return causeway.optimum(causeway.COURSES[course])[0]


for _name, _course in causeway.COURSES.items():
    _features = [f"{len(_things)} {_noun}" + "s" * (len(_things) != 1)
                 for _noun, _things in (("wall", _course.walls), ("gate", _course.gates), ("pad", _course.pads))
                 if _things]
    register_game(Game(
        name=f"causeway/{_name}",
        summary=f"synthetic runner, {_course.length} cells, " + ", ".join(_features),
        make=partial(_make_causeway, _name),
        reference=partial(_reference, _name),
        optimum=partial(_optimum, _name),
    ))
