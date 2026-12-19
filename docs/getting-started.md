# Getting started

## Requirements

Python 3.10 or later. The engine uses only the standard library. Continuous integration runs
the tests on Linux, macOS and Windows with CPython 3.10 and 3.14, and on Linux with 3.11
through 3.13.

## Installation

```console
$ git clone https://github.com/markandeyay/TAS-Lab.git
$ cd TAS-Lab
$ python -m pip install -e .
```

This installs the `taslab` command. The package is not published on a package index; install
it from a clone. To use it without installing, set the environment variable `PYTHONPATH` to
`src` (`export PYTHONPATH=src` in a POSIX shell, `$env:PYTHONPATH = "src"` in PowerShell) and
run `python -m taslab` in place of `taslab`.

## The demonstration

```console
$ taslab demo
```

The bundled synthetic game is called Causeway. Each of its courses is registered as a game
of its own, named `causeway/<course>`. The demonstration runs four steps on `causeway/tour`:

1. It replays the reference movie from power-on: 109 frames.
2. It searches for a faster movie with late-acceptance hill climbing under a budget of two
   million replay frames, and prints each improvement as it was found.
3. It starts a second Python process that verifies the result from the files alone, sharing
   no memory with the search.
4. It solves the game exactly and reports how far the result is from optimal.

It writes five files to `runs/demo`:

| File | Contents |
|---|---|
| `result.json` | The evidence record: specification, environment identity, both movies' hashes and times, the improvement history |
| `reference.movie`, `best.movie` | The two movies, in the canonical text format |
| `journal.jsonl` | Every score the search obtained, as a hash-chained log |
| `stats.json` | Wall time and emulation counts. These vary between runs; nothing else does |

## Running experiments

```console
$ taslab run --game causeway/gates --algorithm hill_climb --budget 200000 --out runs/gates
$ taslab verify runs/gates
$ taslab replay runs/gates/best.movie --game causeway/gates
```

`run` executes one experiment, or resumes it if the directory already holds its journal.
`verify` exits with status 0 when the claim is verified and 1 when it is refuted, which
includes evidence it cannot read. With `--movies-only` it checks the two movies and their
times without requiring a journal, and says so in its verdict. `replay` plays one movie from
power-on and prints the SHA-256 of the movie and of its state trace. Every command exits with
status 2 on a usage error, such as an unknown game, a corrupt journal passed to `run`, or an
output directory that another process is writing.

| Option | Meaning | Default |
|---|---|---|
| `--game` | A registered game; `taslab games` lists them | `causeway/tour` |
| `--algorithm` | `scan`, `hill_climb`, `late_acceptance` or `diverse_beam` | `late_acceptance` |
| `--budget` | Replay frames the search may spend; see [Budgets](concepts.md#budgets) | 2,000,000 |
| `--seed` | Seed for the algorithm's random draws | 0 |
| `--workers` | Worker processes. Changes speed, not results | 1 |
| `--out` | Directory for the journal and evidence | `runs/experiment` |

## Comparing algorithms

```console
$ taslab bench --game causeway/gates --budget 100000 --seeds 3
$ taslab optimum --game causeway/gates
```

`bench` runs every algorithm from the same reference with the same budget over several seeds
and prints the best, median and worst completion time. Its options are `--game`, `--budget`
(default 500,000), `--seeds` (default 5), `--algorithm` to limit the comparison (repeatable)
and `--json FILE` to write every row. Benchmark searches are held in memory: they write no
journal and are not verified. `optimum` prints the exact optimum of a game that provides a
solver. [Search](search.md) discusses the results.

## Loading your own code

`--plugin MODULE` imports a module before the command runs, so that it can register games
and algorithms. The repository's examples are loaded this way:

```console
$ python -m taslab --plugin examples.custom_game demo --game counter/45 --budget 20000 --out runs/counter
```

The module is looked up in the current directory and then on the Python path. `--plugin`
comes before the command name, and every later command on the same evidence, such as
`verify`, needs the same option. See [Extending](extending.md).

## Running the tests

```console
$ python -m unittest discover -s tests
```

The suite needs no test runner beyond the standard library and takes about a minute.

## Troubleshooting

**`taslab: command not found`.** The script directory of your Python installation is not on
`PATH`. Use `python -m taslab` instead, which is equivalent.

**`error: ... holds the journal of a different experiment`.** A directory belongs to one
specification. Pass a different `--out`, or delete the directory to start again.

**`FAIL  claim is readable and names a known game`** when verifying an experiment on a plugin
game. The verifier must be able to build the environment, so pass the same `--plugin` option
to `verify`.

**An `error:` line from your own plugin.** The command line reports errors in one line. Set
the environment variable `TASLAB_TRACEBACK=1` to see the full traceback instead.

**`error: cannot import plugin`.** The module named by `--plugin` was not found. Run the
command from the directory that contains it, or add that directory to `PYTHONPATH`.

**`error: the journal is open in another process`.** Two runs were pointed at one output
directory. Each directory holds one experiment and has one writer at a time.

**The pinned results in `tests/test_experiment.py` fail.** Results are a function of the
specification and are expected to be identical on every supported platform. A mismatch is a
reproducibility bug; please report it with your Python version and platform.

**A parallel run is slower than a serial one.** The bundled game steps in a few
microseconds, so process communication dominates. Workers pay off when a frame is expensive
to emulate.
