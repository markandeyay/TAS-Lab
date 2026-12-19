"""A complete search algorithm in one file: first-improvement hill climbing, restarted from a
perturbed copy of the best movie whenever it reaches a local optimum.

An algorithm receives a Problem and a seeded random generator. It proposes candidates with
problem.evaluate, which returns their scores and raises SearchEnded when the budget is spent
or nothing new is being proposed; the engine catches that, so the algorithm needs no stopping
logic of its own.

    python -m taslab --plugin examples.custom_algorithm run --algorithm restart_descent --out runs/restart
"""

import random

from taslab.search import Problem, register_algorithm
from taslab.search.core import trim
from taslab.search.edits import random_move, single_edits


def restart_descent(problem: Problem, rng: random.Random, kicks: int = 3) -> None:
    current, current_score = problem.reference, problem.reference_score
    while True:
        improved = True
        while improved:
            improved = False
            neighbors = single_edits(current, problem.alphabet)
            rng.shuffle(neighbors)
            for start in range(0, len(neighbors), 32):
                chunk = neighbors[start:start + 32]
                score, candidate = min(zip(problem.evaluate(chunk), chunk))
                if score < current_score:
                    current, current_score, improved = trim(candidate, score), score, True
                    break
        # A local optimum: restart from the best movie so far, perturbed by a few random moves.
        current = problem.best
        for _ in range(kicks):
            current = random_move(rng, current, problem.alphabet) or current
        current_score = problem.evaluate([current])[0]
        current = trim(current, current_score)


register_algorithm("restart_descent", restart_descent)
