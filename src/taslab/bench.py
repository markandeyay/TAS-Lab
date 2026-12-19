"""Benchmarks: compare search algorithms under equal budgets and seeds."""

from __future__ import annotations

import random
from statistics import median
from typing import Iterable, Sequence

from .evaluate import ReplayEvaluator
from .games import get_game
from .search import ALGORITHMS, Problem, SearchEnded


def search(game_name: str, algorithm: str, budget: int, seed: int = 0, **options: object) -> Problem:
    """Run one search in memory, without a journal, and return the finished problem."""
    game = get_game(game_name)
    env = game.make()
    reference = game.reference()
    marks = (len(reference) // 3, 2 * len(reference) // 3)
    problem = Problem(ReplayEvaluator(env, marks=marks), reference.inputs, tuple(env.alphabet), budget)
    try:
        ALGORITHMS[algorithm](problem, random.Random(seed), **options)
    except SearchEnded:
        pass
    return problem


def compare(game_name: str, budget: int, seeds: Sequence[int],
            algorithms: Iterable[str] | None = None) -> list[dict]:
    """One row per (algorithm, seed): the best completion time and its improvement history.

    Every run gets the same budget, in cold-replay frames, and starts from the game's
    reference, so rows are directly comparable."""
    rows = []
    for name in algorithms or ALGORITHMS:
        for seed in seeds:
            problem = search(game_name, name, budget, seed)
            rows.append({
                "algorithm": name, "seed": seed, "best": problem.best_score.frames,
                "spent": problem.spent, "evaluations": problem.evaluations,
                "history": [list(point) for point in problem.history],
            })
    return rows


def summarize(rows: list[dict]) -> list[dict]:
    """Per algorithm: best, median and worst completion time over seeds."""
    out = []
    for name in dict.fromkeys(row["algorithm"] for row in rows):
        results = [row["best"] for row in rows if row["algorithm"] == name]
        out.append({"algorithm": name, "runs": len(results), "best": min(results),
                    "median": median(results), "worst": max(results)})
    return out
