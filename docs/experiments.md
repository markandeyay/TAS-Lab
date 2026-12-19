# Experiments

## Specification

An experiment is fully described by five values:

| Field | Meaning |
|---|---|
| `game` | A registered game, which fixes the environment and the reference movie |
| `algorithm` | A registered search algorithm |
| `budget` | Replay frames the search may spend |
| `seed` | Seed of the random generator handed to the algorithm |
| `options` | Keyword arguments for the algorithm, as plain JSON. Python API only; the command line uses each algorithm's defaults |

`Spec.sha256` is the SHA-256 of the canonical JSON of these fields. From Python:

```python
from taslab.experiment import Spec, run

result = run(Spec("causeway/tour", "late_acceptance", budget=2_000_000, seed=0), "runs/tour")
print(result["best"]["frames"], result["improvement"])
```

## Why the outcome is a function of the specification

Four rules make an experiment reproducible, and each closes a specific source of variation.

1. **Algorithms draw randomness only from the seeded generator.** Their only source of
   randomness is the `random.Random(seed)` they are given.
2. **Scores are a pure function of the candidate.** The environment is deterministic, and the
   evaluator's checkpoint cache changes how much is emulated but never what is returned.
3. **The budget is charged in cold-replay frames.** The charge for a candidate depends on its
   length only, so cache hits and worker count cannot move the point at which the budget
   runs out.
4. **The engine, not the algorithm, records the outcome.** `Problem` tracks the best
   candidate and the improvement history from the scores it hands out.

The consequence is that `result.json`, `best.movie` and `journal.jsonl` are byte-identical
across reruns, across worker counts, across checkpoint settings and across the supported
Python versions and platforms. The test suite asserts the first three directly. For the
last, it pins the SHA-256 of the demonstration's best movie and journal, so a platform or
version that drifts fails continuous integration.

`run` also accepts `workers` and `checkpoint_every` (default 16; 0 replays every candidate from
power-on). Neither is part of the specification, because neither affects the outcome.

## Lifecycle

```text
start      journal the specification, environment identity and reference hash
search     the algorithm proposes batches; each batch of new scores is one journal record
stop       the budget is spent, the algorithm returns, or it proposes nothing new
finish     journal the best movie's hash, its time and the totals
evidence   write result.json, reference.movie, best.movie and stats.json
```

A search stops for one of three recorded reasons. `budget spent` means the next unseen
candidate would exceed the budget. `algorithm returned` means the algorithm finished on its
own, as descent does at a local optimum. `no new candidates` means 200 consecutive batches
contained only candidates already scored. Seen candidates are free, so without this rule a
search in a small space could loop without ever spending its budget.

## The journal

`journal.jsonl` holds one JSON record per line. Each record carries a sequence number, a
kind, a body and the SHA-256 of the previous line; the first record names a hash of 64 zeros.

```json
{"body":{"scores":[["b6673be9...",109,-3377,[[10,2,false,false,6],[19,1,false,false,12]]]]},"kind":"scores","prev":"ffed7e2b...","seq":1}
```

A `scores` record lists, for each newly evaluated candidate, the SHA-256 of its movie, its
completion time, its tiebreak and its state labels. The line above is the reference movie of
`causeway/tour`, with the two hashes shortened. A candidate that does not reach the goal is
recorded with a completion time of 1000000000.

The chain makes edits to completed records detectable: changing, inserting, removing or
reordering a line breaks its link to the line after it. Removing records from the end leaves a
shorter valid chain, which is why `result.json` records the hash of the final line as
`journal_head`.

The chain shows consistency, not authorship. Someone who rewrites the whole directory can
produce a different journal that is also consistent. To audit a search record, rerun its
specification in an empty directory and compare `journal_head`: the outcome is a function of
the specification, so an honest record reproduces exactly.

A journal has one writer at a time. `run` takes an exclusive lock on it and fails with an
error if another process holds it.

Records are flushed to the operating system as they are written and forced to disk at the
start and the end of the experiment. A killed process therefore loses nothing. A power
failure can lose the most recent records, which the recovery procedure below tolerates.

## Recovery

`run` on a directory that already holds a journal resumes the experiment:

1. The journal is read and its chain checked. A partial last line, the mark of an
   interrupted write, is discarded. A complete line that fails the check is an error.
2. The first record must describe the same specification, environment and reference. A
   directory belongs to one experiment.
3. The search starts again from the beginning with the same seed. Whenever it asks for a
   candidate whose score is in the journal, the score is read back instead of replayed.
4. When the search passes the end of the journal it continues normally, appending records.

Because the search is deterministic, step 3 retraces the interrupted experiment exactly, at
the cost of the algorithm's own bookkeeping and no emulation. The test suite cuts a journal at
four points, including the middle of a record, resumes each and requires the same bytes as an
uninterrupted experiment.

The same mechanism is a partial self-check. Rerunning a finished experiment must reproduce
the recorded outcome from journaled scores alone; if the rerun asks for a candidate the
journal never scored, or ends with a different best movie, `run` raises `ExperimentMismatch`.
Tests rewrite a journaled score and the recorded outcome, repair the hash chain as a forger
would, and confirm each rerun is rejected. An altered score that does not change the path of
the search is not caught this way; the audit described above catches it.

## Parallel evaluation

With `--workers N`, each batch is split across `N` processes, started with the `spawn`
method on every platform. Every process owns its own environment and checkpoint cache. Scores are returned in batch order, and the journal records
batches, not workers, so the evidence is identical to a serial run. The algorithm, the
budget accounting and the journal stay in the parent process.

## The evidence record

`result.json` holds:

| Field | Contents |
|---|---|
| `spec`, `spec_sha256` | The specification and its digest |
| `environment`, `environment_sha256` | The environment's identity and its digest |
| `reference`, `best` | For each movie, its SHA-256 and the frame at which it reaches the goal |
| `improvement` | Reference frames minus best frames |
| `budget` | Frames allowed, frames spent, candidates scored |
| `history` | Each improvement as a pair: frames spent, best completion time |
| `stopped` | Why the search ended |
| `journal_head` | SHA-256 of the journal's last line |
| `marks`, `taslab` | The frames at which state labels are sampled, and the engine version |

## What is not reproducible

`stats.json` records wall time, the number of frames actually emulated and the number of
scores read back from the journal. These depend on the machine, the worker count and whether
the run was resumed. They are kept out of `result.json` for that reason.
