<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/header-dark.svg">
  <img alt="TAS Lab" src="docs/assets/header-light.svg" width="880">
</picture>

A research engine for finding, measuring and verifying improvements to tool-assisted speedruns
through deterministic experimentation.

A tool-assisted speedrun (TAS) is a recorded sequence of controller inputs, one per video frame,
that completes a game as fast as possible when an emulator plays it back. The recording is
called a movie. Improving one is a search problem with an unusual structure: the objective is
exact and reproducible, a single evaluation can cost minutes of emulation, and a change that
saves a frame early can cost many later. TAS Lab treats the search as an experiment. Every
experiment is a deterministic function of its specification, every score is journaled as it is
obtained, and no result counts until a separate process has replayed it from power-on, the
machine's initial state with no saved data.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/experiment-dark.svg">
  <img alt="Best completion time found by four search algorithms against replay frames spent, and their final results over ten seeds" src="docs/assets/experiment-light.svg" width="880">
</picture>

The figure is drawn from recorded runs of the bundled example. A reference movie takes 109
frames; exhaustive search proves 75 is optimal. The single-edit scan and hill climbing stop at
101 and 95 frames. Late-acceptance hill climbing reaches the optimum in seven of ten seeds
within the same budget.

## Result on a real game

TAS Lab was built for a research project on *New Super Mario Bros.* (Nintendo DS). That
project produced a movie 14 frames (0.234 s) shorter than the published "warps" run it started
from: 72,891 input frames against 72,905, or 20:18.381 against 20:18.615. The movie was then
replayed from power-on by a verification procedure kept separate from the search. The case
study is at [markandeyay/nsmbTAS](https://github.com/markandeyay/nsmbTAS).

This repository is the public edition of the engine: its general machinery, with a synthetic
game in place of a commercial one. The emulator integration, the game-specific tooling and
the input files from that project are not published.

## Quickstart

Requires Python 3.10 or later. There are no other dependencies.

```console
$ git clone https://github.com/markandeyay/TAS-Lab.git
$ cd TAS-Lab
$ python -m pip install -e .
$ taslab demo
```

The demonstration takes a few seconds. It replays a reference movie, searches for a faster
one, verifies the result in a separate process and compares it with the proven optimum:

```text
1. Reference
   The reference movie reaches the goal in 109 frames.

2. Search: late_acceptance, seed 0, budget 2,000,000 replay frames
   ...
   Best movie: 75 frames, 34 fewer than the reference (31.2%).

3. Independent verification: a separate process replays both movies from power-on
   pass  best movie replays identically from power-on  (trace 951713c8db08fc66)
   pass  best movie reaches the goal at the recorded frame  (replayed 75, recorded 75)
   ...
   Verdict: verified, 34 frames faster than the reference.

4. Ground truth
   Exhaustive search shows the goal cannot be reached in fewer than 75 frames.
   The search found an optimal movie.
```

The trace digest and every number above are the same on every machine. The evidence is
written to `runs/demo`; `taslab verify runs/demo` checks it again, and
`taslab replay runs/demo/best.movie` plays the movie on its own. To run without installing,
set `PYTHONPATH` to `src` and use `python -m taslab demo`.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/workflow-dark.svg">
  <img alt="Five steps: reference, search, claim, verification, verdict" src="docs/assets/workflow-light.svg" width="880">
</picture>

An experiment starts from a movie that already reaches the goal. A search algorithm proposes
edited movies; an evaluator replays each one and returns a score; the engine meters a budget
and keeps the best candidate. The claim that results, a movie and the frame at which it
finishes, is then handed to a verifier that shares no scoring code with the search. It rebuilds the
environment, replays the reference and the candidate from power-on, and recomputes every
number. One failed check refutes the claim.

Three properties hold by construction and are covered by tests:

- **Reproducible.** Rerunning a specification reproduces the evidence record and the journal
  byte for byte. The number of worker processes does not change them.
- **Resumable.** An interrupted experiment continues from its journal and ends with the same
  bytes as an uninterrupted one.
- **Conservative.** The verifier accepts a claim only after replaying it. Tampered movies,
  inflated times, substituted references, journals that contradict the claim and evidence
  built to crash the verifier are each refuted by a test.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
  <img alt="Architecture: specification, search algorithm, problem, evaluator and environment on one side; evidence record, journal and verifier on the other" src="docs/assets/architecture-light.svg" width="880">
</picture>

The engine has two extension points. An **environment** adapts anything that can be stepped
one frame at a time and snapshotted; the interface is six methods (`identity`, `reset`, `step`,
`save`, `load`, `observe`). A **search algorithm** is
a function that proposes candidates to a `Problem` and reads back scores. Both are registered
by name, and [`examples/`](examples) holds a complete one of each in under a hundred lines.

## The example game

Emulated games are slow to evaluate and cannot be redistributed, so the repository ships
Causeway, a small deterministic runner invented for this purpose. It has momentum,
variable-length jumps, gates that open on a cycle and pads that trade time now for speed
later. Those mechanics create the plateaus and deceptive local optima that make real games
hard to optimize, and the state space is small enough to solve exactly, so every search
result can be compared with the true optimum.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/spacetime-dark.svg">
  <img alt="Position against time for the reference movie and the best movie; the best movie waits on a boost pad at a gate and then runs faster" src="docs/assets/spacetime-light.svg" width="880">
</picture>

Each gate is a horizontal line that can be crossed only where an open interval is drawn. The
best movie passes the second gate one opening sooner than the reference, presses down on the
boost pad while it waits at the third, and stays ahead through every gate after it.

## Capabilities

| Area | What is included |
|---|---|
| Replay | Canonical movie format with one byte representation per movie; replay from power-on; state traces; first-divergence detection; determinism and snapshot-continuation checks |
| Search | Run-length edit operators; exhaustive single-edit scan, steepest descent, late-acceptance hill climbing and a diversity-preserving beam; a registry for your own |
| Evaluation | Checkpoint reuse across candidates with shared prefixes; parallel evaluation in worker processes with results independent of worker count |
| Experiments | Seeded, budgeted runs; append-only hash-chained journal; crash recovery by journal replay |
| Verification | Independent replay in a separate process; fourteen checks on the demonstration; evidence records with SHA-256 identities |
| Benchmarking | Equal-budget comparison across algorithms and seeds; exact optimum for the bundled game |

## Limitations

- No emulator adapter is included. Connecting a real emulator means implementing the
  [environment interface](docs/extending.md) against it, and the result is only as
  deterministic as that emulator.
- The verifier establishes that a movie finishes when claimed under a named environment. It
  does not establish that no faster movie exists, and for a real game it does not replace
  review by the community that publishes the runs.
- Scheduling is in-process. Long campaigns across machines, storage management and resource
  admission are not in this release.
- On the harder bundled course (`causeway/summit`) no bundled algorithm found the optimum in
  ten seeds at the benchmark budget.

[docs/limitations.md](docs/limitations.md) has the full list.

## Documentation

| Document | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | Installation, the command line, troubleshooting |
| [Concepts](docs/concepts.md) | The optimization problem, assumptions and notation |
| [Search](docs/search.md) | Edit operators, the bundled algorithms and how they compare |
| [Experiments](docs/experiments.md) | Specifications, the journal, recovery and reproducibility |
| [Verification](docs/verification.md) | What is checked, and what a verdict does and does not mean |
| [Extending](docs/extending.md) | Writing a game adapter or a search algorithm |
| [Architecture](docs/architecture.md) | Modules and the dependencies between them |
| [Limitations](docs/limitations.md) | Known gaps and what the release does not attempt |

## Contributing

Bug reports and proposals are welcome. Code contributions can be merged once a license is
in place; see [CONTRIBUTING.md](CONTRIBUTING.md). Security reports go through
[SECURITY.md](SECURITY.md).

## Acknowledgments

The *New Super Mario Bros.* work builds on movies published at
[TASVideos](https://tasvideos.org): the "warps" run by clockwatcher and Hartmann
([4647M](https://tasvideos.org/4647M)) and the "warpless" run by Glitchman24, Soig and
clockwatcher ([5704M](https://tasvideos.org/5704M)). Late-acceptance hill climbing is due to
Burke and Bykov (2017); the reference is in [docs/search.md](docs/search.md#references).

## Citation and license

To cite the software, use the metadata in [CITATION.cff](CITATION.cff).

No license has been chosen yet. Until one is added, the source is available to read and
evaluate, and all rights are reserved.
