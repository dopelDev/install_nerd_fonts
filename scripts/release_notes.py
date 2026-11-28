#!/usr/bin/env python3
"""Print the CHANGELOG.md notes of one version, ready to paste into a release page.

    python scripts/release_notes.py 0.3.0                  # from the working tree
    python scripts/release_notes.py v0.3.0 --ref v0.3.0    # from a tag
    make release-notes V=0.3.0 | xclip -selection clipboard

The notes are the body of the ``## [X.Y.Z]`` section, without its heading and without the
link references at the end of the file. Exits with code 1 when the version has no section.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
LINK_REFERENCE = re.compile(r"^\[[^\]]+\]: \S")


def release_notes(changelog: str, version: str) -> str:
    """Body of the ``## [version]`` section of a Keep a Changelog file."""
    lines = changelog.splitlines()
    heading = re.compile(rf"^## \[{re.escape(version)}\](\s|$)")
    start = next((i for i, line in enumerate(lines) if heading.match(line)), None)
    if start is None:
        raise LookupError(f"CHANGELOG.md has no section for {version}")

    body: list[str] = []
    for line in lines[start + 1 :]:
        if line.startswith("## [") or LINK_REFERENCE.match(line):
            break
        body.append(line)
    return "\n".join(body).strip() + "\n"


def read_changelog(ref: str | None) -> str:
    if ref is None:
        return CHANGELOG.read_text(encoding="utf-8")
    result = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{ref}:CHANGELOG.md"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version", help="version, with or without the leading v")
    parser.add_argument("--ref", help="git ref to read CHANGELOG.md from (default: the file)")
    args = parser.parse_args(argv)

    try:
        notes = release_notes(read_changelog(args.ref), args.version.removeprefix("v"))
    except LookupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
