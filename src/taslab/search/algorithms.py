"""Search algorithms. Each tries to improve ``problem.reference`` within the budget.

An algorithm is a function ``(problem, rng, **options) -> None``. It proposes candidates in
batches through ``problem.evaluate`` and reads back scores; the problem records the best
candidate and ends the search by raising ``SearchEnded`` when the budget is spent or nothing
new is being proposed. An algorithm may also return. Algorithms draw randomness only
from ``rng``, so a run is reproducible from its seed.
"""

from __future__ import annotations

import random
from typing import Callable

from ..movie import Inputs
from .core import Problem, Score, trim
from .edits import random_move, single_edits

Algorithm = Callable[..., None]


def scan(problem: Problem, rng: random.Random) -> None:
    """Try every single edit of the reference once. The baseline other methods must beat."""
    problem.evaluate(single_edits(problem.reference, problem.alphabet))


def hill_climb(problem: Problem, rng: random.Random) -> None:
    """Steepest descent over single edits: adopt the best edit, rescan, stop at a local optimum."""
    current, current_score = problem.reference, problem.reference_score
    while True:
        neighbors = single_edits(current, problem.alphabet)
        scores = problem.evaluate(neighbors)
        score, candidate = min(zip(scores, neighbors), key=lambda pair: (pair[0], len(pair[1])))
        if not score < current_score:
            return
        current, current_score = trim(candidate, score), score


def late_acceptance(problem: Problem, rng: random.Random, memory: int = 50, batch: int = 8) -> None:
    """Late-acceptance hill climbing (Burke and Bykov, 2017), in batches.

    Each round draws ``batch`` random moves from the current candidate and accepts the best
    when it is no worse than the current candidate or than the candidate ``memory`` rounds ago.
    The second clause lets the search pass through slower candidates, which single-edit
    descent cannot do."""
    if memory < 1 or batch < 1:
        raise ValueError("memory and batch must be at least 1")
    current, current_score = problem.reference, problem.reference_score
    past = [current_score] * memory
    round_number = 0
    while True:
        drawn = [c for c in (random_move(rng, current, problem.alphabet) for _ in range(batch)) if c]
        scores = problem.evaluate(drawn)      # also for an empty draw, so the stall guard counts it
        if drawn:
            score, candidate = min(zip(scores, drawn), key=lambda pair: pair[0])
            slot = round_number % memory
            if score <= current_score or score <= past[slot]:
                current, current_score = trim(candidate, score), score
            past[slot] = current_score
        round_number += 1


def diverse_beam(problem: Problem, rng: random.Random, width: int = 24, per_parent: int = 6) -> None:
    """A beam that keeps the best candidate of each kind of state, not only the best candidates.

    A candidate's kind is the tuple of coarse state labels the evaluator recorded at its marks.
    A slower candidate in a state nothing else occupies survives; a plain beam would drop it,
    and with it any improvement that must first get slower."""
    if width < 1 or per_parent < 1:
        raise ValueError("width and per_parent must be at least 1")
    elite: dict[tuple, tuple[Score, Inputs]] = {
        problem.reference_score.kinds: (problem.reference_score, problem.reference)
    }
    while True:
        children = []
        for _, parent in sorted(elite.values()):
            for _ in range(per_parent):
                child = random_move(rng, parent, problem.alphabet)
                if child:
                    children.append(child)
        for score, child in zip(problem.evaluate(children), children):
            held = elite.get(score.kinds)
            if held is None or (score, child) < held:
                elite[score.kinds] = (score, trim(child, score))
        elite = dict(sorted(elite.items(), key=lambda item: (item[1], repr(item[0])))[:width])


ALGORITHMS: dict[str, Algorithm] = {
    "scan": scan,
    "hill_climb": hill_climb,
    "late_acceptance": late_acceptance,
    "diverse_beam": diverse_beam,
}


def register_algorithm(name: str, algorithm: Algorithm) -> None:
    """Make ``algorithm`` available to experiments and the command line under ``name``."""
    if name in ALGORITHMS:
        raise ValueError(f"an algorithm named {name!r} is already registered")
    ALGORITHMS[name] = algorithm
