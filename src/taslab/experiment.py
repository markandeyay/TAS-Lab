"""Experiments: a specification in, a journal and an evidence record out.

An experiment's outcome is a pure function of its specification. Search algorithms draw
randomness only from the seed and see only scores, scores are a pure function of the
candidate, and the budget is charged in units that do not depend on caching. Three
consequences follow, and each is tested:

* rerunning a specification reproduces ``result.json`` byte for byte;
* the number of worker processes does not change the result;
* an interrupted experiment resumes from its journal: the search retraces its steps, reading
  journaled scores instead of replaying, and continues where the journal ends.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Hashable, Sequence

from . import __version__
from .environment import canonical, digest
from .evaluate import ParallelEvaluator, ReplayEvaluator
from .evidence import BEST, JOURNAL, REFERENCE, RESULT, STATS
from .games import get_game
from .journal import Journal, JournalCorrupt
from .movie import Inputs, Movie, inputs_sha256
from .search import ALGORITHMS, BudgetExhausted, Problem, Score, Stalled
from .search.core import Evaluator



class ExperimentMismatch(Exception):
    """The directory holds a journal for a different experiment, or a rerun disagreed with it."""


@dataclass(frozen=True)
class Spec:
    """Everything that determines an experiment's outcome."""

    game: str
    algorithm: str
    budget: int
    seed: int = 0
    options: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.algorithm not in ALGORITHMS:
            raise KeyError(f"unknown algorithm {self.algorithm!r}; known: {', '.join(sorted(ALGORITHMS))}")
        if type(self.budget) is not int or self.budget < 1 or type(self.seed) is not int:
            raise ValueError("budget must be a positive integer and seed an integer")
        get_game(self.game)
        canonical(self.options)     # options must be plain JSON so the spec has a stable digest

    @property
    def sha256(self) -> str:
        return digest(asdict(self))


def _tuples(value: object) -> Hashable:
    """JSON turns tuples into lists; state labels must come back hashable."""
    return tuple(_tuples(item) for item in value) if isinstance(value, list) else value  # type: ignore[return-value]


class JournaledEvaluator:
    """Answers from the journal when it can, and journals every new batch of scores."""

    def __init__(self, inner: Evaluator, journal: Journal) -> None:
        self.inner = inner
        self.journal = journal
        self.replayed = 0
        try:
            self._known: dict[str, Score] = {
                name: Score(frames, tiebreak, _tuples(kinds))  # type: ignore[arg-type]
                for batch in journal.of_kind("scores")
                for name, frames, tiebreak, kinds in batch["scores"]
            }
        except (KeyError, TypeError, ValueError):
            raise JournalCorrupt(f"{journal.path}: a scores record is malformed") from None

    def cost(self, inputs: Inputs) -> int:
        return self.inner.cost(inputs)

    def evaluate(self, batch: Sequence[Inputs]) -> list[Score]:
        names = [inputs_sha256(inputs) for inputs in batch]
        missing = [(name, inputs) for name, inputs in zip(names, batch) if name not in self._known]
        self.replayed += len(batch) - len(missing)
        if missing:
            if any(self.journal.of_kind("finish")):
                # A finished journal already holds every score its search asked for.
                raise ExperimentMismatch("a rerun asked for a candidate the finished journal never scored")
            scores = self.inner.evaluate([inputs for _, inputs in missing])
            self.journal.append("scores", {"scores": [
                [name, score.frames, score.tiebreak, score.kinds] for (name, _), score in zip(missing, scores)
            ]})
            self._known.update((name, score) for (name, _), score in zip(missing, scores))
        return [self._known[name] for name in names]


