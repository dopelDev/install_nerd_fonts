"""The three ways to start the CLI reach the same code."""

from __future__ import annotations

import runpy
import sys
from importlib import metadata
from pathlib import Path

import pytest

import nerd_fonts
from nerd_fonts import cli

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def offline_cli(monkeypatch, sample_fonts):
    monkeypatch.setattr(cli, "get_font_downloads", lambda **kwargs: list(sample_fonts))


def run_as_main(monkeypatch, argv: list[str], run) -> int:
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exit_info:
        run()
    return exit_info.value.code


def test_python_dash_m(offline_cli, monkeypatch, capsys):
    code = run_as_main(
        monkeypatch,
        ["nerd-fonts", "list", "--names-only", "--include=hack"],
        lambda: runpy.run_module("nerd_fonts", run_name="__main__"),
    )
    assert code == 0
    assert "Hack" in capsys.readouterr().out


def test_compatibility_script(offline_cli, monkeypatch, capsys):
    code = run_as_main(
        monkeypatch,
        ["install_nerd_fonts.py", "list", "--names-only", "--include=fira"],
        lambda: runpy.run_path(str(ROOT / "install_nerd_fonts.py"), run_name="__main__"),
    )
    assert code == 0
    assert "FiraCode" in capsys.readouterr().out


def test_main_returns_zero(offline_cli, capsys):
    assert cli.main(["show", "hack"]) == 0
    assert "Name: Hack" in capsys.readouterr().out


def test_installed_version_matches_the_package():
    try:
        installed = metadata.version("install-nerd-fonts")
    except metadata.PackageNotFoundError:
        pytest.skip("package not installed (pip install -e .)")
    assert installed == nerd_fonts.__version__
