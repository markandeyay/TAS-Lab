import unittest

from taslab.games import GAMES, get_game
from taslab.games.causeway import (ALPHABET, COURSES, DOWN, JUMP, RIGHT, Causeway, Course, baseline,
                                   optimum)
from taslab.movie import Movie
from taslab.replay import check_determinism, check_snapshots, first_divergence, replay

OPTIMA = {"sprint": 15, "jumps": 25, "gates": 29, "pad": 30, "tour": 75, "summit": 62}


def play(course, inputs):
    state = course.start()
    for buttons in inputs:
        state = course.step(state, buttons)
    return state


class MechanicsTests(unittest.TestCase):
    def test_speed_builds_and_decays_by_one(self):
        course = Course("flat", 100)
        speeds = [play(course, [RIGHT] * n)[1] for n in range(6)]
        self.assertEqual(speeds, [0, 1, 2, 3, 3, 3])
        self.assertEqual(play(course, [RIGHT] * 4 + [0] * 2)[1], 1)

    def test_wall_needs_air(self):
        course = Course("wall", 100, walls=frozenset({4}))
        self.assertEqual(play(course, [RIGHT] * 10)[0], 3)                    # stuck in front of it
        self.assertGreater(play(course, [RIGHT, RIGHT, RIGHT | JUMP, RIGHT, RIGHT])[0], 4)

    def test_ceiling_needs_ground(self):
        course = Course("low", 100, ceilings=((4, 6),))
        on_ground = play(course, [RIGHT] * 4)
        in_air = play(course, [RIGHT, RIGHT | JUMP, RIGHT | JUMP, RIGHT | JUMP])
        self.assertGreaterEqual(on_ground[0], 4)
        self.assertEqual((in_air[0], in_air[1]), (3, 0))                      # stopped at the edge

    def test_held_jump_lasts_longer(self):
        course = Course("flat", 100)
        tap = play(course, [RIGHT, RIGHT | JUMP, RIGHT, RIGHT])
        held = play(course, [RIGHT, RIGHT | JUMP, RIGHT | JUMP, RIGHT | JUMP])
        self.assertEqual(tap[2], 0)
        self.assertGreater(held[2], 0)

    def test_gate_opens_on_a_cycle(self):
        course = Course("gate", 100, gates=((3, 10, 2),))
        self.assertEqual(play(course, [RIGHT] * 8)[0], 2)                     # closed on frames 2..9
        self.assertGreater(play(course, [RIGHT] * 12)[0], 3)                  # open on frames 10 and 11

    def test_pad_needs_a_standstill_and_down(self):
        course = Course("pad", 100, pads=frozenset({1}))
        self.assertFalse(play(course, [RIGHT, DOWN])[4])                      # moving
        self.assertFalse(play(course, [RIGHT, 0, 0])[4])                      # no button
        boosted = play(course, [RIGHT, 0, DOWN] + [RIGHT] * 6)
        self.assertTrue(boosted[4])
        self.assertEqual(boosted[1], course.boosted_speed)

    def test_wall_under_ceiling_is_rejected(self):
        with self.assertRaises(ValueError):
            Course("bad", 10, walls=frozenset({3}), ceilings=((2, 4),))


class CourseTests(unittest.TestCase):
    def test_every_course_is_registered(self):
        self.assertEqual({f"causeway/{name}" for name in COURSES}, set(GAMES))

    def test_baseline_finishes_exactly_at_its_last_input(self):
        for name, course in COURSES.items():
            with self.subTest(course=name):
                movie = baseline(course)
                self.assertEqual(replay(Causeway(course), movie).finished_at, len(movie))

    def test_optimum_is_the_pinned_value_and_is_achieved(self):
        for name, course in COURSES.items():
            with self.subTest(course=name):
                frames, inputs = optimum(course)
                self.assertEqual(frames, OPTIMA[name])
                self.assertEqual(replay(Causeway(course), Movie(inputs)).finished_at, frames)
                self.assertLessEqual(frames, len(baseline(course)))

    def test_no_movie_one_frame_shorter_than_a_small_optimum_finishes(self):
        # Exhaustive over the whole input space: the solver's claim, checked by brute force.
        course = Course("tiny", 9, walls=frozenset({4}))
        frames, _ = optimum(course)
        stack = [(course.start(), 0)]
        while stack:
            state, depth = stack.pop()
            self.assertLess(state[0], course.length)
            if depth < frames - 1:
                stack.extend((course.step(state, buttons), depth + 1) for buttons in ALPHABET)

    def test_the_solver_agrees_with_a_search_that_merges_no_states(self):
        # The solver treats states with equal gate phase as one. This search does not, on
        # courses with gates of different periods, a pad and a ceiling.
        for course in (
            Course("a", 14, walls=frozenset({4}), gates=((8, 5, 2),)),
            Course("b", 16, gates=((5, 4, 1), (11, 6, 2)), pads=frozenset({4})),
            Course("c", 15, walls=frozenset({3}), ceilings=((6, 7),), gates=((10, 7, 3),), pads=frozenset({9})),
        ):
            frames, _ = optimum(course)
            frontier = {course.start()}
            for depth in range(1, frames + 1):
                frontier = {course.step(state, buttons) for state in frontier for buttons in ALPHABET}
                reached = any(state[0] >= course.length for state in frontier)
                with self.subTest(course=course.name, depth=depth):
                    self.assertEqual(reached, depth == frames)

    def test_identity_separates_courses(self):
        identities = {str(sorted(get_game(name).make().identity().items())) for name in GAMES}
        self.assertEqual(len(identities), len(GAMES))


class ReplayTests(unittest.TestCase):
    def test_replays_agree_and_snapshots_continue_exactly(self):
        for name in GAMES:
            with self.subTest(game=name):
                game = get_game(name)
                check_determinism(game.make, game.reference(), repeats=3)
                for every in (1, 5, 16):
                    check_snapshots(game.make, game.reference(), every=every)

    def test_an_altered_input_is_detected_at_its_first_effect(self):
        game = get_game("causeway/tour")
        movie = game.reference()
        original = replay(game.make(), movie)
        for at in (0, 17, 60):
            changed = list(movie.inputs)
            changed[at] = 0 if changed[at] else RIGHT
            self.assertEqual(first_divergence(original, replay(game.make(), Movie(tuple(changed)))), at + 1)
        self.assertIsNone(first_divergence(original, replay(game.make(), movie)))

    def test_a_shorter_run_diverges_where_it_stops(self):
        game = get_game("causeway/sprint")
        movie = game.reference()
        whole = replay(game.make(), movie)
        part = replay(game.make(), Movie(movie.inputs[:5]))
        self.assertEqual(first_divergence(whole, part), 6)
        self.assertIsNone(part.finished_at)

    def test_illegal_input_is_refused(self):
        from taslab.replay import IllegalInput
        game = get_game("causeway/sprint")
        with self.assertRaises(IllegalInput):
            replay(game.make(), Movie((RIGHT, 8)))

    def test_input_after_the_goal_is_not_played(self):
        game = get_game("causeway/sprint")
        movie = game.reference()
        padded = Movie(movie.inputs + (RIGHT,) * 5)
        self.assertEqual(replay(game.make(), padded).frames_played, len(movie))


if __name__ == "__main__":
    unittest.main()
