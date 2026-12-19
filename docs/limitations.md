# Limitations

## Scope of this release

**No emulator adapter.** This public edition contains the engine's general machinery and a
synthetic game. The emulator integration used for the *New Super Mario Bros.* project is
specific to one game and is not published, and the code in this repository has been
exercised only on synthetic games.

**In-process scheduling only.** Workers are processes on one machine, alive for one
experiment. There is no durable job queue, no storage management and nothing that
coordinates work across machines.

**The journal is not authenticated.** The verifier checks that a journal agrees with the
claim and with its own replays. It does not rerun the search, so a fabricated journal that
tells a consistent story passes. Auditing a search record means rerunning its specification
and comparing the journal's final hash.

**Verification covers outcome, not path.** The verifier establishes when a movie finishes.
It does not check that the movie stays close to the reference where it was not meant to
differ, which matters in games where an unintended divergence can be mistaken for a gain.

## Properties of the search

**Local search only.** Every algorithm edits a movie that already works. None can find a
route that differs structurally from the reference.

**No algorithm is best in general.** The benchmark covers one synthetic game. On
`causeway/tour`, late acceptance finds the optimum in seven of ten seeds; on
`causeway/summit`, no bundled algorithm found it in ten seeds at the same budget.

**Budgets are nominal.** The budget counts cold-replay frames. It is a fair yardstick between
algorithms, but not a prediction of wall time, which depends on checkpoint reuse.

**Recovery cost grows with the search.** Resuming replays the algorithm's bookkeeping from
the start. That is cheap next to emulation but not free, and it is linear in the number of
candidates already scored.

## Assumptions the engine cannot enforce

**Determinism of the environment.** The checks in `taslab.replay` can find nondeterminism
but cannot rule it out. A verified claim is only as reliable as the adapter under it.

**Completeness of `identity()`.** If an adapter omits a setting that changes behavior, two
different environments will be treated as the same.

**Durability.** The journal is forced to disk at the start and end of an experiment, not after
every record. A power failure can lose recent scores; they are recomputed on resume.

## Security

`--plugin` imports and runs arbitrary Python. Load only modules you trust. The engine
itself opens no network connections and writes only to the output directory it is given and
to the file named by `bench --json`. See [SECURITY.md](../SECURITY.md).
