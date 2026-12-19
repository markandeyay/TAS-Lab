# Contributing

Bug reports and proposals are welcome as GitHub issues. Pull requests are welcome for fixes,
new environments, new search algorithms and documentation.

No license has been chosen for this repository yet. External code contributions will be
merged once one is in place; until then, please open an issue to discuss a change before
investing time in it.

## Development setup

```console
$ git clone https://github.com/markandeyay/TAS-Lab.git
$ cd TAS-Lab
$ python -m pip install -e .
$ python -m unittest discover -s tests
```

There are no development dependencies. The tests use `unittest`.

## Before opening a pull request

Run the same checks as continuous integration:

```console
$ python -m unittest discover -s tests
$ python tools/check_docs.py
$ python tools/measure.py --check
$ python tools/make_figures.py --check
```

If you changed anything that affects search results, also run `python tools/measure.py`
and `python tools/make_figures.py`, and commit the regenerated files. Say so in the pull
request: a change to pinned results needs an explanation.

## What a change needs

**A test that fails without it.** For a bug fix, the test reproduces the bug. For a check
that is supposed to reject something, the test shows it being rejected.

**No new sources of nondeterminism.** Algorithms draw randomness only from the generator they
are given. Nothing that reaches the evidence record may depend on the clock, on iteration
order of unordered containers, or on the machine.

**No dependencies** without discussion. The engine runs on the standard library.

**No game data.** Do not add game images, firmware, save states or input files recorded for
commercial games, and do not add tests that need them. Examples and fixtures must be
synthetic.

## Style

Type annotations on public functions. Docstrings that state what a function guarantees.
Comments only where the reason for the code is not evident from the code. Otherwise, follow
the code around your change.
