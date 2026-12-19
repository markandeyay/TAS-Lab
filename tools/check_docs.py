"""Check the documentation: links, images, anchors and the commands it shows.

    python tools/check_docs.py              # links, anchors, and every `$ taslab ...` command
    python tools/check_docs.py --no-run     # links and anchors only
    python tools/check_docs.py --external   # also request every http(s) link

A command is run when it appears after `$ ` in a fenced `console` block and invokes
`taslab` or `python -m taslab`. It must exit with status 0.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)|(?:src|srcset|href)=\"([^\"]+)\"")
FENCE = re.compile(r"^```(\w*)\s*$")


def slug(heading: str) -> str:
    """GitHub's anchor for a heading."""
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def parse(path: Path) -> tuple[list[str], set[str], list[str]]:
    """Link targets, heading anchors and runnable commands of one Markdown file."""
    targets, anchors, commands = [], set(), []
    fence = None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = FENCE.match(line)
        if match:
            fence = None if fence is not None else match[1]
            continue
        if fence is None:
            if line.startswith("#"):
                anchors.add(slug(line.lstrip("#")))
            targets += [a or b for a, b in LINK.findall(line)]
        elif fence == "console" and line.startswith("$ "):
            command = line[2:].strip()
            if command.startswith("taslab "):
                command = "python -m " + command
            if command.startswith("python -m taslab"):
                commands.append(command)
    return targets, anchors, commands


def main() -> int:
    files = sorted(p for p in ROOT.rglob("*.md") if ".git" not in p.parts and "runs" not in p.parts)
    parsed = {path: parse(path) for path in files}
    problems, external = [], set()
    for path, (targets, anchors, _) in parsed.items():
        for target in targets:
            if target.startswith(("http://", "https://")):
                external.add(target)
                continue
            if target.startswith("mailto:"):
                continue
            file_part, _, anchor = target.partition("#")
            resolved = (path.parent / file_part).resolve() if file_part else path
            if not resolved.exists():
                problems.append(f"{path.relative_to(ROOT)}: missing {target}")
            elif anchor and resolved.suffix == ".md" and anchor not in parsed.get(resolved, ([], set(), []))[1]:
                problems.append(f"{path.relative_to(ROOT)}: no heading for {target}")

    ran = 0
    if "--no-run" not in sys.argv:
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "src"), str(ROOT)]))
        for path, (_, _, commands) in parsed.items():
            for command in commands:
                argv = [sys.executable, *command.split()[1:]]
                done = subprocess.run(argv, cwd=ROOT, env=env, capture_output=True, text=True)
                ran += 1
                if done.returncode != 0:
                    problems.append(f"{path.relative_to(ROOT)}: `{command}` exited {done.returncode}\n"
                                    f"{done.stdout[-400:]}{done.stderr[-400:]}")

    if "--external" in sys.argv:
        for url in sorted(external):
            request = urllib.request.Request(url, headers={"User-Agent": "taslab-docs-check"})
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    if response.status >= 400:
                        problems.append(f"{url}: HTTP {response.status}")
            except Exception as error:      # any failure to fetch is a finding, whatever its type
                problems.append(f"{url}: {error}")

    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"{len(files)} files, {sum(len(p[0]) for p in parsed.values())} links, {ran} commands run, "
          f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
