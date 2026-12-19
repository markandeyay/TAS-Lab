# Extending

The engine has two extension points, and each has a complete worked example in
[`examples/`](../examples) that the test suite runs.

## A game adapter

An environment implements two attributes and six methods:

```python
class Environment(Protocol):
    alphabet: tuple[int, ...]            # the button masks a movie may contain
    horizon: int                         # frames after which an unfinished run is abandoned

    def identity(self) -> Mapping[str, object]: ...
    def reset(self) -> None: ...         # return to the power-on state
    def step(self, buttons: int) -> bool: ...   # advance one frame; True once the goal is reached
    def save(self) -> object: ...        # an opaque snapshot
    def load(self, snapshot: object) -> None: ...
    def observe(self) -> Observation: ...
```

`observe` returns an `Observation` with four fields:

| Field | Purpose |
|---|---|
| `frame` | Frames since power-on |
| `progress` | An integer that grows toward the goal. Orders unfinished runs and breaks ties |
| `state` | A tuple of everything the adapter can read. Compared between replays to find divergence |
| `kind` | Optional coarse label of the state, used by `diverse_beam`. Built from numbers, strings, booleans and tuples, because it is journaled. Defaults to `()` |

A game is an environment registered under a name together with a reference movie.
[`examples/custom_game.py`](../examples/custom_game.py) is a full adapter for a toy game in
which a counter must reach a target by incrementing and doubling. It registers the game with
a reference movie and an exact optimum:

```python
register_game(Game(
    name="counter/45",
    summary="reach 45 by incrementing and doubling",
    make=partial(make, 45),
    reference=partial(reference, 45),
    optimum=partial(optimum, 45),
))
```

```console
$ python -m taslab --plugin examples.custom_game demo --game counter/45 --budget 20000 --out runs/counter
```

### Obligations

The engine assumes the following and will produce wrong results without them.

**`identity()` must name everything that determines behavior.** For an emulated game that
includes the emulator and its version, every setting that affects emulation, and hashes of
the game image and firmware. Two environments with equal identities must behave identically.
The value must be plain JSON (string keys, lists, numbers, strings, booleans, null); `run`
refuses anything else.

**`reset()` must reach the same state every time.** Leftover save files, real-time clocks and
uninitialized memory are the usual ways this fails.

**`save()` and `load()` must round-trip exactly.** If the emulator's save states are not
exact, pass `checkpoint_every=0` to `taslab.experiment.run` to disable checkpoint reuse and
replay every candidate from power-on. The command line has no option for this.

**`make` must be picklable** if you want parallel evaluation: a module-level function, or a
`functools.partial` of one.

Check a new adapter before searching with it:

```python
from taslab.games import get_game
from taslab.replay import check_determinism, check_snapshots

game = get_game("counter/45")
check_determinism(game.make, game.reference(), repeats=3)
check_snapshots(game.make, game.reference(), every=7)
```

### Adapting an emulator

No emulator adapter ships with this release. An adapter for one would typically run the
emulator as a child process, drive it through its scripting interface, and translate `step`,
`save`, `load` and `observe` into messages. The engine never needs a game image: that stays on
the machine of whoever runs the adapter.

## A search algorithm

An algorithm is a function:

```python
def algorithm(problem: Problem, rng: random.Random, **options) -> None: ...
```

It reads `problem.reference`, `problem.reference_score` and `problem.alphabet`, and calls
`problem.evaluate(batch)` with a list of candidate input tuples. The call returns one `Score`
per candidate, in order. Scores compare with `<`; lower is better. The problem remembers the
best candidate, so the algorithm returns nothing.

`evaluate` raises `SearchEnded` when the budget cannot cover the next new candidate or when
the algorithm has stopped proposing new ones. Let it propagate. An algorithm may also return
when it has nothing left to try.

Three rules keep an algorithm reproducible:

- draw randomness only from `rng`;
- do not read the clock, the environment or anything outside `problem`;
- iterate over ordered containers, never over sets of candidates, so that the order of
  proposals is fixed.

[`examples/custom_algorithm.py`](../examples/custom_algorithm.py) implements hill climbing
restarted from a perturbed copy of the best movie, in about forty lines, and registers it:

```console
$ python -m taslab --plugin examples.custom_algorithm run --game causeway/gates --algorithm restart_descent --budget 150000 --out runs/restart
$ python -m taslab --plugin examples.custom_algorithm verify runs/restart
```

Prefer large batches. `evaluate` is the unit of journaling and of parallel dispatch, so an
algorithm that proposes one candidate per call cannot use more than one worker.

Use `taslab bench` to compare a new algorithm with the bundled ones under an equal budget:

```console
$ python -m taslab --plugin examples.custom_algorithm bench --game causeway/gates --budget 100000 --seeds 3
```
