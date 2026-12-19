# Changelog

## 0.1.0 (2026-12-19)

First public release.

- Canonical movie format with SHA-256 identity.
- `Environment` protocol; deterministic replay, state traces and first-divergence detection;
  determinism and snapshot-continuation checks.
- Search contract (`Problem`, `Score`, budget in cold-replay frames), run-length edit
  operators, and four algorithms: `scan`, `hill_climb`, `late_acceptance`, `diverse_beam`.
- Checkpoint-reusing evaluator and parallel evaluation with results independent of worker
  count.
- Experiments with an append-only hash-chained journal, one writer at a time, and recovery
  by journal replay.
- Independent verifier that refutes, never raises, on bad evidence, with negative-control
  tests.
- Causeway, a synthetic game with an exact solver, and six courses.
- Command line: `demo`, `run`, `verify`, `replay`, `bench`, `optimum`, `games`.
- Two worked plugin examples: a game adapter and a search algorithm.
