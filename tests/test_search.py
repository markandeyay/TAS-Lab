import random
import unittest

from taslab.bench import search
from taslab.evaluate import ParallelEvaluator, ReplayEvaluator
from taslab.games import get_game
from taslab.movie import Movie, runs
from taslab.replay import replay
from taslab.search import ALGORITHMS, NEVER, BudgetExhausted, Problem, Score, Stalled, register_algorithm
from taslab.search.edits import MOVES, boundary_shifts, random_move, removals, single_edits, substitutions


def candidates(game_name, count, seed=0):
    """Random walks away from the reference: realistic inputs for an evaluator."""
    game = get_game(game_name)
    rng, alphabet = random.Random(seed), tuple(game.make().alphabet)
    out, current = [], game.reference().inputs
    while len(out) < count:
        moved = random_move(rng, current, alphabet)
        if moved:
            out.append(moved)
            current = moved if rng.random() < 0.5 else current
    return out


class EditTests(unittest.TestCase):
    inputs = (1, 1, 1, 3, 3, 0, 1)
    alphabet = (0, 1, 2, 3, 4)

    def test_one_removal_per_run(self):
        out = list(removals(self.inputs))
        self.assertEqual(len(out), len(runs(self.inputs)))
        self.assertTrue(all(len(c) == len(self.inputs) - 1 for c in out))

    def test_shifts_and_substitutions_keep_the_length(self):
        for c in list(boundary_shifts(self.inputs)) + list(substitutions(self.inputs, self.alphabet)):
            self.assertEqual(len(c), len(self.inputs))
            self.assertNotEqual(c, self.inputs)
        self.assertEqual(len(list(substitutions(self.inputs, self.alphabet))), len(self.inputs) * 4)

    def test_single_edits_are_distinct_and_exclude_the_original(self):
        out = single_edits(self.inputs, self.alphabet)
        self.assertEqual(len(out), len(set(out)))
        self.assertNotIn(self.inputs, out)

    def test_random_moves_are_legal_and_reproducible(self):
        def draw(seed):
            rng = random.Random(seed)
            return [random_move(rng, self.inputs, self.alphabet) for _ in range(300)]
        self.assertEqual(draw(7), draw(7))
        for c in draw(7):
            if c is not None:
                self.assertNotEqual(c, self.inputs)
                self.assertTrue(set(c) <= set(self.alphabet))

    def test_every_move_handles_short_inputs(self):
        rng = random.Random(0)
        for name, move in MOVES.items():
            for inputs in ((1,), (1, 1), (1, 3)):
                for _ in range(50):
                    out = move(rng, inputs, self.alphabet)
                    self.assertTrue(out is None or isinstance(out, tuple), name)