def run(spec: Spec, directory: Path | str, *, workers: int = 1, checkpoint_every: int = 16) -> dict:
    """Run or resume ``spec`` in ``directory`` and return the evidence record.

    The directory receives the journal, the reference and best movies, ``result.json`` (the
    evidence record, identical for every run of the same specification) and ``stats.json``
    (wall time and emulation counts, which vary between runs)."""
    directory = Path(directory)
    game = get_game(spec.game)
    env = game.make()
    reference = game.reference()
    if spec.budget < min(len(reference), env.horizon):
        raise ValueError("the budget does not cover one replay of the reference")
    for label, value in (("identity()", env.identity()), ("options", spec.options)):
        # Tuples, non-string keys and the like change under a JSON round trip, and a journal
        # written from them would not match what is read back.
        if json.loads(canonical(value)) != value:
            raise ValueError(f"{label} must be plain JSON: string keys, lists, numbers, strings, booleans, null")
    if workers < 1:
        raise ValueError("at least one worker is required")
    directory.mkdir(parents=True, exist_ok=True)
    marks = (len(reference) // 3, 2 * len(reference) // 3)
    opening = {
        "taslab": __version__, "spec": asdict(spec), "spec_sha256": spec.sha256,
        "environment": env.identity(), "environment_sha256": digest(env.identity()),
        "reference_sha256": reference.sha256, "marks": list(marks),
    }
    started = time.perf_counter()
    with Journal(directory / JOURNAL) as journal:
        if not journal.records:
            journal.append("start", opening)
            journal.sync()
        elif journal.records[0]["kind"] != "start" or journal.records[0]["body"] != json.loads(canonical(opening)):
            raise ExperimentMismatch(f"{directory} holds the journal of a different experiment")
        elif journal.records[-1]["kind"] != "finish" and any(journal.of_kind("finish")):
            raise JournalCorrupt(f"{journal.path}: records follow the finish record")

        if workers > 1:
            inner: ReplayEvaluator | ParallelEvaluator = ParallelEvaluator(
                game.make, workers, marks=marks, checkpoint_every=checkpoint_every)
        else:
            inner = ReplayEvaluator(env, marks=marks, checkpoint_every=checkpoint_every)
        evaluator = JournaledEvaluator(inner, journal)
        try:
            problem = Problem(evaluator, reference.inputs, tuple(env.alphabet), spec.budget)
            stopped = "algorithm returned"
            try:
                ALGORITHMS[spec.algorithm](problem, random.Random(spec.seed), **spec.options)
            except BudgetExhausted:
                stopped = "budget spent"
            except Stalled:
                stopped = "no new candidates"
        finally:
            if isinstance(inner, ParallelEvaluator):
                inner.close()

        best = Movie(problem.best)
        closing = {
            "best_sha256": best.sha256, "best_frames": problem.best_score.frames,
            "spent": problem.spent, "evaluations": problem.evaluations, "stopped": stopped,
        }
        finished = list(journal.of_kind("finish"))
        if not finished:
            journal.append("finish", closing)
        elif finished[0] != closing:
            raise ExperimentMismatch("this run disagrees with the journal's recorded outcome")
        # The chain head once the finish record is in place: the same for a run and its reruns.
        head = journal.head

    result = {
        **opening,
        "reference": {"sha256": reference.sha256, "frames": problem.reference_score.frames},
        "best": {"sha256": best.sha256, "frames": problem.best_score.frames},
        "improvement": problem.reference_score.frames - problem.best_score.frames,
        "budget": {"frames": spec.budget, "spent": problem.spent, "evaluations": problem.evaluations},
        "history": [list(point) for point in problem.history],
        "stopped": stopped,
        "journal_head": head,
    }
    (directory / REFERENCE).write_bytes(reference.encode())
    (directory / BEST).write_bytes(best.encode())
    (directory / RESULT).write_bytes(json.dumps(result, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    stats = {
        "seconds": round(time.perf_counter() - started, 3), "workers": workers,
        "frames_emulated": inner.emulated, "scores_read_from_journal": evaluator.replayed,
    }
    (directory / STATS).write_bytes(json.dumps(stats, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    return result
