"""The contract between search algorithms and whatever evaluates their candidates."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Hashable, Protocol, Sequence

from ..movie import Inputs

NEVER = 10**9


@dataclass(frozen=True, order=True, slots=True)
class Score:
    """Lower is better. ``frames`` is the completion time, NEVER for a run that does not finish.

    ``tiebreak`` orders candidates whose ``frames`` are equal. For finished runs it is the
    negated sum of progress sampled at fixed frames, so a run that is further along at every
    sample ranks first even when an obstacle downstream absorbs the lead; for unfinished runs
    it is the negated final progress. ``kinds`` are the environment's coarse state labels at
    the evaluator's marks and take no part in the ordering."""

    frames: int = NEVER
    tiebreak: int = 0
    kinds: tuple[Hashable, ...] = field(default=(), compare=False)

    @property
    def finished(self) -> bool:
        return self.frames < NEVER


def trim(inputs: Inputs, score: Score) -> Inputs:
    """``inputs`` without the frames after the goal was reached, which are never played."""
    return inputs[:score.frames] if score.finished else inputs


class Evaluator(Protocol):
    """Scores candidates. An evaluator must be a pure function of the candidate."""

    def cost(self, inputs: Inputs) -> int:
        """Frames a replay of ``inputs`` from power-on would take. Known before evaluating."""

    def evaluate(self, batch: Sequence[Inputs]) -> list[Score]: ...


class SearchEnded(Exception):
    """Raised inside ``Problem.evaluate`` to end a search. Algorithms let it propagate."""


class BudgetExhausted(SearchEnded):
    """The budget cannot cover the next unseen candidate."""


class Stalled(SearchEnded):
    """Too many consecutive batches proposed nothing new.

    Seen candidates are free, so a search that keeps proposing them would never spend its
    budget and never stop. This bounds it."""


@dataclass
class Problem:
    """What a search algorithm is given: a reference to improve and a metered way to ask.

    The problem, not the algorithm, tracks the best candidate and the improvement history, so
    every algorithm is measured the same way and none has to report its own result.

    The budget is charged in cold-replay frames, ``evaluator.cost``, for each distinct
    candidate. That figure does not depend on caches, checkpoints or worker count, which is
    what makes an experiment's outcome a function of its specification alone.
    """

    evaluator: Evaluator
    reference: Inputs
    alphabet: tuple[int, ...]
    budget: int
    patience: int = 200      # consecutive batches without an unseen candidate before Stalled
    spent: int = 0
    evaluations: int = 0
    best: Inputs = ()
    best_score: Score = Score()
    reference_score: Score = Score()
    history: list[tuple[int, int]] = field(default_factory=list)   # (frames spent, best completion)
    _seen: dict[Inputs, Score] = field(default_factory=dict, repr=False)
    _idle: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
        self.reference = tuple(self.reference)
        if self.evaluator.cost(self.reference) > self.budget:
            raise ValueError("the budget does not cover one replay of the reference")
        self.reference_score = self.evaluate([self.reference])[0]
        if not self.reference_score.finished:
            raise ValueError("the reference does not reach the goal")

    @property
    def left(self) -> int:
        return self.budget - self.spent

    def evaluate(self, batch: Sequence[Inputs]) -> list[Score]:
        """Score every candidate in ``batch``, in order.

        A candidate seen before costs nothing. Raises :class:`BudgetExhausted` when the budget
        cannot cover the next unseen candidate; candidates before it in the batch have been
        scored and counted, and ``best`` already reflects them. Raises :class:`Stalled` after
        ``patience`` consecutive batches without an unseen candidate."""
        fresh: list[Inputs] = []
        queued: set[Inputs] = set()
        exhausted = False
        spent = self.spent
        for inputs in batch:
            if inputs in self._seen or inputs in queued:
                continue
            cost = self.evaluator.cost(inputs)
            if spent + cost > self.budget:
                exhausted = True
                break
            spent += cost
            queued.add(inputs)
            fresh.append(inputs)
        if fresh:
            scores = self.evaluator.evaluate(fresh)
            if len(scores) != len(fresh):
                raise ValueError("the evaluator returned a different number of scores than candidates")
            # Charged only now: an evaluator that raises leaves the problem as it was.
            self.spent = spent
            self.evaluations += len(fresh)
            for inputs, score in zip(fresh, scores):
                self._seen[inputs] = score
                if score < self.best_score:
                    self.best, self.best_score = trim(inputs, score), score
            # One history point per batch: scores inside a batch arrive together.
            if self.best_score.finished and (not self.history or self.history[-1][1] != self.best_score.frames):
                self.history.append((self.spent, self.best_score.frames))
        if exhausted:
            raise BudgetExhausted
        self._idle = 0 if fresh else self._idle + 1
        if self._idle >= self.patience:
            raise Stalled
        return [self._seen[inputs] for inputs in batch]
