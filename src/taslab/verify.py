"""Independent verification of an experiment's claim.

The verifier trusts nothing the search computed. It takes the two movies and the claim,
builds a fresh environment, replays both movies from power-on and recomputes every number.
A claim is ``verified`` only if every check passes; any failure, including evidence the
verifier cannot process, makes it ``refuted``.

What a verdict means is deliberately narrow: under the named environment, this exact movie
reaches the goal in the stated number of frames, repeatably, and the game's reference takes
the stated number more. It says nothing about whether a faster movie exists.

The journal is checked for agreement with the claim and with the replays, not for
authenticity. Whoever can rewrite a whole evidence directory can write a consistent journal;
the checks on the movies do not depend on it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from . import journal as journal_module
from .environment import digest
from .evidence import BEST, JOURNAL, REFERENCE, RESULT
from .games import get_game
from .movie import MAX_BYTES, Movie, MovieError
from .replay import IllegalInput, Run, replay

_START_FIELDS = ("taslab", "spec", "spec_sha256", "environment", "environment_sha256", "reference_sha256", "marks")
_MAX_CLAIM_BYTES = 16 * 2**20
_MAX_JOURNAL_BYTES = 2**30


class _TooLarge(OSError):
    pass


def _read(path: Path, limit: int) -> bytes:
    """The file's bytes, refusing files larger than ``limit`` before reading them."""
    if path.stat().st_size > limit:
        raise _TooLarge(f"{path.name} is larger than {limit} bytes")
    return path.read_bytes()


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True)
class Verdict:
    checks: tuple[Check, ...]
    improvement: int | None
    journal_checked: bool = True
    """False when the caller asked for the movies only: the verdict then says nothing
    about the search record."""

    @property
    def status(self) -> str:
        return "verified" if self.checks and all(check.passed for check in self.checks) else "refuted"


def verify(directory: Path | str, *, movies_only: bool = False) -> Verdict:
    """Check the claim in ``directory`` (as written by :func:`taslab.experiment.run`).

    With ``movies_only`` the journal is not required or read: the verdict then covers the
    two movies and the stated times, and nothing about the search that produced them.
    This function does not raise on bad evidence; it refutes."""
    checks: list[Check] = []
    improvement: list[int] = []
    try:
        _verify(Path(directory), movies_only, checks, improvement)
    except Exception as error:      # evidence is untrusted input: anything it provokes is a refutation
        checks.append(Check("evidence can be processed", False, f"{type(error).__name__}: {error}"[:200]))
    return Verdict(tuple(checks), improvement[0] if improvement else None, journal_checked=not movies_only)


