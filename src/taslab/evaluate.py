"""Evaluators: score candidates by replaying them, reusing work through checkpoints."""

from __future__ import annotations

import multiprocessing
import os
import threading
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from typing import Hashable, Sequence

from .environment import Environment, EnvironmentFactory
from .movie import Inputs
from .search.core import NEVER, Score


class ReplayEvaluator:
    """Scores a candidate by playing it on one environment.

    Search candidates share long prefixes. While playing, the evaluator snapshots the
    environment every ``checkpoint_every`` frames under the exact inputs played so far; a later
    candidate starts from the longest stored prefix it agrees with instead of from power-on.
    Because the environment is deterministic, the score is the same either way. The frames
    actually stepped are counted in ``emulated``.

    ``marks`` are frame numbers at which the environment's coarse state label is recorded
    into the score, for search methods that keep candidates in different kinds of state.
    """

    SAMPLE_EVERY = 4    # frames between progress samples for the tiebreak

    def __init__(self, env: Environment, *, marks: Sequence[int] = (), checkpoint_every: int = 16,
                 max_checkpoints: int = 4096) -> None:
        if checkpoint_every < 0 or max_checkpoints < 1:
            raise ValueError("invalid checkpoint settings")
        self.env = env
        self.marks = frozenset(marks)
        self.every = checkpoint_every
        self.max_checkpoints = max_checkpoints
        self.emulated = 0
        self._legal = frozenset(env.alphabet)
        # inputs played so far -> (snapshot, labels recorded so far, progress summed so far)
        self._checkpoints: OrderedDict[Inputs, tuple[object, tuple[Hashable, ...], int]] = OrderedDict()

    def cost(self, inputs: Inputs) -> int:
        return min(len(inputs), self.env.horizon)

    def evaluate(self, batch: Sequence[Inputs]) -> list[Score]:
        return [self._play(inputs) for inputs in batch]

    def _resume(self, inputs: Inputs, limit: int) -> tuple[int, list[Hashable], int]:
        """Load the longest checkpointed prefix of ``inputs``; (frame, labels, summed progress)."""
        if self.every:
            for at in range(limit - limit % self.every, 0, -self.every):
                held = self._checkpoints.get(inputs[:at])
                if held is not None:
                    self._checkpoints.move_to_end(inputs[:at])
                    self.env.load(held[0])
                    return at, list(held[1]), held[2]
        self.env.reset()
        return 0, [], 0

    def _play(self, inputs: Inputs) -> Score:
        env, every, marks, legal = self.env, self.every, self.marks, self._legal
        limit = min(len(inputs), env.horizon)
        start, kinds, area = self._resume(inputs, limit)
        frame, finished = start, NEVER
        while frame < limit:
            buttons = inputs[frame]
            if buttons not in legal:
                break                        # an illegal input ends the run where it stands
            done = env.step(buttons)
            frame += 1
            if done:
                finished = frame
                break
            if frame % self.SAMPLE_EVERY == 0:
                area += env.observe().progress
            if frame in marks:
                kinds.append(env.observe().kind)
            if every and frame % every == 0 and inputs[:frame] not in self._checkpoints:
                self._checkpoints[inputs[:frame]] = (env.save(), tuple(kinds), area)
                if len(self._checkpoints) > self.max_checkpoints:
                    self._checkpoints.popitem(last=False)
        self.emulated += frame - start
        if finished == NEVER:
            return Score(NEVER, -env.observe().progress, tuple(kinds))
        return Score(finished, -area, tuple(kinds))


# -- parallel evaluation ------------------------------------------------------

_worker: ReplayEvaluator | None = None


def _exit_with_parent() -> None:
    parent = multiprocessing.parent_process()
    if parent is not None:
        parent.join()
        os._exit(1)


def _init_worker(make_env: EnvironmentFactory, marks: tuple[int, ...], checkpoint_every: int) -> None:
    global _worker
    # A pool worker otherwise waits for work forever when its parent is killed.
    threading.Thread(target=_exit_with_parent, daemon=True).start()
    _worker = ReplayEvaluator(make_env(), marks=marks, checkpoint_every=checkpoint_every)


def _work(chunk: list[Inputs]) -> tuple[list[Score], int]:
    assert _worker is not None
    before = _worker.emulated
    return _worker.evaluate(chunk), _worker.emulated - before


class ParallelEvaluator:
    """Spreads each batch over worker processes, one environment per process.

    Scores come back in batch order and do not depend on the number of workers, so a parallel
    experiment produces the same result as a serial one. ``make_env`` must be picklable: a
    module-level function or a ``functools.partial`` of one."""

    def __init__(self, make_env: EnvironmentFactory, workers: int, *, marks: Sequence[int] = (),
                 checkpoint_every: int = 16) -> None:
        if workers < 1:
            raise ValueError("at least one worker is required")
        self.workers = workers
        self.emulated = 0
        self._horizon = make_env().horizon
        # Spawned, not forked: a forked worker would inherit the parent's open files, among
        # them the journal and its lock, and could outlive a killed parent still holding it.
        self._pool = ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"),
                                         initializer=_init_worker,
                                         initargs=(make_env, tuple(marks), checkpoint_every))

    def cost(self, inputs: Inputs) -> int:
        return min(len(inputs), self._horizon)

    def evaluate(self, batch: Sequence[Inputs]) -> list[Score]:
        batch = list(batch)
        size = max(1, -(-len(batch) // self.workers))
        chunks = [batch[i:i + size] for i in range(0, len(batch), size)]
        scores: list[Score] = []
        for part, emulated in self._pool.map(_work, chunks):
            scores.extend(part)
            self.emulated += emulated
        return scores

    def close(self) -> None:
        self._pool.shutdown()

    def __enter__(self) -> "ParallelEvaluator":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
