"""Run the measurements behind the figures and write them to docs/assets/data/measurements.json.

Everything here is deterministic, so the file can be regenerated and compared byte for byte:

    python tools/measure.py            # rewrite the measurements
    python tools/measure.py --check    # fail if the committed file is out of date
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from taslab import bench, evidence, experiment  # noqa: E402
from taslab.games import causeway, get_game  # noqa: E402
from taslab.movie import Movie  # noqa: E402

GAME, COURSE = "causeway/tour", causeway.COURSES["tour"]
BUDGET, SEEDS = 2_000_000, 10
OUTPUT = ROOT / "docs" / "assets" / "data" / "measurements.json"


def trajectory(inputs: tuple[int, ...]) -> list[int]:
    """The player's cell after each frame, starting with cell 0 at frame 0."""
    state, cells = COURSE.start(), [0]
    for buttons in inputs:
        state = COURSE.step(state, buttons)
        cells.append(state[0])
    return cells


def measure() -> dict:
    game = get_game(GAME)
    with tempfile.TemporaryDirectory() as directory:
        result = experiment.run(experiment.Spec(GAME, "late_acceptance", BUDGET, seed=0), directory)
        best = Movie.decode((Path(directory) / evidence.BEST).read_bytes())
    rows = bench.compare(GAME, BUDGET, range(SEEDS))
    return {
        "game": GAME, "budget": BUDGET, "seeds": SEEDS,
        "reference_frames": result["reference"]["frames"], "optimum_frames": game.optimum(),
        "course": {
            "length": COURSE.length, "walls": sorted(COURSE.walls), "pads": sorted(COURSE.pads),
            "ceilings": [list(r) for r in COURSE.ceilings], "gates": [list(g) for g in COURSE.gates],
        },
        "demo": {
            "spec_sha256": result["spec_sha256"], "best_sha256": result["best"]["sha256"],
            "best_frames": result["best"]["frames"], "history": result["history"],
            "reference_cells": trajectory(game.reference().inputs), "best_cells": trajectory(best.inputs),
        },
        "runs": [{k: row[k] for k in ("algorithm", "seed", "best", "spent", "evaluations", "history")}
                 for row in rows],
    }


def main() -> int:
    text = json.dumps(measure(), indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date; run tools/measure.py", file=sys.stderr)
            return 1
        print("measurements are up to date")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
