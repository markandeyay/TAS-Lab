"""Deterministic replay from power-on, traces, and the checks that make a replay trustworthy."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .environment import Environment, EnvironmentFactory
from .movie import Movie


class IllegalInput(ValueError):
    """A movie holds a button mask outside the environment's alphabet."""


@dataclass(frozen=True, slots=True)
class Run:
    """The outcome of playing a movie from power-on.

    ``states[i]`` is the observable state after ``i + 1`` frames. ``finished_at`` is the number
    of frames after which the goal was first reached, or None. Inputs after that frame are not
    played.
    """

    finished_at: int | None
    frames_played: int
    progress: int
    states: tuple[tuple, ...]

    @property
    def digest(self) -> str:
        """SHA-256 over every observed state, in order."""
        h = hashlib.sha256()
        for state in self.states:
            h.update(repr(state).encode("utf-8"))
            h.update(b"\n")
        return h.hexdigest()


def replay(env: Environment, movie: Movie) -> Run:
    """Play ``movie`` on ``env`` from power-on and record the state at every frame boundary."""
    legal = frozenset(env.alphabet)
    env.reset()
    states: list[tuple] = []
    finished_at = None
    for buttons in movie.inputs[: env.horizon]:
        if buttons not in legal:
            raise IllegalInput(f"frame {len(states)}: mask {buttons} is not in the alphabet")
        done = env.step(buttons)
        states.append(env.observe().state)
        if done:
            finished_at = len(states)
            break
    return Run(finished_at, len(states), env.observe().progress, tuple(states))


def first_divergence(a: Run, b: Run) -> int | None:
    """The first frame boundary (1-based) at which two runs differ, or None if they agree.

    A run that stops early diverges at the first boundary the other still has."""
    for index, (left, right) in enumerate(zip(a.states, b.states)):
        if left != right:
            return index + 1
    if len(a.states) != len(b.states):
        return min(len(a.states), len(b.states)) + 1
    return None


def check_determinism(make_env: EnvironmentFactory, movie: Movie, repeats: int = 3) -> Run:
    """Replay on ``repeats`` freshly built environments and require identical traces."""
    if repeats < 2:
        raise ValueError("determinism needs at least two replays")
    first = replay(make_env(), movie)
    for attempt in range(1, repeats):
        at = first_divergence(first, replay(make_env(), movie))
        if at is not None:
            raise AssertionError(f"replay {attempt + 1} diverged from replay 1 at frame {at}")
    return first


def check_snapshots(make_env: EnvironmentFactory, movie: Movie, every: int = 7) -> None:
    """Require that continuing from a snapshot matches uninterrupted execution.

    At every ``every``-th boundary the state is saved, the environment is driven somewhere
    else, the snapshot is loaded, and play continues. The resulting trace must equal the
    uninterrupted one. This is the property that lets a search reuse work between candidates."""
    reference = replay(make_env(), movie)
    env = make_env()
    env.reset()
    for index, buttons in enumerate(movie.inputs[: reference.frames_played]):
        if index % every == 0:
            snapshot = env.save()
            for mask in env.alphabet:        # disturb the live state before restoring it
                env.step(mask)
            env.load(snapshot)
        env.step(buttons)
        if env.observe().state != reference.states[index]:
            raise AssertionError(f"continuation from a snapshot diverged at frame {index + 1}")
