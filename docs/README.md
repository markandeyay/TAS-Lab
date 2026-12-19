# Documentation

Start with [Getting started](getting-started.md) to install and run the engine, then read
[Concepts](concepts.md) for the problem it solves and the assumptions it makes.

| Document | Contents |
|---|---|
| [Getting started](getting-started.md) | Installation, supported platforms, every command, troubleshooting |
| [Concepts](concepts.md) | Movies, environments, the objective, budgets, notation |
| [Search](search.md) | Edit operators, the four bundled algorithms, benchmark results |
| [Experiments](experiments.md) | Specifications, the journal, crash recovery, reproducibility |
| [Verification](verification.md) | The checks, the meaning of a verdict, the negative controls |
| [Extending](extending.md) | Writing an environment adapter or a search algorithm |
| [Architecture](architecture.md) | The modules and how they depend on each other |
| [Limitations](limitations.md) | What the release does not do |

The figures in [`assets/`](assets) are generated. `tools/measure.py` runs the engine and records
the measurements; `tools/make_figures.py` draws the figures from them. Both are deterministic
and both are checked in continuous integration.