class EvaluatorTests(unittest.TestCase):
    def test_checkpoints_never_change_a_score(self):
        game = get_game("causeway/tour")
        batch = candidates("causeway/tour", 400)
        marks = (30, 60)
        cold = ReplayEvaluator(game.make(), marks=marks, checkpoint_every=0).evaluate(batch)
        for every, capacity in ((1, 4096), (5, 4096), (16, 4096), (16, 3)):
            warm = ReplayEvaluator(game.make(), marks=marks, checkpoint_every=every, max_checkpoints=capacity)
            scores = warm.evaluate(batch)
            self.assertEqual(scores, cold)
            self.assertEqual([s.kinds for s in scores], [s.kinds for s in cold])

    def test_checkpoints_never_change_a_score_for_odd_candidates(self):
        game = get_game("causeway/gates")
        horizon = game.make().horizon
        reference = game.reference().inputs
        odd = [(), (1,), reference + (1,) * 40, (1,) * (horizon + 50), (0,) * (horizon + 50),
               reference[:20] + (99,) + reference[20:], (99,), reference[:33] + (7,) * 3]
        odd += [c[:k] for c in candidates("causeway/gates", 40, seed=9) for k in (17, 31)]
        cold = ReplayEvaluator(game.make(), marks=(5, 16, 17), checkpoint_every=0).evaluate(odd + odd)
        for every, capacity in ((1, 1), (4, 2), (16, 4096)):
            warm = ReplayEvaluator(game.make(), marks=(5, 16, 17), checkpoint_every=every, max_checkpoints=capacity)
            scores = warm.evaluate(odd + odd)
            self.assertEqual(scores, cold)
            self.assertEqual([s.kinds for s in scores], [s.kinds for s in cold])

    def test_checkpoints_save_emulation(self):
        game = get_game("causeway/tour")
        batch = candidates("causeway/tour", 400)
        cold = ReplayEvaluator(game.make(), checkpoint_every=0)
        warm = ReplayEvaluator(game.make(), checkpoint_every=8)
        cold.evaluate(batch), warm.evaluate(batch)
        self.assertLess(warm.emulated, cold.emulated)

    def test_score_agrees_with_plain_replay(self):
        game = get_game("causeway/tour")
        evaluator = ReplayEvaluator(game.make())
        for inputs, score in zip(batch := candidates("causeway/tour", 100, seed=3), evaluator.evaluate(batch)):
            run = replay(game.make(), Movie(inputs))
            self.assertEqual(score.frames, run.finished_at or NEVER)

    def test_illegal_input_never_finishes(self):
        game = get_game("causeway/sprint")
        bad = (99,) + game.reference().inputs
        self.assertFalse(ReplayEvaluator(game.make()).evaluate([bad])[0].finished)

    def test_parallel_scores_equal_serial_scores(self):
        game = get_game("causeway/tour")
        batch = candidates("causeway/tour", 120, seed=5)
        serial = ReplayEvaluator(game.make(), marks=(30, 60)).evaluate(batch)
        with ParallelEvaluator(game.make, 2, marks=(30, 60)) as parallel:
            self.assertEqual(parallel.evaluate(batch), serial)
            self.assertEqual(parallel.evaluate(batch[:1]), serial[:1])
            self.assertEqual(parallel.evaluate([]), [])


class ProblemTests(unittest.TestCase):
    def problem(self, budget):
        game = get_game("causeway/sprint")
        env = game.make()
        return Problem(ReplayEvaluator(env), game.reference().inputs, tuple(env.alphabet), budget)

    def test_budget_is_never_exceeded_and_duplicates_are_free(self):
        problem = self.problem(200)
        reference = problem.reference
        self.assertEqual(problem.spent, len(reference))
        problem.evaluate([reference, reference])
        self.assertEqual((problem.spent, problem.evaluations), (len(reference), 1))
        with self.assertRaises(BudgetExhausted):
            problem.evaluate(single_edits(reference, problem.alphabet))
        self.assertLessEqual(problem.spent, 200)

    def test_candidates_before_the_limit_still_count(self):
        problem = self.problem(10**6)
        tight = self.problem(len(problem.reference) * 3)
        faster = problem.reference[:3] + problem.reference[4:]
        with self.assertRaises(BudgetExhausted):
            tight.evaluate([faster] + single_edits(tight.reference, tight.alphabet))
        self.assertEqual(tight.best_score, problem.evaluate([faster])[0])

    def test_a_search_that_proposes_nothing_new_is_stopped(self):
        problem = self.problem(10**6)
        problem.patience = 3
        problem.evaluate([problem.reference])
        problem.evaluate([problem.reference])
        problem.evaluate([problem.reference[1:]])            # something new resets the count
        problem.evaluate([problem.reference])
        problem.evaluate([problem.reference])
        with self.assertRaises(Stalled):
            problem.evaluate([problem.reference])

    def test_an_evaluator_that_fails_leaves_the_charge_unchanged(self):
        problem = self.problem(10**6)
        real = problem.evaluator.evaluate
        batch = single_edits(problem.reference, problem.alphabet)[:10]
        before = (problem.spent, problem.evaluations)

        def broken(candidates):
            raise RuntimeError("emulator crashed")

        problem.evaluator.evaluate = broken
        with self.assertRaises(RuntimeError):
            problem.evaluate(batch)
        self.assertEqual((problem.spent, problem.evaluations), before)
        problem.evaluator.evaluate = lambda candidates: real(candidates)[:-1]
        with self.assertRaises(ValueError):
            problem.evaluate(batch)
        self.assertEqual((problem.spent, problem.evaluations), before)
        problem.evaluator.evaluate = real
        problem.evaluate(batch)
        self.assertEqual(problem.evaluations, before[1] + 10)
        self.assertEqual(problem.spent, before[0] + sum(len(c) for c in batch))

    def test_budget_must_cover_the_reference(self):
        with self.assertRaises(ValueError):
            self.problem(5)

    def test_reference_must_finish(self):
        game = get_game("causeway/sprint")
        env = game.make()
        with self.assertRaises(ValueError):
            Problem(ReplayEvaluator(env), (0,) * 10, tuple(env.alphabet), 1000)

    def test_best_is_trimmed_at_the_goal(self):
        problem = self.problem(10**6)
        padded = problem.reference + (1,) * 7
        problem.evaluate([padded])
        self.assertEqual(len(problem.best), problem.best_score.frames)

    def test_score_order(self):
        self.assertLess(Score(10, 5), Score(11, 0))
        self.assertLess(Score(10, -3), Score(10, 0))
        self.assertLess(Score(500, 0), Score(NEVER, -999))
        self.assertEqual(Score(10, 1, ("a",)), Score(10, 1, ("b",)))


