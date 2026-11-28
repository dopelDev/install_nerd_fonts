"""Shared fixtures.

Every test runs with ``requests`` intercepted by ``responses``: a request to a URL the
test did not register raises ``requests.ConnectionError`` instead of reaching the
network. Only tests marked ``network`` skip the interception.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import responses

from nerd_fonts import NERD_FONTS_URL, FontDownload, parse_font_downloads

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def http_mock(request: pytest.FixtureRequest) -> Iterator[responses.RequestsMock | None]:
    if request.node.get_closest_marker("network"):
        yield None
        return
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture
def download_page_html() -> str:
    return (FIXTURES_DIR / "font_downloads.html").read_text(encoding="utf-8")


@pytest.fixture
def sample_fonts(download_page_html: str) -> list[FontDownload]:
    return parse_font_downloads(download_page_html, base_url=NERD_FONTS_URL)
