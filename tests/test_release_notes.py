"""Tests for scripts/release_notes.py, which prints the notes of a release."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import pytest

from nerd_fonts import __version__

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "scripts/release_notes.py")
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)

CHANGELOG = """\
# Changelog

Intro text.

## [1.1.0] - 2026-12-01

### Added

- A new thing.

## [1.0.0] - 2026-11-28

First release.

### Fixed

- A bug.

[1.1.0]: https://example.com/releases/tag/v1.1.0
[1.0.0]: https://example.com/releases/tag/v1.0.0
"""


def test_extracts_a_section_up_to_the_next_heading():
    assert release_notes.release_notes(CHANGELOG, "1.1.0") == "### Added\n\n- A new thing.\n"


def test_the_last_section_stops_at_the_link_references():
    assert release_notes.release_notes(CHANGELOG, "1.0.0") == (
        "First release.\n\n### Fixed\n\n- A bug.\n"
    )


def test_unknown_versions_are_an_error():
    with pytest.raises(LookupError, match=r"no section for 9\.9\.9"):
        release_notes.release_notes(CHANGELOG, "9.9.9")


def test_main_prints_the_notes_and_accepts_a_v_prefix(monkeypatch, tmp_path, capsys):
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(CHANGELOG, encoding="utf-8")
    monkeypatch.setattr(release_notes, "CHANGELOG", changelog)

    assert release_notes.main(["v1.0.0"]) == 0
    assert capsys.readouterr().out.startswith("First release.\n")

    assert release_notes.main(["2.0.0"]) == 1
    assert "error: CHANGELOG.md has no section for 2.0.0" in capsys.readouterr().err


@pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(), reason="needs a git checkout"
)
def test_reads_a_git_ref(capsys):
    # 0.2.0 is in every commit's CHANGELOG from that release on.
    assert release_notes.main(["0.2.0", "--ref", "HEAD"]) == 0
    assert capsys.readouterr().out.startswith("First release of the rebuilt tool")


def test_the_current_version_has_release_notes():
    """Bumping the version without a CHANGELOG section fails here."""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert release_notes.release_notes(changelog, __version__).strip()
