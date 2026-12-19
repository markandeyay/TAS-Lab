"""The command line, available as ``taslab`` and as ``python -m taslab``."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from . import __version__, bench, evidence, experiment
from .games import GAMES, get_game
from .journal import JournalBusy, JournalCorrupt
from .movie import Movie, MovieError
from .replay import IllegalInput, replay
from .search import ALGORITHMS
from .verify import verify


def _history_table(history: list[list[int]]) -> str:
    lines = [f"   {'frames spent':>14}  {'best':>5}"]
    lines += [f"   {spent:>14,}  {best:>5}" for spent, best in history]
    return "\n".join(lines)


def _print_verdict(directory: Path, movies_only: bool = False) -> int:
    verdict = verify(directory, movies_only=movies_only)
    for check in verdict.checks:
        detail = f"  ({check.detail})" if check.detail else ""
        print(f"   {'pass' if check.passed else 'FAIL'}  {check.name}{detail}")
    if verdict.status != "verified":
        print("   Verdict: refuted.")
        return 1
    gain = verdict.improvement or 0
    frames = f"{abs(gain)} frame{'s' * (abs(gain) != 1)}"
    outcome = f"{frames} faster than" if gain > 0 else f"{frames} slower than" if gain < 0 else "the same length as"
    scope = " The journal was not checked." if movies_only else ""
    print(f"   Verdict: verified, {outcome} the reference.{scope}")
    return 0


def _run_summary(result: dict, directory: Path) -> None:
    stats = json.loads((directory / evidence.STATS).read_bytes())
    reference, best = result["reference"]["frames"], result["best"]["frames"]
    budget = result["budget"]
    print(_history_table(result["history"]))
    print(f"   Best movie: {best} frames, {reference - best} fewer than the reference "
          f"({100 * (reference - best) / reference:.1f}%).")
    share = f", {100 * stats['frames_emulated'] / budget['spent']:.0f}% of the {budget['spent']:,} charged"
    print(f"   {budget['evaluations']:,} candidates scored in {stats['seconds']:.1f} s; "
          f"{stats['frames_emulated']:,} frames emulated{share}.")
    if stats["scores_read_from_journal"]:
        print(f"   {stats['scores_read_from_journal']:,} scores were read back from the journal.")


def cmd_games(args: argparse.Namespace) -> int:
    for name in sorted(GAMES):
        print(f"{name:20} {GAMES[name].summary}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    spec = experiment.Spec(args.game, args.algorithm, args.budget, args.seed)
    print(f"{spec.algorithm} on {spec.game}, seed {spec.seed}, budget {spec.budget:,} replay frames")
    result = experiment.run(spec, args.out, workers=args.workers)
    _run_summary(result, Path(args.out))
    print(f"Evidence written to {args.out}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    return _print_verdict(Path(args.directory), args.movies_only)


def cmd_replay(args: argparse.Namespace) -> int:
    game = get_game(args.game)
    try:
        movie = Movie.decode(Path(args.movie).read_bytes())
        run = replay(game.make(), movie)
    except (OSError, MovieError, IllegalInput) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    reached = f"goal reached after {run.finished_at} frames" if run.finished_at else "goal not reached"
    print(f"{args.movie}: {len(movie)} frames of input, {reached}")
    print(f"movie sha256 {movie.sha256}")
    print(f"trace sha256 {run.digest}")
    return 0 if run.finished_at else 1


def cmd_optimum(args: argparse.Namespace) -> int:
    game = get_game(args.game)
    if game.optimum is None:
        print(f"{args.game} does not provide an exact solver", file=sys.stderr)
        return 2
    print(f"{args.game}: the goal cannot be reached in fewer than {game.optimum()} frames "
          f"(reference: {len(game.reference())})")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    game = get_game(args.game)
    if args.seeds < 1:
        raise ValueError("--seeds must be at least 1")
    for name in args.algorithm or ():
        if name not in ALGORITHMS:
            raise KeyError(f"unknown algorithm {name!r}; known: {', '.join(sorted(ALGORITHMS))}")
    rows = bench.compare(args.game, args.budget, range(args.seeds), args.algorithm or None)
    print(f"{args.game}, budget {args.budget:,} replay frames, {args.seeds} seeds, "
          f"reference {len(game.reference())} frames")
    print(f"{'algorithm':18} {'best':>5} {'median':>7} {'worst':>6}")
    for row in bench.summarize(rows):
        print(f"{row['algorithm']:18} {row['best']:>5} {row['median']:>7g} {row['worst']:>6}")
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"Rows written to {args.json}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    game = get_game(args.game)
    out = Path(args.out)
    reference = game.reference()
    print(f"TAS Lab {__version__} demonstration on {args.game} ({game.summary})\n")

    print("1. Reference")
    run = replay(game.make(), reference)
    print(f"   The reference movie reaches the goal in {run.finished_at} frames.\n")

    spec = experiment.Spec(args.game, args.algorithm, args.budget, args.seed)
    print(f"2. Search: {spec.algorithm}, seed {spec.seed}, budget {spec.budget:,} replay frames")
    result = experiment.run(spec, out, workers=args.workers)
    _run_summary(result, out)

    print("\n3. Independent verification: a separate process replays both movies from power-on")
    # A separate interpreter shares no state with the search above.
    command = [sys.executable, "-m", "taslab", *(f"--plugin={p}" for p in args.plugin), "verify", str(out)]
    child = subprocess.run(command, check=False, capture_output=True, text=True)
    print(child.stdout, end="")
    print(child.stderr, end="", file=sys.stderr)
    verified = child.returncode == 0

    if game.optimum is not None:
        print("\n4. Ground truth")
        optimum, best = game.optimum(), result["best"]["frames"]
        print(f"   Exhaustive search shows the goal cannot be reached in fewer than {optimum} frames.")
        print("   The search found an optimal movie." if best == optimum
              else f"   The best movie found is {best - optimum} frames from optimal.")
    print(f"\nEvidence written to {out}")
    return 0 if verified else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="taslab", description="Deterministic experiments on tool-assisted speedruns: search, replay, verify.")
    parser.add_argument("--version", action="version", version=f"taslab {__version__}")
    parser.add_argument("--plugin", action="append", default=[], metavar="MODULE",
                        help="import MODULE first; it may register games and algorithms (repeatable)")
    commands = parser.add_subparsers(dest="command", required=True)

    def experiment_options(p: argparse.ArgumentParser, out: str) -> None:
        p.add_argument("--game", default="causeway/tour")
        p.add_argument("--algorithm", default="late_acceptance")
        p.add_argument("--budget", type=int, default=2_000_000, help="replay frames the search may spend")
        p.add_argument("--seed", type=int, default=0)
        p.add_argument("--workers", type=int, default=1, help="worker processes; does not change the result")
        p.add_argument("--out", default=out, help="directory for the journal and evidence")

    p = commands.add_parser("demo", help="reference, search, independent verification, ground truth")
    experiment_options(p, "runs/demo")
    p.set_defaults(handler=cmd_demo)

    p = commands.add_parser("run", help="run or resume one experiment")
    experiment_options(p, "runs/experiment")
    p.set_defaults(handler=cmd_run)

    p = commands.add_parser("verify", help="independently check the claim in an experiment directory")
    p.add_argument("directory")
    p.add_argument("--movies-only", action="store_true",
                   help="check the two movies and their times without requiring a journal")
    p.set_defaults(handler=cmd_verify)

    p = commands.add_parser("replay", help="play a movie from power-on and print its trace digest")
    p.add_argument("movie")
    p.add_argument("--game", default="causeway/tour")
    p.set_defaults(handler=cmd_replay)

    p = commands.add_parser("bench", help="compare algorithms under equal budgets")
    p.add_argument("--game", default="causeway/tour")
    p.add_argument("--budget", type=int, default=500_000)
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--algorithm", action="append", help="limit to this algorithm (repeatable)")
    p.add_argument("--json", metavar="FILE", help="also write every row to FILE")
    p.set_defaults(handler=cmd_bench)

    p = commands.add_parser("optimum", help="print a game's proven optimum, when it has an exact solver")
    p.add_argument("--game", default="causeway/tour")
    p.set_defaults(handler=cmd_optimum)

    p = commands.add_parser("games", help="list registered games")
    p.set_defaults(handler=cmd_games)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.plugin and os.getcwd() not in sys.path:
            # The installed command does not search the working directory; plugins usually live there.
            sys.path.insert(0, os.getcwd())
        for module in args.plugin:
            try:
                importlib.import_module(module)
            except ImportError as error:
                raise ValueError(f"cannot import plugin {module!r}: {error}") from None
        return args.handler(args)
    except (KeyError, ValueError, OSError, experiment.ExperimentMismatch, JournalCorrupt, JournalBusy) as error:
        if os.environ.get("TASLAB_TRACEBACK"):
            raise           # a plugin under development needs the traceback, not a one-line summary
        message = error.args[0] if isinstance(error, KeyError) and error.args else error
        print(f"error: {message}", file=sys.stderr)
        return 2
