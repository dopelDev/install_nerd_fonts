"""Helpers shared by the CLI and menu tests (fixtures live in conftest.py)."""

from __future__ import annotations

import re

from nerd_fonts import cli

CONTROL_SEQUENCES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def clean(text: str) -> str:
    """Remove the terminal control sequences Rich emits (cursor moves, live refresh)."""
    return CONTROL_SEQUENCES.sub("", text)


def answer(monkeypatch, *replies: str) -> None:
    """Feed ``input()``; once the replies run out it behaves like a closed stdin."""
    pending = iter(replies)

    def fake_input(prompt=""):
        try:
            return next(pending)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)


def run(*argv: str) -> int:
    """Run the CLI like the ``nerd-fonts`` command and return the exit code."""
    return cli.main(list(argv))
