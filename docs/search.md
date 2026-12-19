# Search

## Edit operators

Movies come in **runs**: stretches of frames with the same input. The operators in
`taslab.search.edits` work on runs, because a movie's behavior changes only where its input
changes.

Three operators enumerate a movie's single-edit neighborhood:

| Operator | Effect | Size |
|---|---|---|
| `removals` | One frame fewer in one run; everything after happens a frame sooner | one per run |
| `boundary_shifts` | One change of input made a frame earlier or later; length unchanged | up to two per boundary |
| `substitutions` | One frame set to a different input | $(\lvert A \rvert - 1)$ per frame |

Deleting any frame of a run gives the same movie, so there is one distinct removal per run
and not one per frame. For the 109-frame reference of `causeway/tour` the three operators
together produce 478 distinct neighbors.

Seven random **moves** drive the stochastic algorithms: `resize` and `insert` change a
movie's length, `transfer` moves a frame from one run to another up to three runs away, `slide` performs a
stretch of input sooner or later, `stretch` and `set` overwrite frames, and `swap` exchanges
two runs. `random_move` applies one move, or two in succession a third of the time, since
some improvements need two changes that are each harmful alone.

## Algorithms

Every algorithm starts from the reference and is charged against the same budget of replay
frames. An algorithm is a function of a `Problem` and a seeded `random.Random`;
[Extending](extending.md#a-search-algorithm) shows how to write one.

**`scan`** evaluates every single edit of the reference once. It measures how much is
available without any search and is the baseline for the others.

**`hill_climb`** is steepest-descent hill climbing: evaluate the whole neighborhood, adopt the
best neighbor, repeat, stop when no neighbor is better. It is deterministic and ends at a local
optimum, usually well before the budget is spent.

**`late_acceptance`** is late-acceptance hill climbing ([Burke and Bykov, 2017](#references)). Each round
draws a batch of random moves from the current movie and accepts the best one if it is no
worse than the current movie, or no worse than the movie the search held `memory` rounds
earlier. The second condition lets the search get temporarily worse, which hill climbing
cannot. Options: `memory` (default 50) and `batch` (default 8).

**`diverse_beam`** keeps a population with at most one movie per **kind**. A movie's kind is
the tuple of coarse state labels its environment reported at two fixed frames. A slower movie
in a state that nothing else occupies is kept, where a plain beam would discard it. Options:
`width` (default 24) and `per_parent` (default 6).

## Results on the bundled game

`causeway/tour` has a 109-frame reference and a proven optimum of 75 frames. Each algorithm
was run from ten seeds with a budget of two million replay frames:

| Algorithm | Best | Median | Worst | Runs reaching 75 |
|---|---|---|---|---|
| `scan` | 101 | 101 | 101 | 0 of 10 |
| `hill_climb` | 95 | 95 | 95 | 0 of 10 |
| `diverse_beam` | 85 | 85 | 85 | 0 of 10 |
| `late_acceptance` | 75 | 75 | 86 | 7 of 10 |

`scan` and `hill_climb` ignore the seed, so their ten results are identical. The rows come
from [`assets/data/measurements.json`](assets/data/measurements.json), which `tools/measure.py`
regenerates. Benchmark searches run in memory, without a journal or verification; the
demonstration recorded in the same file is a journaled experiment.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/experiment-dark.svg">
  <img alt="Convergence of the four algorithms and their final results over ten seeds" src="assets/experiment-light.svg" width="880">
</picture>

The differences lie in which gate openings each movie catches. The reference passes the five
gates at frames 20, 42, 60, 79 and 100. `scan` removes waste after the third gate. Hill
climbing goes further and finds the boost pad, but its 95-frame movie still passes the second
and third gates at frames 42 and 60: arriving at a closed gate a few frames sooner is worth
nothing, and no single edit gains the whole cycle needed to catch the opening before. The
85-frame movies pass the second gate one opening sooner, at frame 36. The 75-frame movies
also pass the fourth gate two openings sooner, at frame 61 instead of 72. Without the pad the
optimum is 88 frames.

These results describe one small synthetic game. They show that the algorithms behave
differently and that the difference can be measured against ground truth; they do not rank
the algorithms in general. On `causeway/summit`, where the optimum of 62 frames needs a
deliberate stop on a pad far from any gate, the best result of either stochastic algorithm
over ten seeds with the same budget was 77.

## Checkpoint reuse

`ReplayEvaluator` snapshots the environment every 16 frames while replaying, keyed by the
exact inputs played up to that point. When a later candidate begins with a stored prefix, the
evaluator loads the snapshot and replays only the remainder. Scores are unaffected; a test
compares them with cold replays for several checkpoint spacings and cache sizes. In the
demonstration run this cuts emulation by 38%. The saving grows with the length of
the movie relative to the checkpoint spacing.

## References

Burke, E. K. and Bykov, Y. (2017). The late acceptance Hill-Climbing heuristic. *European
Journal of Operational Research*, 258(1), 70-78.
