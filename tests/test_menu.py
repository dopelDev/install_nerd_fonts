"""Tests for the interactive menu (``nerd-fonts menu``)."""

from __future__ import annotations

from pathlib import Path

import pytest
from helpers import answer, run

from nerd_fonts import FetchError, cli


def test_walkthrough(env, monkeypatch, capsys):
    answer(
        monkeypatch,
        *["1"],  # preview
        *["2", "fira"],  # details
        *["3", "fira"],  # include
        *["4", "mono"],  # exclude
        *["5", "out"],  # destination
        *["6"],  # overwrite on
        *["7", "y"],  # download FiraCode
        *["8"],  # refresh
        *["9"],  # open the TUI
        *["x"],  # unknown option
        *["2", ""],  # empty detail query
        *["5", ""],  # keep the destination
        *["3", "zzz"],  # include nothing
        *["7"],  # nothing to download
        *["0"],  # quit
    )

    assert run("menu") == 0

    captured = capsys.readouterr()
    out = captured.out
    assert "Nerd Fonts CLI Menu" in out
    assert "Selected Fonts Preview" in out
    assert "Details for: fira" in out
    assert "Overwrite existing files: True" in out
    assert "Total: 1 | Visible: 1 | Selected: 1 | Include: fira | Exclude: mono" in out
    assert "Destination: out" in out
    assert "Downloaded or kept 1 files in out" in out
    assert "Refreshing Nerd Fonts list..." in out
    assert out.rstrip().endswith("Bye.")
    assert "warning: Unknown option." in captured.err
    assert "warning: No fonts matched the current filters." in captured.err
    assert env.downloads == [(["FiraCode"], Path("out"), True)]
    assert len(env.fetches) == 2
    assert env.tui == [
        {
            "destination": Path("out"),
            "include": "fira",
            "exclude": "mono",
            "overwrite": True,
            "url": env.fetches[0][0],
            "timeout": 30.0,
        }
    ]


def test_starts_with_the_given_options(env, monkeypatch, capsys):
    answer(monkeypatch, "0")
    assert run("menu", "--include=hack", "--destination=out", "--overwrite") == 0
    out = capsys.readouterr().out
    assert "Include: hack" in out
    assert "Destination: out" in out
    assert "Overwrite existing files: True" in out


def test_closing_stdin_leaves_the_menu(env, monkeypatch, capsys):
    answer(monkeypatch, "3")  # then stdin closes while asking for the include text
    assert run("menu") == 0
    assert "No more input: leaving the menu." in capsys.readouterr().out


def test_closing_stdin_at_the_confirmation(env, monkeypatch, capsys):
    answer(monkeypatch, "7")  # stdin closes at "Download 7 fonts?"
    assert run("menu") == 0
    captured = capsys.readouterr()
    assert "No answer to the confirmation" in captured.err
    assert "No more input: leaving the menu." in captured.out
    assert env.downloads == []


def test_errors_keep_the_menu_open(env, monkeypatch, capsys, tmp_path):
    blocker = tmp_path / "file.txt"
    blocker.write_text("")
    answer(monkeypatch, "5", str(blocker), "8", "0")
    original_error = FetchError("Could not fetch X.", hint="Try again.")

    calls = {"count": 0}
    real_fetch = cli.get_font_downloads

    def flaky_fetch(url, timeout):
        calls["count"] += 1
        if calls["count"] == 2:
            raise original_error
        return real_fetch(url=url, timeout=timeout)

    monkeypatch.setattr(cli, "get_font_downloads", flaky_fetch)

    assert run("menu") == 0
    captured = capsys.readouterr()
    assert "exists and is not a directory." in captured.err
    assert "error: Could not fetch X." in captured.err
    assert captured.out.rstrip().endswith("Bye.")


def test_initial_fetch_error_ends_the_command(env, capsys):
    env.fetch_error = FetchError("Could not fetch X.")
    assert run("menu") == 1
    assert "error: Could not fetch X." in capsys.readouterr().err


def test_rich_menu(env, monkeypatch, rich_output):
    answer(monkeypatch, "6", "0")
    assert run("menu") == 0
    out = rich_output.out()
    assert "Nerd Fonts CLI Menu" in out
    assert "Download current selection" in out
    assert "Overwrite existing files: yes" in out
    assert "Choose an option:" in out


@pytest.mark.parametrize("choice", ["1", "2"])
def test_preview_and_details_in_rich_mode(env, monkeypatch, rich_output, choice):
    answer(monkeypatch, choice, "hack", "0")
    assert run("menu") == 0
    assert "Hack" in rich_output.out()
