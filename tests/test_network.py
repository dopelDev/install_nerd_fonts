"""Opt-in smoke test against the real download page.

Deselected by default; run it by hand with ``pytest -m network``. It makes a single
request to nerdfonts.com and never downloads a font, so it stays far from any limit.
CI does not run it.
"""

from __future__ import annotations

import pytest

from nerd_fonts import get_font_downloads


@pytest.mark.network
def test_real_download_page_lists_zip_files():
    fonts = get_font_downloads()

    assert len(fonts) > 20
    assert all(font.filename.lower().endswith(".zip") for font in fonts)
    assert any(font.name.casefold().startswith("fira") for font in fonts)
