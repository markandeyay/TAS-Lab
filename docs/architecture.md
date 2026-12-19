# Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <img alt="Architecture diagram" src="assets/architecture-light.svg" width="880">
</picture>

## Modules

| Module | Responsibility | Depends on |
|---|---|---|
| `taslab.movie` | Input sequences, canonical encoding, SHA-256 identity, runs | nothing |
| `taslab.environment` | The `Environment` protocol, `Observation`, canonical JSON digests | nothing |
| `taslab.replay` | Replay from power-on, traces, divergence, determinism and snapshot checks | `movie`, `environment` |
| `taslab.search.core` | `Score`, the `Evaluator` protocol, `Problem` with its budget and history | `movie` |
| `taslab.search.edits` | Edit operators and random moves | `movie` |
| `taslab.search.algorithms` | The bundled algorithms and the algorithm registry | `movie`, `search.core`, `search.edits` |
| `taslab.evaluate` | `ReplayEvaluator` with checkpoint reuse, `ParallelEvaluator` | `environment`, `movie`, `search.core` |
| `taslab.journal` | Append-only hash-chained log | `environment` (for canonical JSON) |
| `taslab.games` | The game registry and the bundled game | `environment`, `movie` |
| `taslab.evidence` | File names of an evidence directory | nothing |
| `taslab.experiment` | `Spec`, journaled evaluation, `run` | `environment`, `evaluate`, `evidence`, `games`, `journal`, `movie`, `search` |
| `taslab.verify` | Independent verification of an evidence directory | `environment`, `evidence`, `games`, `journal`, `movie`, `replay` |
| `taslab.bench` | Equal-budget comparisons | `evaluate`, `games`, `search` |
| `taslab.cli` | The command line | `bench`, `evidence`, `experiment`, `games`, `journal`, `movie`, `replay`, `search`, `verify` |

Search algorithms never import an environment. They see candidates and scores through
`Problem`, which is why the same algorithm runs unchanged on any game.

The verifier does not load the search, the evaluator or the experiment runner; a test
asserts it. It shares with them only the movie format, the game registry, the journal reader
and the names of the evidence files, which is the smallest set that lets it replay a movie
and check the record.

## Data flow of one experiment

1. `run` builds the game's environment and reference, and opens the journal.
2. A `ReplayEvaluator` (or a `ParallelEvaluator` over several) is wrapped in a
   `JournaledEvaluator`, which answers from the journal when it can and records every new
   batch of scores.
3. A `Problem` wraps that evaluator. It charges the budget, deduplicates candidates, and
   records the best candidate and the history.
4. The algorithm runs against the `Problem` until the search ends.
5. `run` writes the finish record, then the evidence files.

## Design decisions

**Costs in frames, charged cold.** The budget counts the frames a replay from power-on would
take. Counting candidates would favor algorithms that propose long movies; counting frames
actually emulated would make results depend on cache state.

**The problem owns the result.** Algorithms cannot report a best candidate; they can only
ask for scores. Every algorithm is therefore measured identically, and a bug in an algorithm
cannot produce a claim that no evaluation supports.

**Recovery by replaying the log.** Algorithms hold arbitrary state, and serializing it would
put a burden on every algorithm author. Journaling scores and rerunning the deterministic
search recovers that state without emulation, and the rerun doubles as a consistency check.

**One representation per movie.** The decoder rejects non-canonical encodings, so equal
movies have equal bytes and a hash is an identity.

**Verification is separate code.** The verifier replays with `taslab.replay`, the search
scores with `taslab.evaluate`. A defect in checkpoint reuse or parallel dispatch cannot hide
itself from a verifier that uses neither.
