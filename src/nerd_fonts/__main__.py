"""Allow ``python -m nerd_fonts <command>``."""

from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