class AlgorithmTests(unittest.TestCase):
    def test_no_algorithm_returns_worse_than_the_reference_or_overspends(self):
        for name in ALGORITHMS:
            with self.subTest(algorithm=name):
                problem = search("causeway/gates", name, 60_000, seed=1)
                self.assertLessEqual(problem.best_score, problem.reference_score)
                self.assertLessEqual(problem.spent, 60_000)
                run = replay(get_game("causeway/gates").make(), Movie(problem.best))
                self.assertEqual(run.finished_at, problem.best_score.frames)

    def test_same_seed_same_search(self):
        for name in ("late_acceptance", "diverse_beam"):
            a, b = (search("causeway/gates", name, 80_000, seed=4) for _ in range(2))
            self.assertEqual((a.best, a.history, a.spent), (b.best, b.history, b.spent))
            c = search("causeway/gates", name, 80_000, seed=5)
            self.assertNotEqual(a.history, c.history)

    def test_history_is_monotone(self):
        problem = search("causeway/tour", "late_acceptance", 300_000, seed=0)
        spent = [point[0] for point in problem.history]
        best = [point[1] for point in problem.history]
        self.assertEqual(spent, sorted(spent))
        self.assertEqual(best, sorted(best, reverse=True))
        self.assertEqual(best[-1], problem.best_score.frames)

    def test_hill_climb_solves_the_gates_course(self):
        problem = search("causeway/gates", "hill_climb", 10**6)
        self.assertEqual(problem.best_score.frames, get_game("causeway/gates").optimum())

    def test_hill_climb_stops_at_a_local_optimum_within_budget(self):
        problem = search("causeway/tour", "hill_climb", 10**7)
        self.assertLess(problem.spent, 10**7)
        scores = problem.evaluate(single_edits(problem.best, problem.alphabet))
        self.assertGreaterEqual(min(scores), problem.best_score)

    def test_registering_an_algorithm(self):
        def first_removal(problem, rng):
            problem.evaluate([problem.reference[1:]])
        register_algorithm("first_removal", first_removal)
        try:
            self.assertEqual(search("causeway/sprint", "first_removal", 1000).evaluations, 2)
            with self.assertRaises(ValueError):
                register_algorithm("first_removal", first_removal)
        finally:
            del ALGORITHMS["first_removal"]


if __name__ == "__main__":
    unittest.main()