def _verify(directory: Path, movies_only: bool, checks: list[Check], result: list[int]) -> None:
    def check(name: str, passed: object, detail: str = "") -> bool:
        checks.append(Check(name, bool(passed), detail[:200]))
        return bool(passed)

    # 1. The claim itself.
    try:
        claim = json.loads(_read(directory / RESULT, _MAX_CLAIM_BYTES))
        spec = claim["spec"]
        claimed_reference, claimed_best = claim["reference"], claim["best"]
        game = get_game(spec["game"])
        well_formed = all(type(value) is int for value in
                          (claimed_reference["frames"], claimed_best["frames"], claim["improvement"]))
        well_formed = well_formed and type(claimed_reference["sha256"]) is str and type(claimed_best["sha256"]) is str
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        check("claim is readable and names a known game", False, f"{type(error).__name__}: {error}")
        return
    if not check("claim is readable and names a known game", well_formed, str(spec["game"])):
        return

    # 2. The movies are the ones the claim names.
    movies: dict[str, Movie] = {}
    for label, filename, claimed in (("reference", REFERENCE, claimed_reference), ("best", BEST, claimed_best)):
        name = f"{label} movie is canonical and matches its recorded hash"
        try:
            movie = Movie.decode(_read(directory / filename, MAX_BYTES))
        except (OSError, MovieError) as error:
            check(name, False, str(error))
            continue
        if check(name, movie.sha256 == claimed["sha256"], movie.sha256[:16]):
            movies[label] = movie
    if len(movies) < 2:
        return

    # 3. The environment and reference are the ones the game defines today.
    identity = digest(game.make().identity())
    check("environment identity matches the claim",
          identity == claim.get("environment_sha256") == digest(claim.get("environment")), identity[:16])
    check("reference is the game's own reference movie",
          movies["reference"].sha256 == game.reference().sha256)

    # 4. Replay both movies from power-on, twice, on separately built environments.
    runs: dict[str, Run] = {}
    for label, movie in movies.items():
        try:
            first, second = replay(game.make(), movie), replay(game.make(), movie)
        except IllegalInput as error:
            check(f"{label} movie uses only legal inputs", False, str(error))
            continue
        check(f"{label} movie uses only legal inputs", True)
        if check(f"{label} movie replays identically from power-on", first.digest == second.digest,
                 f"trace {first.digest[:16]}"):
            runs[label] = first
    if len(runs) < 2:
        return

    # 5. The recorded times are the replayed times.
    reference, best = runs["reference"], runs["best"]
    check("reference reaches the goal at the recorded frame",
          reference.finished_at == claimed_reference["frames"],
          f"replayed {reference.finished_at}, recorded {claimed_reference['frames']}")
    check("best movie reaches the goal at the recorded frame",
          best.finished_at == claimed_best["frames"],
          f"replayed {best.finished_at}, recorded {claimed_best['frames']}")
    check("best movie has no input after the goal",
          best.finished_at is not None and len(movies["best"]) == best.finished_at,
          f"{len(movies['best'])} frames of input")
    improvement = None
    if reference.finished_at is not None and best.finished_at is not None:
        improvement = reference.finished_at - best.finished_at
        result.append(improvement)
    check("improvement equals the difference of the replayed times",
          improvement is not None and improvement == claim["improvement"],
          f"replayed {improvement}, recorded {claim['improvement']}")

    # 6. The journal is the record of this claim and agrees with the replays.
    if movies_only:
        return
    name = "journal is intact, belongs to this claim and agrees with the replays"
    try:
        if (directory / JOURNAL).stat().st_size > _MAX_JOURNAL_BYTES:
            raise _TooLarge("journal.jsonl is too large to check")
        records, head, torn = journal_module.read(directory / JOURNAL)
    except (OSError, journal_module.JournalCorrupt) as error:
        check(name, False, str(error))
        return
    check(name, _journal_agrees(claim, records, head, torn, movies, reference, best), f"{len(records)} records")


def _journal_agrees(claim: dict, records: list[dict], head: str, torn: int, movies: dict[str, Movie],
                    reference: Run, best: Run) -> bool:
    kinds = [record["kind"] for record in records]
    if torn or len(records) < 2 or kinds != ["start"] + ["scores"] * (len(records) - 2) + ["finish"]:
        return False
    if head != claim.get("journal_head"):
        return False
    start, finish = records[0]["body"], records[-1]["body"]
    if start != {field: claim.get(field) for field in _START_FIELDS} or digest(claim["spec"]) != claim["spec_sha256"]:
        return False
    if claim.get("reference_sha256") != movies["reference"].sha256:
        return False
    budget = claim.get("budget") or {}
    if budget.get("frames") != claim["spec"].get("budget"):
        return False
    if finish != {"best_sha256": movies["best"].sha256, "best_frames": claim["best"]["frames"],
                  "spent": budget.get("spent"), "evaluations": budget.get("evaluations"),
                  "stopped": claim.get("stopped")}:
        return False
    # The journal must record the reference at its replayed time, and its fastest candidate
    # must be exactly as fast as the best movie. The best movie itself may have been scored
    # under the hash of a longer candidate, before input after the goal was trimmed; where it
    # does appear, its time must be the replayed one. One row per candidate scored.
    if reference.finished_at is None or best.finished_at is None:
        return False
    replayed = {movies["reference"].sha256: reference.finished_at, movies["best"].sha256: best.finished_at}
    fastest, rows, names = None, 0, set()
    for record in records[1:-1]:
        scores = record["body"].get("scores")
        if type(scores) is not list:
            return False
        for row in scores:
            if type(row) is not list or len(row) != 4:
                return False
            name, frames, tiebreak, kinds = row
            if type(name) is not str or type(frames) is not int or type(tiebreak) is not int or type(kinds) is not list:
                return False
            if name in names or replayed.get(name, frames) != frames:
                return False
            names.add(name)
            rows += 1
            fastest = frames if fastest is None else min(fastest, frames)
    return (movies["reference"].sha256 in names and fastest == best.finished_at
            and rows == budget.get("evaluations") and type(budget.get("evaluations")) is int)
