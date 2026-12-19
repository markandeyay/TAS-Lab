# Verification

A search can be wrong in ways that produce a plausible number: a stale cache, a score
attributed to the wrong candidate, a movie written out differently from the one that was
scored. Verification is the step that does not depend on any of that being right.

## What the verifier does

`taslab verify DIRECTORY` reads three files: `result.json`, the evidence record that holds
the claim, and the two movies, `reference.movie` and `best.movie`. The last check reads the
journal. It builds its own environment from the game's name and replays both movies from
power-on. In the demonstration it runs as a separate operating-system process.

The checks, in order:

| Check | Refutes |
|---|---|
| The claim is readable and names a known game | Malformed or incomplete claims |
| Each movie is canonical and matches its recorded hash | A movie edited after the fact |
| The environment's identity matches the claim | A result obtained under different rules or settings |
| The reference is the game's own reference movie | An improvement measured against a slower stand-in |
| Each movie uses only legal inputs | Inputs the environment's alphabet does not contain |
| Each movie replays identically on two separately built environments | Nondeterministic environments |
| Each movie reaches the goal at its recorded frame | Times that the movie does not achieve |
| The best movie has no input after the goal | Padding that makes two movies with one outcome look different |
| The improvement equals the difference of the replayed times | Arithmetic that does not follow from the replays |
| The journal is intact, belongs to this claim and agrees with the replays | A journal that is damaged, truncated, from another experiment, or inconsistent with the claim |

A claim is **verified** only if every check passes. Any failure, or a claim with no checks
at all, is **refuted**. Evidence the verifier cannot process, such as a file that is missing,
malformed or built to exhaust a parser, is a failure like any other. There is no intermediate
status.

The journal check requires that the chain is intact and ends at the recorded head; that the
journal starts with this claim's specification, environment and reference and ends with its
outcome and totals; that it holds one well-formed row per candidate scored; that it records
the reference, and the best movie if it appears, at the times the verifier replayed; and that
the fastest candidate it records is exactly as fast as the best movie. `--movies-only` skips
this check for a claim that has no journal, and the verdict then says so.

## What a verdict means

A verified claim means exactly this: under the environment the claim names, the best movie,
identified by its SHA-256, reaches the goal after the stated number of frames; a second
replay agrees with the first at every frame; and the game's reference movie takes the stated
number of frames more.

It does not mean that the movie is optimal, that the environment models anything outside
itself faithfully, or that a different environment would behave the same way. A verified
movie may also be no faster than the reference; the verdict states the difference, whatever
its sign.

The journal check establishes agreement, not authorship. It does not rerun the search, so it
cannot tell an honest journal from a carefully fabricated one that tells the same story, and
it does not check the `history` field of the evidence record. The checks on the two movies do
not depend on the journal. [Experiments](experiments.md#the-journal) describes how to audit a
search record by rerunning it. For the
bundled game the first question can be answered separately, because `taslab optimum`
solves the game exactly.

## Negative controls

A verifier is useful only if it rejects false claims, so the test suite gives it false ones.
Starting from one honest claim, each test applies one tampering and requires a refutation:

- a frame removed from the best movie, without updating its hash;
- a completion time three frames better than the movie achieves;
- a movie that stops one frame short of the goal, with a correct hash and a matching claim;
- an improvement inflated by one frame;
- a slower reference substituted, with consistent hashes and times;
- a claim relabeled as coming from a different game;
- an input outside the alphabet;
- an extra input after the goal;
- a journal with one record renumbered, with its tail cut off, with its final record
  removed, or absent;
- a claim whose specification, budget, totals or stopping reason contradict its journal;
- a journal from another experiment, and re-chained journals in which every score is
  rewritten, a faster candidate is invented, or records follow the finish;
- claims that are missing, unparseable or missing a movie, and evidence built to crash the
  verifier: deeply nested JSON, records of the wrong shape, directories in place of files.

A further test builds a claim by hand around the exactly solved optimum, with no journal,
and requires it to be verified with `--movies-only`: the verifier judges claims, not the
search that made them.
The verifier is also checked to leave the evidence directory unmodified.

## Verifying a real game

The bundled verifier is sufficient for environments implemented as deterministic Python
code. Verifying a movie for a real console involves more than this release implements,
and the following should be treated as requirements on an adapter, not features of the
engine:

- the replay must start from power-on with no leftover save data, in a fresh emulator
  process, using the emulator's own movie playback;
- the inputs the emulator reports having applied must be read back and compared with the
  movie, since a playback that silently applies no input still produces a trace;
- the environment identity must pin the emulator build, its settings, and the hashes of the
  game image and firmware;
- the ending must be defined by game state that is observed, and the last input should be
  shown to be necessary;
- the replay should be repeated independently, with tooling written separately from the
  search.

The [case study](https://github.com/markandeyay/nsmbTAS) describes the verification carried
out for one game.
