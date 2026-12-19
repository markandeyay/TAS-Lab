import json
import shutil
import tempfile
import unittest
from pathlib import Path

from taslab.evidence import BEST, JOURNAL, REFERENCE, RESULT
from taslab.experiment import Spec, run
from taslab.games import get_game
from taslab.movie import Movie
from taslab.verify import verify


JOURNAL_CHECK = "journal is intact, belongs to this claim and agrees with the replays"


def rechain(records):
    """Journal bytes for ``records`` with a valid hash chain, as a careful forger would write them."""
    import hashlib
    from taslab.environment import canonical
    head, lines = "0" * 64, []
    for number, record in enumerate(records):
        record = dict(record, seq=number, prev=head)
        lines.append(canonical(record))
        head = hashlib.sha256(lines[-1]).hexdigest()
    return b"\n".join(lines) + b"\n", head


class VerifyTests(unittest.TestCase):
    """One honest claim, then one tampering per test. Every tampering must be refuted."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.honest = Path(cls.dir.name) / "honest"
        run(Spec("causeway/gates", "hill_climb", 200_000), cls.honest)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def copy(self):
        target = Path(tempfile.mkdtemp(dir=self.dir.name)) / "claim"
        shutil.copytree(self.honest, target)
        return target

    def claim(self, directory):
        return json.loads((directory / RESULT).read_bytes())

    def write_claim(self, directory, claim):
        (directory / RESULT).write_text(json.dumps(claim), encoding="utf-8")

    def failed(self, directory):
        verdict = verify(directory)
        self.assertEqual(verdict.status, "refuted")
        return [check.name for check in verdict.checks if not check.passed]

    def test_the_honest_claim_is_verified(self):
        verdict = verify(self.honest)
        self.assertEqual(verdict.status, "verified")
        self.assertEqual(verdict.improvement, self.claim(self.honest)["improvement"])
        self.assertGreater(verdict.improvement, 0)

    def test_verification_does_not_modify_the_evidence(self):
        before = {p.name: p.read_bytes() for p in self.honest.iterdir()}
        verify(self.honest)
        self.assertEqual({p.name: p.read_bytes() for p in self.honest.iterdir()}, before)

    def test_an_edited_movie_no_longer_matches_its_hash(self):
        directory = self.copy()
        movie = Movie.decode((directory / BEST).read_bytes())
        (directory / BEST).write_bytes(Movie(movie.inputs[1:]).encode())
        self.assertIn("best movie is canonical and matches its recorded hash", self.failed(directory))

    def test_a_faster_time_than_the_movie_achieves_is_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        claim["best"]["frames"] -= 3
        claim["improvement"] += 3
        self.write_claim(directory, claim)
        failed = self.failed(directory)
        self.assertIn("best movie reaches the goal at the recorded frame", failed)
        self.assertIn("improvement equals the difference of the replayed times", failed)

    def test_a_movie_that_does_not_finish_is_refuted_even_with_a_matching_hash(self):
        directory = self.copy()
        claim = self.claim(directory)
        short = Movie(Movie.decode((directory / BEST).read_bytes()).inputs[:-1])
        (directory / BEST).write_bytes(short.encode())
        claim["best"] = {"sha256": short.sha256, "frames": len(short)}
        claim["improvement"] += 1
        self.write_claim(directory, claim)
        self.assertIn("best movie reaches the goal at the recorded frame", self.failed(directory))

    def test_an_inflated_improvement_is_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        claim["improvement"] += 1
        self.write_claim(directory, claim)
        self.assertEqual(self.failed(directory), ["improvement equals the difference of the replayed times"])

    def test_a_slower_reference_cannot_be_substituted(self):
        directory = self.copy()
        claim = self.claim(directory)
        slow = Movie((0,) * 4 + Movie.decode((directory / REFERENCE).read_bytes()).inputs)
        (directory / REFERENCE).write_bytes(slow.encode())
        claim["reference"] = {"sha256": slow.sha256, "frames": claim["reference"]["frames"] + 4}
        claim["improvement"] += 4
        self.write_claim(directory, claim)
        self.assertIn("reference is the game's own reference movie", self.failed(directory))

    def test_a_claim_made_under_another_environment_is_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        claim["spec"]["game"] = "causeway/sprint"
        self.write_claim(directory, claim)
        self.assertIn("environment identity matches the claim", self.failed(directory))

    def test_illegal_inputs_are_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        movie = Movie((64,) + Movie.decode((directory / BEST).read_bytes()).inputs)
        (directory / BEST).write_bytes(movie.encode())
        claim["best"]["sha256"] = movie.sha256
        self.write_claim(directory, claim)
        self.assertIn("best movie uses only legal inputs", self.failed(directory))

    def test_input_after_the_goal_is_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        movie = Movie(Movie.decode((directory / BEST).read_bytes()).inputs + (1,))
        (directory / BEST).write_bytes(movie.encode())
        claim["best"]["sha256"] = movie.sha256
        self.write_claim(directory, claim)
        self.assertEqual(self.failed(directory), ["best movie has no input after the goal", JOURNAL_CHECK])

    def test_a_tampered_or_truncated_journal_is_refuted(self):
        name = JOURNAL_CHECK
        directory = self.copy()
        data = (directory / JOURNAL).read_bytes()
        edited = data.replace(b'"seq":2}', b'"seq":3}', 1)
        self.assertNotEqual(edited, data)
        (directory / JOURNAL).write_bytes(edited)
        self.assertEqual(self.failed(directory), [name])
        (directory / JOURNAL).write_bytes(data[:-40])
        self.assertEqual(self.failed(directory), [name])
        (directory / JOURNAL).write_bytes(data.rsplit(b"\n", 2)[0] + b"\n")      # finish record removed
        self.assertEqual(self.failed(directory), [name])
        (directory / JOURNAL).write_bytes(data + b'{"seq":')                    # bytes after the last record
        self.assertEqual(self.failed(directory), [name])

    def test_unreadable_claims_are_refuted_not_crashed_on(self):
        for damage in ("missing", "garbage", "no spec", "unknown game", "text frames", "no movie"):
            directory = self.copy()
            claim = self.claim(directory)
            if damage == "missing":
                (directory / RESULT).unlink()
            elif damage == "garbage":
                (directory / RESULT).write_bytes(b"\x00\xff{")
            elif damage == "no spec":
                del claim["spec"]
                self.write_claim(directory, claim)
            elif damage == "unknown game":
                claim["spec"]["game"] = "nope"
                self.write_claim(directory, claim)
            elif damage == "text frames":
                claim["best"]["frames"] = "29"
                self.write_claim(directory, claim)
            else:
                (directory / BEST).unlink()
            with self.subTest(damage=damage):
                self.assertEqual(verify(directory).status, "refuted")

    def records(self, directory):
        return [json.loads(line) for line in (directory / JOURNAL).read_bytes().splitlines()]

    def forge(self, directory, records):
        """Write a re-chained journal and point the claim at its new head."""
        data, head = rechain(records)
        (directory / JOURNAL).write_bytes(data)
        claim = self.claim(directory)
        claim["journal_head"] = head
        self.write_claim(directory, claim)

    def test_a_claim_that_contradicts_its_journal_is_refuted(self):
        changes = {
            "algorithm": lambda c: c["spec"].update(algorithm="scan"),
            "seed": lambda c: c["spec"].update(seed=12345),
            "budget": lambda c: c["spec"].update(budget=1),
            "spec digest": lambda c: c.update(spec_sha256="f" * 64),
            "environment": lambda c: c.update(environment={"game": "something else"}),
            "reference digest": lambda c: c.update(reference_sha256="0" * 64),
            "frames allowed": lambda c: c["budget"].update(frames=1),
            "frames spent": lambda c: c["budget"].update(spent=1),
            "evaluations": lambda c: c["budget"].update(evaluations=1),
            "stopped": lambda c: c.update(stopped="proved optimal"),
            "head": lambda c: c.update(journal_head="0" * 64),
        }
        for label, change in changes.items():
            directory = self.copy()
            claim = self.claim(directory)
            change(claim)
            self.write_claim(directory, claim)
            with self.subTest(change=label):
                self.assertIn(JOURNAL_CHECK, self.failed(directory))

    def test_a_forged_but_consistent_journal_must_still_agree_with_the_replays(self):
        honest = self.records(self.honest)
        best = self.claim(self.honest)["best"]["frames"]

        every_score_one = json.loads(json.dumps(honest))
        for record in every_score_one[1:-1]:
            for score in record["body"]["scores"]:
                score[1] = 1
        faster_candidate = json.loads(json.dumps(honest))
        faster_candidate[2]["body"]["scores"][0][1] = best - 1
        wrong_reference = json.loads(json.dumps(honest))
        wrong_reference[1]["body"]["scores"][0][1] += 1
        never_finishes = json.loads(json.dumps(honest))
        never_finishes[1]["body"]["scores"].append([self.claim(self.honest)["best"]["sha256"], 10**9, 0, []])
        duplicate_row = json.loads(json.dumps(honest))
        duplicate_row[1]["body"]["scores"].append(list(duplicate_row[1]["body"]["scores"][0]))
        short_row = json.loads(json.dumps(honest))
        short_row[2]["body"]["scores"][0] = short_row[2]["body"]["scores"][0][:2]
        dropped_rows = json.loads(json.dumps(honest))
        del dropped_rows[2]["body"]["scores"][-1]
        no_scores = [honest[0], honest[-1]]
        after_finish = honest + [honest[1]]
        finish_only = [honest[-1]]
        two_starts = [honest[0]] + honest
        for label, records in {"best movie recorded as unfinished": never_finishes, "duplicate row": duplicate_row,
                               "short row": short_row, "fewer rows than evaluations": dropped_rows,
                               "every score rewritten": every_score_one, "a faster candidate": faster_candidate,
                               "reference at another time": wrong_reference, "no scores": no_scores,
                               "records after finish": after_finish, "finish only": finish_only,
                               "two starts": two_starts}.items():
            directory = self.copy()
            self.forge(directory, records)
            with self.subTest(forgery=label):
                self.assertEqual(self.failed(directory), [JOURNAL_CHECK])

    def test_a_journal_from_another_experiment_is_refuted(self):
        other = Path(tempfile.mkdtemp(dir=self.dir.name)) / "other"
        run(Spec("causeway/sprint", "scan", 50_000), other)
        directory = self.copy()
        records = self.records(other)
        records[-1]["body"]["best_sha256"] = self.claim(directory)["best"]["sha256"]
        self.forge(directory, records)
        self.assertEqual(self.failed(directory), [JOURNAL_CHECK])

    def test_a_missing_journal_is_refuted_unless_only_the_movies_are_checked(self):
        directory = self.copy()
        (directory / JOURNAL).unlink()
        self.assertEqual(self.failed(directory), [JOURNAL_CHECK])
        verdict = verify(directory, movies_only=True)
        self.assertEqual((verdict.status, verdict.journal_checked), ("verified", False))
        self.assertTrue(verify(self.honest).journal_checked)

    def test_a_reference_digest_changed_consistently_in_claim_and_journal_is_refuted(self):
        directory = self.copy()
        claim = self.claim(directory)
        claim["reference_sha256"] = "0" * 64
        self.write_claim(directory, claim)
        records = self.records(directory)
        records[0]["body"]["reference_sha256"] = "0" * 64
        self.forge(directory, records)
        self.assertEqual(self.failed(directory), [JOURNAL_CHECK])

    def test_oversized_files_are_refused_before_they_are_read(self):
        from unittest import mock
        from taslab import verify as module
        directory = self.copy()
        with mock.patch.object(module, "_MAX_CLAIM_BYTES", 10):
            self.assertEqual(verify(directory).status, "refuted")
        with mock.patch.object(module, "_MAX_JOURNAL_BYTES", 10):
            self.assertEqual(self.failed(directory), [JOURNAL_CHECK])
        with mock.patch.object(module, "MAX_BYTES", 10):
            self.assertEqual(verify(directory).status, "refuted")

    def test_hostile_evidence_is_refuted_without_an_exception(self):
        zeros = "0" * 64
        hostile_journals = {
            "deep nesting": b"[" * 200000 + b"\n",
            "no kind or body": ('{"prev":"%s","seq":0}\n' % zeros).encode(),
            "nan body": ('{"body":NaN,"kind":"x","prev":"%s","seq":0}\n' % zeros).encode(),
            "not utf-8": b"\xff\xfe\n",
            "empty": b"",
            "lone newline": b"\n",
        }
        for label, data in hostile_journals.items():
            directory = self.copy()
            (directory / JOURNAL).write_bytes(data)
            with self.subTest(journal=label):
                self.assertEqual(self.failed(directory), [JOURNAL_CHECK])
        for body in ([], None, "x", 3):
            directory = self.copy()
            records = self.records(directory)
            records[-1]["body"] = body
            self.forge(directory, records)
            with self.subTest(finish_body=body):
                self.assertEqual(verify(directory).status, "refuted")
        directory = self.copy()
        records = self.records(directory)
        records[1]["body"]["scores"] = [["x"]]
        self.forge(directory, records)
        self.assertEqual(verify(directory).status, "refuted")
        directory = self.copy()
        (directory / JOURNAL).unlink()
        (directory / JOURNAL).mkdir()
        self.assertEqual(self.failed(directory), [JOURNAL_CHECK])
        for name in (RESULT, BEST, REFERENCE):
            for data in (b"[" * 200000, b'{"a":' * 200000, b"\xff\xfe", b""):
                directory = self.copy()
                (directory / name).write_bytes(data)
                with self.subTest(file=name, data=data[:8]):
                    self.assertEqual(verify(directory).status, "refuted")
            directory = self.copy()
            (directory / name).unlink()
            (directory / name).mkdir()
            with self.subTest(file=name, data="a directory"):
                self.assertEqual(verify(directory).status, "refuted")

    def test_a_truthful_claim_of_a_slower_movie_is_verified_with_a_negative_improvement(self):
        directory = self.copy()
        claim = self.claim(directory)
        from taslab.replay import replay
        game = get_game("causeway/gates")
        padded = Movie((0,) * 3 + Movie.decode((directory / REFERENCE).read_bytes()).inputs + (1,) * 40)
        frames = replay(game.make(), padded).finished_at
        slow = Movie(padded.inputs[:frames])
        loss = frames - claim["reference"]["frames"]
        self.assertGreater(loss, 0)
        (directory / BEST).write_bytes(slow.encode())
        claim["best"] = {"sha256": slow.sha256, "frames": frames}
        claim["improvement"] = -loss
        self.write_claim(directory, claim)
        verdict = verify(directory, movies_only=True)
        self.assertEqual((verdict.status, verdict.improvement), ("verified", -loss))

    def test_the_verifier_does_not_load_the_search_or_the_evaluator(self):
        import subprocess
        import sys
        code = ("import sys, taslab.verify; "
                "print([m for m in ('taslab.search', 'taslab.evaluate', 'taslab.experiment') if m in sys.modules])")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=_env())
        self.assertEqual(done.stdout.strip(), "[]", done.stderr)

    def test_a_verdict_with_no_checks_is_not_verified(self):
        from taslab.verify import Verdict
        self.assertEqual(Verdict((), None).status, "refuted")

    def test_the_optimal_movie_verifies_against_the_reference(self):
        # A claim assembled by hand, not by the search, is judged by the same checks.
        directory = self.copy()
        claim = self.claim(directory)
        game = get_game("causeway/gates")
        from taslab.games.causeway import COURSES, optimum
        frames, inputs = optimum(COURSES["gates"])
        (directory / BEST).write_bytes(Movie(inputs).encode())
        (directory / JOURNAL).unlink()
        claim["best"] = {"sha256": Movie(inputs).sha256, "frames": frames}
        claim["improvement"] = claim["reference"]["frames"] - frames
        self.write_claim(directory, claim)
        self.assertEqual(verify(directory, movies_only=True).status, "verified")
        # Without the option a journal is required, and this claim has none.
        self.assertEqual(self.failed(directory), [JOURNAL_CHECK])


def _env():
    import os
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(root / "src")] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


if __name__ == "__main__":
    unittest.main()
