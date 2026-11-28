#!/usr/bin/env python3
"""Compatibility entry point: ``python3 install_nerd_fonts.py <command>``.

The CLI lives in the ``nerd_fonts`` package under ``src/``. After ``pip install -e .``
it is also available as ``nerd-fonts`` and ``python -m nerd_fonts``.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if SRC_DIR.is_dir() and str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from nerd_fonts.cli import main  # noqa: E402  (needs SRC_DIR on sys.path)

if __name__ == "__main__":
    raise SystemExit(main())
