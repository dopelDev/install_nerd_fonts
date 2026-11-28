"""Tests for the Fire command line interface in install_nerd_fonts.py."""

from __future__ import annotations

from pathlib import Path

import fire
import pytest

import install_nerd_fonts
import nerd_fonts_tui
from install_nerd_fonts import NerdFontsCli, confirm


@pytest.fixture
def cli_env(monkeypatch, sample_fonts):
    """Replace network access with the sample fonts and record downloads."""
    state = {"fetches": 0, "fonts": list(sample_fonts), "downloads": [], "tui": []}

    def fake_get_font_downloads():
        state["fetches"] += 1
        return list(state["fonts"])

    def fake_download_fonts(fonts, destination, overwrite=False):
        state["downloads"].append(([font.name for font in fonts], destination, overwrite))
        return [Path(destination) / font.filename for font in fonts]

    def fake_run_tui(**kwargs):
        state["tui"].append(kwargs)

    monkeypatch.setattr(install_nerd_fonts, "get_font_downloads", fake_get_font_downloads)
    monkeypatch.setattr(install_nerd_fonts, "download_fonts", fake_download_fonts)
    monkeypatch.setattr(nerd_fonts_tui, "run_tui", fake_run_tui)
    return state


def run_cli(*argv: str):
    return fire.Fire(NerdFontsCli, command=list(argv), name="install_nerd_fonts")


def answer(monkeypatch, *replies: str) -> None:
    """Feed ``input()`` with the given replies, in order."""
    pending = iter(replies)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(pending))


class TestList:
    def test_lists_every_font(self, cli_env, capsys):
        run_cli("list")
        out = capsys.readouterr().out
        assert "Nerd Fonts" in out
        assert "  1. FiraCode" in out
        assert "file: FiraCode.zip" in out
        assert "7 fonts matched." in out

    def test_names_only(self, cli_env, capsys):
        run_cli("list", "--include=fira", "--names-only")
        out = capsys.readouterr().out
        assert "FiraCode\nFiraMono\n" in out
        assert "file:" not in out

    def test_limit_hides_the_rest(self, cli_env, capsys):
        run_cli("list", "--limit=2")
        assert "... 5 more fonts hidden by limit." in capsys.readouterr().out

    def test_include_and_exclude(self, cli_env, capsys):
        run_cli("list", "--include=fira", "--exclude=mono")
        out = capsys.readouterr().out
        assert "FiraCode" in out
        assert "FiraMono" not in out
        assert "1 fonts matched." in out

    @pytest.mark.xfail(strict=True, raises=TypeError, reason="Fire turns --include=123 into int")
    def test_numeric_include_is_treated_as_text(self, cli_env):
        run_cli("list", "--include=123")

    @pytest.mark.xfail(strict=True, raises=TypeError, reason="--limit is not validated")
    def test_invalid_limit_is_a_usage_error(self, cli_env):
        with pytest.raises(SystemExit) as error:
            run_cli("list", "--limit=abc")
        assert error.value.code == 2


def test_show_prints_details(cli_env, capsys):
    run_cli("show", "hack")
    out = capsys.readouterr().out
    assert "Details for: hack" in out
    assert "Name: Hack" in out


class TestDownload:
    def test_yes_skips_the_confirmation(self, cli_env, capsys):
        run_cli("download", "fira", "--yes", "--destination=out")
        assert cli_env["downloads"] == [(["FiraCode", "FiraMono"], "out", False)]
        assert "Downloaded or kept 2 files in out." in capsys.readouterr().out

    def test_confirmation_yes_downloads(self, cli_env, monkeypatch):
        answer(monkeypatch, "y")
        run_cli("download", "hack", "--overwrite")
        assert cli_env["downloads"] == [(["Hack"], ".", True)]

    def test_confirmation_no_cancels(self, cli_env, monkeypatch, capsys):
        answer(monkeypatch, "n")
        run_cli("download", "hack")
        assert cli_env["downloads"] == []
        assert "Download cancelled." in capsys.readouterr().out

    def test_no_match(self, cli_env, capsys):
        run_cli("download", "does-not-exist", "--yes")
        assert cli_env["downloads"] == []
        assert "No fonts matched the filters." in capsys.readouterr().out


class TestDownloadAll:
    def test_downloads_everything_not_excluded(self, cli_env, capsys):
        run_cli("download_all", "--exclude=mono", "--yes")
        names = cli_env["downloads"][0][0]
        assert names == ["FiraCode", "Hack", "Meslo.ZIP", "Nerd Font Symbols"]
        assert "Download All Preview" in capsys.readouterr().out

    def test_hyphenated_command_name(self, cli_env):
        run_cli("download-all", "--yes")
        assert len(cli_env["downloads"][0][0]) == 7

    def test_confirmation_no_cancels(self, cli_env, monkeypatch, capsys):
        answer(monkeypatch, "")
        run_cli("download_all")
        assert cli_env["downloads"] == []
        assert "Download cancelled." in capsys.readouterr().out

    def test_without_fonts(self, cli_env, capsys):
        cli_env["fonts"] = []
        run_cli("download_all", "--yes")
        assert "No fonts available." in capsys.readouterr().out


def test_tui_command_passes_options(cli_env):
    run_cli("tui", "--destination=out", "--include=fira", "--overwrite")
    assert cli_env["tui"] == [
        {"destination": "out", "include": "fira", "exclude": None, "overwrite": True}
    ]


def test_menu_walkthrough(cli_env, monkeypatch, capsys):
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
        *["5", ""],  # keep destination
        *["3", "zzz"],  # include nothing
        *["7"],  # nothing to download
        *["0"],  # quit
    )

    run_cli("menu")

    out = capsys.readouterr().out
    assert "Selected Fonts Preview" in out
    assert "Details for: fira" in out
    assert "Overwrite existing files: True" in out
    assert "Downloaded or kept 1 files." in out
    assert "Refreshing Nerd Fonts list..." in out
    assert "Unknown option." in out
    assert "No fonts matched the current filters." in out
    assert out.rstrip().endswith("Bye.")
    assert cli_env["downloads"] == [(["FiraCode"], "out", True)]
    assert cli_env["fetches"] == 2
    assert cli_env["tui"] == [
        {"destination": "out", "include": "fira", "exclude": "mono", "overwrite": True}
    ]


@pytest.mark.parametrize(
    ("reply", "default", "expected"),
    [
        ("", False, False),
        ("", True, True),
        ("y", False, True),
        ("YES ", False, True),
        ("s", False, True),
        ("sí", False, True),
        ("n", True, False),
        ("maybe", True, False),
    ],
)
def test_confirm(monkeypatch, reply, default, expected):
    answer(monkeypatch, reply)
    assert confirm("Continue?", default=default) is expected


def test_unknown_command_is_a_usage_error(cli_env):
    with pytest.raises(SystemExit) as error:
        run_cli("does-not-exist")
    assert error.value.code == 2
