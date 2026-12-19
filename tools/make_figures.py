"""Draw every figure in docs/assets from the recorded measurements. Standard library only.

    python tools/make_figures.py            # rewrite the SVG files
    python tools/make_figures.py --check    # fail if a committed figure is out of date

Each figure is written twice, for light and dark backgrounds, from one description. The plots
read docs/assets/data/measurements.json, which tools/measure.py produces by running the engine.
docs/assets/social-preview.png is a 1280x640 raster of social-preview.svg, made with a browser.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"

THEMES = {
    "light": {"ink": "#1f2328", "muted": "#59636e", "faint": "#818b98", "rule": "#d1d9e0",
              "panel": "#f6f8fa", "accent": "#1757ac", "tint": "#e7f0fb", "ground": "#ffffff"},
    "dark": {"ink": "#f0f6fc", "muted": "#9198a1", "faint": "#6e7681", "rule": "#3d444d",
             "panel": "#151b23", "accent": "#519ced", "tint": "#132339", "ground": "#0d1117"},
}
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
WIDTH = 880


def n(value: float) -> str:
    """A coordinate with at most one decimal, so output is stable across platforms."""
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


class Figure:
    def __init__(self, height: int, theme: dict[str, str], title: str, width: int = WIDTH) -> None:
        self.t = theme
        self.width, self.height = width, height
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
            f'height="{height}" role="img" aria-label="{title}" font-family="{SANS}">',
            f"<title>{title}</title>",
        ]

    def add(self, markup: str) -> None:
        self.parts.append(markup)

    def text(self, x: float, y: float, content: str, *, size: int = 13, color: str = "ink",
             weight: int = 400, anchor: str = "start", mono: bool = False, spacing: float = 0) -> None:
        family = f' font-family="{MONO}"' if mono else ""
        track = f' letter-spacing="{n(spacing)}"' if spacing else ""
        self.add(f'<text x="{n(x)}" y="{n(y)}" font-size="{size}" font-weight="{weight}" fill="{self.t[color]}" '
                 f'text-anchor="{anchor}"{family}{track}>{content}</text>')

    def line(self, x1: float, y1: float, x2: float, y2: float, *, color: str = "rule", width: float = 1,
             dash: str = "", cap: str = "butt") -> None:
        dashed = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<line x1="{n(x1)}" y1="{n(y1)}" x2="{n(x2)}" y2="{n(y2)}" stroke="{self.t[color]}" '
                 f'stroke-width="{n(width)}" stroke-linecap="{cap}"{dashed}/>')

    def rect(self, x: float, y: float, w: float, h: float, *, fill: str = "none", stroke: str = "none",
             width: float = 1, radius: float = 0, dash: str = "") -> None:
        paint = self.t.get(fill, fill)
        edge = self.t.get(stroke, stroke)
        dashed = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" rx="{n(radius)}" fill="{paint}" '
                 f'stroke="{edge}" stroke-width="{n(width)}"{dashed}/>')

    def path(self, points: list[tuple[float, float]], *, color: str, width: float) -> None:
        d = "M" + " L".join(f"{n(x)} {n(y)}" for x, y in points)
        self.add(f'<path d="{d}" fill="none" stroke="{self.t[color]}" stroke-width="{n(width)}" '
                 f'stroke-linejoin="round" stroke-linecap="round"/>')

    def dot(self, x: float, y: float, r: float, *, color: str, ring: bool = True) -> None:
        edge = f' stroke="{self.t["ground"]}" stroke-width="1.5"' if ring else ""
        self.add(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{self.t[color]}"{edge}/>')

    def arrow(self, points: list[tuple[float, float]], *, color: str = "muted") -> None:
        """A polyline ending in an arrowhead that points along its last segment."""
        (x1, y1), (x2, y2) = points[-2], points[-1]
        angle = math.atan2(y2 - y1, x2 - x1)
        tip = [(x2 - 7 * math.cos(angle - a), y2 - 7 * math.sin(angle - a)) for a in (0.42, -0.42)]
        self.path(points, color=color, width=1.2)
        self.add(f'<path d="M{n(tip[0][0])} {n(tip[0][1])} L{n(x2)} {n(y2)} L{n(tip[1][0])} {n(tip[1][1])}" '
                 f'fill="none" stroke="{self.t[color]}" stroke-width="1.2" stroke-linecap="round" '
                 f'stroke-linejoin="round"/>')

    def svg(self) -> str:
        return "\n".join(self.parts + ["</svg>"]) + "\n"


def mark(fig: Figure, x: float, y: float, scale: float = 1.0) -> None:
    """The TAS Lab symbol: a reference run and a shorter one, from a shared start."""
    s = scale
    fig.rect(x, y, 3 * s, 30 * s, fill="ink")
    fig.rect(x + 7 * s, y + 3 * s, 40 * s, 9 * s, fill="faint")
    fig.rect(x + 7 * s, y + 18 * s, 27 * s, 9 * s, fill="accent")


# -- header and social preview ------------------------------------------------

def header(theme: dict[str, str]) -> str:
    fig = Figure(96, theme, "TAS Lab")
    mark(fig, 0, 25, 1.2)
    fig.text(72, 58, "TAS Lab", size=42, weight=600, spacing=-0.8)
    fig.line(0, 95.5, WIDTH, 95.5)
    return fig.svg()


def social(theme: dict[str, str]) -> str:
    fig = Figure(640, theme, "TAS Lab", width=1280)
    fig.rect(0, 0, 1280, 640, fill="ground")
    mark(fig, 120, 208, 3.2)
    fig.text(312, 290, "TAS Lab", size=104, weight=600, spacing=-2)
    fig.text(124, 404, "A research engine for finding, measuring and verifying improvements", size=32, color="muted")
    fig.text(124, 450, "to tool-assisted speedruns through deterministic experimentation.", size=32, color="muted")
    fig.line(124, 520, 1156, 520)
    fig.text(124, 566, "github.com/markandeyay/TAS-Lab", size=26, color="faint", mono=True)
    return fig.svg()


# -- diagrams -----------------------------------------------------------------

def box(fig: Figure, x: float, y: float, w: float, h: float, title: str, lines: list[str], *,
        accent: bool = False, dashed: bool = False) -> None:
    fig.rect(x, y, w, h, fill="tint" if accent else "panel", stroke="accent" if accent else "rule",
             width=1.5 if accent else 1, radius=3, dash="4 3" if dashed else "")
    fig.text(x + 14, y + 23, title, size=14, weight=600)
    for index, content in enumerate(lines):
        fig.text(x + 14, y + 42 + 16 * index, content, size=12, color="muted")


def architecture(theme: dict[str, str]) -> str:
    fig = Figure(486, theme, "TAS Lab architecture: search, evaluation and evidence")
    left, right, w, h = 0, 606, 250, 62
    rows = [34, 124, 214, 304, 394]

    fig.text(left, 20, "SEARCH AND EVALUATION", size=11, color="faint", weight=600, spacing=1.2)
    fig.text(right, 200, "EVIDENCE", size=11, color="faint", weight=600, spacing=1.2)

    box(fig, left, rows[0], w, h, "Specification", ["game · algorithm · seed · budget"])
    box(fig, left, rows[1], w, h, "Search algorithm", ["proposes candidate movies"], accent=True)
    box(fig, left, rows[2], w, h, "Problem", ["meters the budget, keeps the best"])
    box(fig, left, rows[3], w, h, "Evaluator", ["replays with checkpoints and workers"])
    box(fig, left, rows[4], w, h, "Environment", ["reset · step · save · load · observe"], accent=True)

    box(fig, right, rows[2], w, h, "Evidence record", ["claim, reference movie, best movie"])
    box(fig, right, rows[3], w, h, "Journal", ["append-only, hash-chained scores"])
    box(fig, right, rows[4], w, h, "Verifier", ["replays independently, trusts nothing"])

    center = left + w / 2
    fig.arrow([(center, rows[0] + h), (center, rows[1])])
    fig.arrow([(center - 40, rows[1] + h), (center - 40, rows[2])])
    fig.arrow([(center + 40, rows[2]), (center + 40, rows[1] + h)])
    fig.text(center - 50, rows[1] + h + 18, "candidates", size=11, color="faint", anchor="end")
    fig.text(center + 50, rows[1] + h + 18, "scores", size=11, color="faint")
    fig.arrow([(center, rows[2] + h), (center, rows[3])])
    fig.arrow([(center, rows[3] + h), (center, rows[4])])

    mid = (left + w + right) / 2
    fig.arrow([(left + w, rows[2] + h / 2), (right, rows[2] + h / 2)])
    fig.text(mid, rows[2] + h / 2 - 8, "best movie and history", size=11, color="faint", anchor="middle")
    fig.arrow([(left + w, rows[3] + h / 2), (right, rows[3] + h / 2)])
    fig.text(mid, rows[3] + h / 2 - 8, "every score, as it is obtained", size=11, color="faint", anchor="middle")
    fig.arrow([(right, rows[4] + h / 2), (left + w, rows[4] + h / 2)])
    fig.text(mid, rows[4] + h / 2 - 8, "replays both movies from power-on", size=11, color="faint", anchor="middle")
    fig.arrow([(right + w / 2, rows[3] + h), (right + w / 2, rows[4])])
    edge = right + w + 22
    fig.arrow([(right + w, rows[2] + h / 2), (edge, rows[2] + h / 2), (edge, rows[4] + h / 2), (right + w, rows[4] + h / 2)])

    fig.rect(right, rows[0] + 6, 14, 14, fill="tint", stroke="accent", width=1.5, radius=2)
    fig.text(right + 24, rows[0] + 18, "Extension point: register your own", size=12, color="muted")
    fig.text(right, rows[0] + 44, "An environment adapts an emulator or game.", size=12, color="muted")
    fig.text(right, rows[0] + 62, "An algorithm is one function over a Problem.", size=12, color="muted")
    return fig.svg()


def workflow(theme: dict[str, str]) -> str:
    fig = Figure(218, theme, "From a reference movie to a verified improvement")
    stages = [
        ("Reference", ["A movie that already", "reaches the goal."]),
        ("Search", ["Propose edits, replay,", "score. Seeded, metered,", "resumable."]),
        ("Claim", ["Best movie, its hash,", "its time and the", "journal head."]),
        ("Verification", ["A fresh process replays", "both movies from", "power-on, twice."]),
        ("Verdict", ["Verified only if every", "check passes.", "Otherwise refuted."]),
    ]
    w, gap, top, h = 160, 20, 44, 116
    for index, (title, lines) in enumerate(stages):
        x = index * (w + gap)
        last = index == len(stages) - 1
        fig.rect(x, top, w, h, fill="tint" if last else "panel", stroke="accent" if last else "rule",
                 width=1.5 if last else 1, radius=3)
        fig.text(x + 14, top + 24, f"{index + 1}", size=12, color="faint", mono=True)
        fig.text(x + 30, top + 24, title, size=14, weight=600)
        for row, content in enumerate(lines):
            fig.text(x + 14, top + 50 + 17 * row, content, size=12, color="muted")
        if not last:
            fig.arrow([(x + w + 2, top + h / 2), (x + w + gap - 2, top + h / 2)])
    fig.text(0, 20, "OPTIMIZATION", size=11, color="faint", weight=600, spacing=1.2)
    fig.line(0, 28, 3 * w + 2 * gap, 28)
    fig.text(3 * (w + gap), 20, "INDEPENDENT VERIFICATION", size=11, color="faint", weight=600, spacing=1.2)
    fig.line(3 * (w + gap), 28, WIDTH, 28)
    fig.text(0, 196, "The outcome of steps 1 to 3 is a function of the specification alone; "
                     "steps 4 and 5 recompute it without trusting them.", size=12, color="muted")
    return fig.svg()


# -- plots --------------------------------------------------------------------

LABELS = {"scan": "scan", "hill_climb": "hill climb", "diverse_beam": "diverse beam",
          "late_acceptance": "late acceptance"}


def experiment(theme: dict[str, str], data: dict) -> str:
    fig = Figure(404, theme, "Best completion time found by each search algorithm on the tour course")
    reference, optimum, budget = data["reference_frames"], data["optimum_frames"], data["budget"]
    top, bottom = 58, 344
    x0, x1 = 52, 520                      # convergence panel
    lo, hi = 70, 114

    def y(frames: float) -> float:
        return bottom - (frames - lo) / (hi - lo) * (bottom - top)

    def x(spent: float) -> float:
        return x0 + (math.log10(spent) - 2) / (math.log10(budget) - 2) * (x1 - x0)

    fig.text(x0, 22, "Best completion time against replay frames spent", size=13, weight=600)
    fig.text(x0, 40, "one run per algorithm, seed 0", size=12, color="muted")
    for frames in (80, 90, 100, 110):
        fig.line(x0, y(frames), x1, y(frames))
        fig.text(x0 - 8, y(frames) + 4, str(frames), size=11, color="muted", anchor="end")
    for power in range(2, 7):
        fig.text(x(10 ** power), bottom + 18, f"10{'²³⁴⁵⁶'[power - 2]}", size=11, color="muted", anchor="middle")
        fig.line(x(10 ** power), bottom, x(10 ** power), bottom + 4, color="faint")
    fig.line(x0, bottom, x1, bottom, color="faint")
    fig.text((x0 + x1) / 2, bottom + 40, "replay frames spent (log scale)", size=11, color="muted", anchor="middle")
    fig.text(x0 - 8, top - 8, "frames", size=11, color="muted", anchor="end")

    fig.line(x0, y(optimum), x1, y(optimum), color="muted", width=1.5, dash="6 4")
    fig.text(x0 + 6, y(optimum) + 15, f"proven optimum, {optimum} frames", size=11, color="muted")

    ends = {}
    seed0 = {row["algorithm"]: row for row in data["runs"] if row["seed"] == 0}
    for name in ("scan", "hill_climb", "diverse_beam", "late_acceptance"):
        history = seed0[name]["history"]
        points, previous = [], history[0][1]
        for spent, best in history:
            points += [(x(spent), y(previous)), (x(spent), y(best))]
            previous = best
        points.append((x(budget), y(previous)))
        hero = name == "late_acceptance"
        fig.path(points, color="accent" if hero else "faint", width=2.2 if hero else 1.6)
        ends[name] = previous
    fig.text(x0 + 6, y(reference) + 16, f"reference, {reference} frames", size=11, color="muted")
    for name, best in ends.items():
        hero = name == "late_acceptance"
        fig.dot(x(budget), y(best), 4 if hero else 3.2, color="accent" if hero else "faint")
        fig.text(x(budget) + 10, y(best) + 4, f"{LABELS[name]}  {best}", size=12,
                 weight=600 if hero else 400, color="ink" if hero else "muted")

    # Final results over all seeds, one column per algorithm.
    p0, p1 = 668, WIDTH - 8
    fig.text(p0 - 14, 22, f"Final result over {data['seeds']} seeds", size=13, weight=600)
    fig.text(p0 - 14, 40, "one dot per run, same budget", size=12, color="muted")
    for frames in (80, 90, 100, 110):
        fig.line(p0 - 14, y(frames), p1, y(frames))
    fig.line(p0 - 14, y(optimum), p1, y(optimum), color="muted", width=1.5, dash="6 4")
    fig.line(p0 - 14, bottom, p1, bottom, color="faint")
    names = ("scan", "hill_climb", "diverse_beam", "late_acceptance")
    step = (p1 - p0) / len(names)
    for column, name in enumerate(names):
        cx = p0 + step * (column + 0.5) - 7
        results = sorted(row["best"] for row in data["runs"] if row["algorithm"] == name)
        hero = name == "late_acceptance"
        for value in sorted(set(results)):
            count = results.count(value)
            # Equal results sit side by side in rows of five, growing upward.
            for index in range(count):
                row_index, col_index = divmod(index, 5)
                in_row = min(5, count - 5 * row_index)
                fig.dot(cx + (col_index - (in_row - 1) / 2) * 8, y(value) - row_index * 8, 3.2,
                        color="accent" if hero else "faint")
        first, _, second = LABELS[name].partition(" ")
        fig.text(cx, bottom + 18, first, size=11, color="ink" if hero else "muted", anchor="middle",
                 weight=600 if hero else 400)
        if second:
            fig.text(cx, bottom + 32, second, size=11, color="ink" if hero else "muted", anchor="middle",
                     weight=600 if hero else 400)
    return fig.svg()


def spacetime(theme: dict[str, str], data: dict) -> str:
    fig = Figure(430, theme, "Position against time for the reference movie and the best movie found")
    course, demo = data["course"], data["demo"]
    reference, best = demo["reference_cells"], demo["best_cells"]
    top, bottom, x0, x1 = 66, 372, 52, 730
    frames, length = 112, course["length"]

    def x(frame: float) -> float:
        return x0 + frame / frames * (x1 - x0)

    def y(cell: float) -> float:
        return bottom - min(cell, length) / length * (bottom - top)

    fig.text(x0, 22, "Where each movie is at every frame", size=13, weight=600)
    fig.text(x0, 40, "the reference and the best movie found by the demonstration run", size=12, color="muted")

    for frame in range(0, frames + 1, 20):
        fig.line(x(frame), bottom, x(frame), bottom + 4, color="faint")
        fig.text(x(frame), bottom + 18, str(frame), size=11, color="muted", anchor="middle")
    fig.line(x0, bottom, x1, bottom, color="faint")
    fig.text((x0 + x1) / 2, bottom + 40, "frame", size=11, color="muted", anchor="middle")
    for cell in (0, 60, 120, 180):
        fig.text(x0 - 8, y(cell) + 4, str(cell), size=11, color="muted", anchor="end")
    fig.text(x0 - 8, y(length) + 4, str(length), size=11, color="muted", anchor="end")
    fig.text(x0 - 8, top - 12, "cell", size=11, color="muted", anchor="end")
    fig.line(x0, y(length), x1, y(length))
    fig.text(x1 + 10, y(length) + 4, "goal", size=11, color="muted")

    # A gate is a row in this picture: passable only where its open intervals are drawn.
    for cell, period, opened in course["gates"]:
        fig.line(x0, y(cell), x1, y(cell))
        for start in range(0, frames, period):
            fig.line(x(start), y(cell), x(min(start + opened, frames)), y(cell), color="muted", width=3)
        fig.text(x1 + 10, y(cell) + 4, f"gate, open {opened} in {period}", size=11, color="muted")
    pad = course["pads"][0]

    fig.path([(x(frame), y(cell)) for frame, cell in enumerate(reference)], color="faint", width=1.6)
    fig.path([(x(frame), y(cell)) for frame, cell in enumerate(best)], color="accent", width=2.2)
    end_reference, end_best = len(reference) - 1, len(best) - 1
    fig.dot(x(end_reference), y(length), 3.2, color="faint")
    fig.dot(x(end_best), y(length), 4, color="accent")
    fig.text(x(end_reference), y(length) - 12, f"reference  {end_reference}", size=12, color="muted", anchor="middle")
    fig.text(x(end_best), y(length) - 12, f"best  {end_best}", size=12, weight=600, anchor="middle")

    # The stretch where the best movie stands on the pad.
    waits = [frame for frame, cell in enumerate(best) if cell == pad]
    if len(waits) > 1:
        fig.text(x(waits[0]) - 10, y(pad) - 30, "waits for the gate on the boost pad,", size=11, color="muted",
                 anchor="end")
        fig.text(x(waits[0]) - 10, y(pad) - 16, "then runs at the higher speed", size=11, color="muted",
                 anchor="end")
    return fig.svg()


def build() -> dict[str, str]:
    data = json.loads((ASSETS / "data" / "measurements.json").read_text(encoding="utf-8"))
    files = {}
    for name, theme in THEMES.items():
        files[f"header-{name}.svg"] = header(theme)
        files[f"architecture-{name}.svg"] = architecture(theme)
        files[f"workflow-{name}.svg"] = workflow(theme)
        files[f"experiment-{name}.svg"] = experiment(theme, data)
        files[f"spacetime-{name}.svg"] = spacetime(theme, data)
    files["social-preview.svg"] = social(THEMES["light"])
    return files


def main() -> int:
    files = build()
    if "--check" in sys.argv:
        stale = [name for name, text in files.items()
                 if not (ASSETS / name).exists() or (ASSETS / name).read_text(encoding="utf-8") != text]
        if stale:
            print("out of date: " + ", ".join(stale) + "; run tools/make_figures.py", file=sys.stderr)
            return 1
        print(f"{len(files)} figures are up to date")
        return 0
    for name, text in files.items():
        (ASSETS / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(files)} figures to {ASSETS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
