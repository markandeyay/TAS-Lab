# Concepts

A tool-assisted speedrun (TAS) is a recorded sequence of controller inputs that completes a
game as fast as possible when an emulator plays it back, one input per video frame. This page
states the problem of improving one precisely.

## The problem

A game, as the engine sees it, is a deterministic machine. Let $S$ be its set of states,
$s_0 \in S$ the power-on state and $A$ a finite alphabet of controller inputs (button masks:
integers whose bits name the buttons held).
One frame is one application of the transition function

$$f : S \times A \to S .$$

A **movie** is a finite sequence of inputs $m = (a_1, \dots, a_n)$. Playing it from power-on
visits the states $s_i = f(s_{i-1}, a_i)$. A goal predicate $g : S \to \{0, 1\}$ marks the
states in which the game counts as finished. The **completion time** of a movie is the first
frame at which the goal holds,

$$T(m) = \min \{\, i : g(s_i) = 1 \,\},$$

with $T(m) = \infty$ if it never does. Given a **reference** movie $m_{\mathrm{ref}}$ with
finite $T(m_{\mathrm{ref}})$, the task is to find a movie with a smaller completion time:

$$\min_{m \in A^{*}} T(m).$$

The search space is the set of all input sequences. For an alphabet of five inputs and a
100-frame movie that is $5^{100}$ candidates, so the engine does not search it uniformly. It
searches the neighborhood of movies that already work.

## What makes it hard

Three properties of real games shape the engine's design. The bundled game reproduces the
second and third; it is cheap to evaluate by design.

**Evaluation is expensive.** $T(m)$ can only be found by running $f$, which for an emulated
console means emulating every frame. The engine therefore counts cost in frames, never in
candidates, and reuses work between candidates that share a prefix.

**The objective is flat almost everywhere.** Most single changes to a working movie either
break it or leave $T$ unchanged. Many games also quantize time: a door or a level transition
that acts only on certain frames absorbs any gain smaller than its period. A search that
accepts only strict improvements in $T$ sees nothing to follow.

**Gains interact.** Reaching a point earlier changes what happens after it. An input sequence
tuned for one arrival time can fail for another, so a local gain is not a gain until the
rest of the movie has been replayed.

## Movies

A movie is stored as text: a header line, then one decimal button mask per line.

```text
taslab-movie 1
1
1
3
0
```

The decoder rejects anything that would not re-encode to the same bytes, so a movie has
exactly one byte representation and its SHA-256 identifies it. Frame $i$ of the file is the
input $a_{i+1}$ applied between states $s_i$ and $s_{i+1}$.

## Environments

An **environment** is the engine's view of $f$. It supplies `reset` (return to $s_0$), `step`
(apply one input and report whether the goal holds), `save` and `load` (snapshot and restore
a state) and `observe` (expose the values the engine may compare between replays). The
engine relies on two assumptions about it:

1. **Determinism.** `reset` followed by the same inputs always produces the same
   observations.
2. **Snapshot fidelity.** After `load(save())`, execution continues exactly as it would have
   without the round trip.

Neither can be proved from outside, so the engine tests them: `check_determinism` replays a
movie on separately built environments and compares traces, and `check_snapshots` interrupts
a replay with save and load at regular intervals and requires the same trace. An environment
also reports an **identity**, a dictionary naming everything that determines its behavior.
Results obtained under one identity are never compared with results from another.

## Scores

The evaluator returns a **score** for each candidate, ordered lexicographically:

$$\mathrm{score}(m) = \bigl(T(m),\; -P(m)\bigr).$$

For a movie that finishes, $P(m) = \sum_{k \ge 1,\; 4k < T(m)} p(s_{4k})$ sums the
environment's progress measure $p$ at every fourth frame before the goal. It breaks ties between movies with equal
completion times in favor of the one that is further along throughout. This is what lets a
search accumulate small gains behind an obstacle that absorbs them, until together they are
large enough to pass it one cycle sooner. For a movie that does not finish, $P$ is the
progress reached at the end.

## Budgets

A search may spend a fixed **budget** $B$ of **replay frames**. Each distinct candidate $m$ is
charged

$$c(m) = \min(|m|, H),$$

where $H$ is the environment's horizon, the number of frames after which an unfinished run
is abandoned. This is the cost of replaying the candidate from power-on. The frames actually
emulated are usually fewer, because of checkpoint reuse, but the charge deliberately ignores
that: a cost that depended on cache contents would make the search's trajectory depend on
them too. Charging the cold cost keeps the outcome a function of the specification alone.
A candidate that has been scored before is free.

## Experiments and claims

An **experiment** is the tuple (game, algorithm, budget, seed, options). Its outcome is a
**claim**: a movie $m^{\ast}$, its completion time and the reference's. [Experiments](experiments.md)
describes how a claim is produced and why it is reproducible; [Verification](verification.md)
describes how it is checked.

## Terms

| Term | Meaning here |
|---|---|
| Movie | A sequence of inputs, one per frame |
| Candidate | A movie proposed by a search and not yet known to be better |
| Reference | The movie an experiment starts from |
| Run of inputs | A stretch of consecutive frames with the same input |
| Replay | Playing a movie from power-on |
| Replay frames | The unit of the budget: frames a replay from power-on would take |
| Evidence record | `result.json`, which holds the claim the verifier checks |
