import json
import tempfile
import unittest
from pathlib import Path

from taslab.evidence import BEST, JOURNAL, RESULT, STATS
from taslab.experiment import ExperimentMismatch, Spec, run
from taslab.verify import verify

SPEC = Spec("causeway/gates", "late_acceptance", 120_000, seed=2)


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)

    def evidence(self, directory):
        return {name: (directory / name).read_bytes() for name in (RESULT, JOURNAL, BEST)}

    def test_two_runs_of_one_spec_are_byte_identical(self):
        run(SPEC, self.root / "a")
        run(SPEC, self.root / "b")
        self.assertEqual(self.evidence(self.root / "a"), self.evidence(self.root / "b"))

    def scores(self, directory):
        """The journal's score records alone: what the search actually asked for."""
        lines = (directory / JOURNAL).read_bytes().splitlines()
        return [json.loads(line)["body"] for line in lines if b'"kind":"scores"' in line]

    def test_the_seed_and_the_algorithm_reach_the_search(self):
        run(SPEC, self.root / "a")
        run(Spec(SPEC.game, SPEC.algorithm, SPEC.budget, seed=3), self.root / "b")
        run(Spec(SPEC.game, "diverse_beam", SPEC.budget, seed=2), self.root / "c")
        self.assertNotEqual(self.scores(self.root / "a"), self.scores(self.root / "b"))
        self.assertNotEqual(self.scores(self.root / "a"), self.scores(self.root / "c"))

    def test_worker_count_does_not_change_the_evidence(self):
        run(SPEC, self.root / "serial")
        run(SPEC, self.root / "parallel", workers=2)
        self.assertEqual(self.evidence(self.root / "serial"), self.evidence(self.root / "parallel"))

    def test_checkpoint_spacing_does_not_change_the_evidence(self):
        run(SPEC, self.root / "a", checkpoint_every=0)
        run(SPEC, self.root / "b", checkpoint_every=5)
        self.assertEqual(self.evidence(self.root / "a"), self.evidence(self.root / "b"))

    def test_an_interrupted_experiment_resumes_to_the_same_evidence(self):
        whole = self.root / "whole"
        run(SPEC, whole)
        journal = (whole / JOURNAL).read_bytes()
        lines = journal.split(b"\n")[:-1]
        # Crash points: just after the start record, mid-search, mid-write of a record,
        # and after every score but before the finish record.
        cuts = {
            "after start": b"\n".join(lines[:1]) + b"\n",
            "mid search": b"\n".join(lines[:len(lines) // 2]) + b"\n",
            "torn record": b"\n".join(lines[:len(lines) // 3]) + b"\n" + lines[len(lines) // 3][:25],
            "before finish": b"\n".join(lines[:-1]) + b"\n",
        }
        for label, partial in cuts.items():
            with self.subTest(crash=label):
                resumed = self.root / label.replace(" ", "-")
                resumed.mkdir()
                (resumed / JOURNAL).write_bytes(partial)
                run(SPEC, resumed)
                self.assertEqual(self.evidence(resumed), self.evidence(whole))
                stats = json.loads((resumed / STATS).read_bytes())
                if label != "after start":
                    self.assertGreater(stats["scores_read_from_journal"], 0)
                self.assertEqual(verify(resumed).status, "verified")

    def test_rerunning_a_finished_experiment_emulates_nothing(self):
        directory = self.root / "a"
        run(SPEC, directory)
        before = self.evidence(directory)
        run(SPEC, directory)
        self.assertEqual(self.evidence(directory), before)
        self.assertEqual(json.loads((directory / STATS).read_bytes())["frames_emulated"], 0)

    def test_a_directory_belongs_to_one_spec(self):
        run(SPEC, self.root / "a")
        for other in (Spec(SPEC.game, SPEC.algorithm, SPEC.budget, seed=9),
                      Spec(SPEC.game, "hill_climb", SPEC.budget, seed=2),
                      Spec("causeway/sprint", SPEC.algorithm, SPEC.budget, seed=2),
                      Spec(SPEC.game, SPEC.algorithm, SPEC.budget + 1, seed=2)):
            with self.subTest(other=other), self.assertRaises(ExperimentMismatch):
                run(other, self.root / "a")

    def test_a_journal_whose_scores_were_altered_is_caught_at_the_finish(self):
        # Rewrite one journaled score and re-chain the file, as a careful forger would.
        from tests_support import rechain
        directory = self.root / "a"
        run(SPEC, directory)
        lines = (directory / JOURNAL).read_bytes().split(b"\n")[:-1]
        records = [json.loads(line) for line in lines]
        target = next(r for r in records if r["kind"] == "scores" and r["seq"] > 3)
        target["body"]["scores"][0][1] = 1                       # "finishes in one frame"
        (directory / JOURNAL).write_bytes(rechain(records))
        with self.assertRaises(ExperimentMismatch):
            run(SPEC, directory)

    def test_a_journal_whose_recorded_outcome_was_altered_is_caught(self):
        from tests_support import rechain
        directory = self.root / "a"
        run(SPEC, directory)
        lines = (directory / JOURNAL).read_bytes().split(b"\n")[:-1]
        records = [json.loads(line) for line in lines]
        self.assertEqual(records[-1]["kind"], "finish")
        records[-1]["body"]["best_frames"] -= 1
        (directory / JOURNAL).write_bytes(rechain(records))
        with self.assertRaisesRegex(ExperimentMismatch, "recorded outcome"):
            run(SPEC, directory)

    def test_the_reason_a_search_stopped_is_recorded(self):
        from taslab.search import ALGORITHMS, register_algorithm

        def repeat_the_reference(problem, rng):
            while True:
                problem.evaluate([problem.reference])

        register_algorithm("repeat_the_reference", repeat_the_reference)
        try:
            stalled = run(Spec("causeway/sprint", "repeat_the_reference", 10**9), self.root / "a")
        finally:
            del ALGORITHMS["repeat_the_reference"]
        returned = run(Spec("causeway/sprint", "hill_climb", 10**6), self.root / "b")
        spent = run(Spec("causeway/sprint", "late_acceptance", 5_000), self.root / "c")
        self.assertEqual(stalled["stopped"], "no new candidates")
        self.assertEqual(stalled["budget"]["evaluations"], 1)
        self.assertEqual(returned["stopped"], "algorithm returned")
        self.assertEqual(spent["stopped"], "budget spent")

    def test_spec_validation(self):
        for bad in (dict(game="nope", algorithm="scan", budget=10),
                    dict(game="causeway/sprint", algorithm="nope", budget=10),
                    dict(game="causeway/sprint", algorithm="scan", budget=0),
                    dict(game="causeway/sprint", algorithm="scan", budget=10, seed=1.5)):
            with self.subTest(bad=bad), self.assertRaises((KeyError, ValueError)):
                Spec(**bad)
        self.assertNotEqual(SPEC.sha256, Spec(SPEC.game, SPEC.algorithm, SPEC.budget, seed=3).sha256)

    def test_options_reach_the_algorithm_and_enter_the_digest(self):
        a = Spec("causeway/gates", "late_acceptance", 60_000, options={"memory": 5})
        b = Spec("causeway/gates", "late_acceptance", 60_000)
        self.assertNotEqual(a.sha256, b.sha256)
        run(a, self.root / "a")
        run(b, self.root / "b")
        self.assertNotEqual(self.scores(self.root / "a"), self.scores(self.root / "b"))
        for number, options in enumerate(({"memory": 0}, {"batch": 0}, {"memory": -1})):
            with self.subTest(options=options), self.assertRaises(ValueError):
                run(Spec("causeway/gates", "late_acceptance", 60_000, options=options), self.root / f"bad{number}")
        with self.assertRaises(ValueError):
            run(Spec("causeway/gates", "diverse_beam", 60_000, options={"width": 0}), self.root / "bad-beam")

    def test_an_impossible_budget_or_worker_count_creates_nothing(self):
        with self.assertRaises(ValueError):
            run(Spec("causeway/gates", "scan", 3), self.root / "small")
        with self.assertRaises(ValueError):
            run(SPEC, self.root / "small", workers=0)
        self.assertFalse((self.root / "small").exists())

    def test_an_identity_that_is_not_plain_json_is_refused_before_anything_is_written(self):
        from functools import partial
        from taslab.games import GAMES, Game, get_game, register_game
        base = get_game("causeway/sprint")

        class Odd(type(base.make())):
            def identity(self):
                return {"levels": {9: "a", 10: "b"}}

        register_game(Game("odd/identity", "identity with integer keys", partial(Odd, base.make().course),
                           base.reference))
        try:
            with self.assertRaisesRegex(ValueError, "plain JSON"):
                run(Spec("odd/identity", "scan", 50_000), self.root / "odd")
            self.assertFalse((self.root / "odd").exists())
        finally:
            del GAMES["odd/identity"]

    def test_two_runs_cannot_share_a_directory_at_once(self):
        from taslab.journal import Journal, JournalBusy
        directory = self.root / "a"
        directory.mkdir()
        with Journal(directory / JOURNAL):
            with self.assertRaises(JournalBusy):
                run(SPEC, directory)
        run(SPEC, directory)

    def test_damaged_journals_are_reported_as_corrupt(self):
        from taslab.journal import JournalCorrupt
        from tests_support import rechain
        directory = self.root / "a"
        run(SPEC, directory)
        honest = [json.loads(line) for line in (directory / JOURNAL).read_bytes().splitlines()]
        malformed = json.loads(json.dumps(honest))
        malformed[1]["body"]["scores"] = [["x"]]
        for label, data in {"garbage appended": (directory / JOURNAL).read_bytes() + b"garbage\n",
                            "records after finish": rechain(honest + [honest[1]]),
                            "malformed scores": rechain(malformed),
                            "lone newline": b"\n"}.items():
            (directory / JOURNAL).write_bytes(data)
            with self.subTest(damage=label), self.assertRaises(JournalCorrupt):
                run(SPEC, directory)


class GoldenTests(unittest.TestCase):
    """The demonstration's outcome, pinned. A failure here means results stopped being
    reproducible across Python versions or platforms."""

    def test_demo_outcome(self):
        with tempfile.TemporaryDirectory() as directory:
            result = run(Spec("causeway/tour", "late_acceptance", 2_000_000, seed=0), directory)
        self.assertEqual(result["reference"]["frames"], 109)
        self.assertEqual(result["best"]["frames"], 75)
        self.assertEqual(result["stopped"], "budget spent")
        self.assertEqual(result["best"]["sha256"], GOLDEN_BEST)
        self.assertEqual(result["journal_head"], GOLDEN_HEAD)


GOLDEN_BEST = "34337d4441d7015a13dabd00fdd6f33d5b88bbec0aca65c263873125e97b4a29"
GOLDEN_HEAD = "d2817ded1ee4002cef8896933eda970025350405bce43623790ecaeaa1a3aa59"


if __name__ == "__main__":
    unittest.main()
