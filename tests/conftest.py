"""Shared fixtures.

Every test runs with ``requests`` intercepted by ``responses``: a request to a URL the
test did not register raises ``requests.ConnectionError`` instead of reaching the
network. Only tests marked ``network`` skip the interception.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
import responses
from helpers import clean
from rich.console import Console

from nerd_fonts import (
    NERD_FONTS_URL,
    DownloadReport,
    DownloadResult,
    DownloadStatus,
    FontDownload,
    cli,
    parse_font_downloads,
    tui,
)
from nerd_fonts.ui import Ui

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


@pytest.fixture
def env(monkeypatch, sample_fonts):
    """Serve the sample fonts to the CLI instead of the network and fake the downloads.

    Fonts named in ``env.failing`` fail with HTTP 503; the others report progress and
    succeed. Calls are recorded in ``env.fetches``, ``env.downloads`` and ``env.tui``.
    """
    state = SimpleNamespace(
        fonts=list(sample_fonts),
        fetches=[],
        downloads=[],
        tui=[],
        failing=set(),
        fetch_error=None,
    )

    def fake_get_font_downloads(url, timeout):
        state.fetches.append((url, timeout))
        if state.fetch_error is not None:
            raise state.fetch_error
        return list(state.fonts)

    def fake_download_fonts(
        fonts, destination, overwrite=False, timeout=None, on_progress=None, on_result=None
    ):
        state.downloads.append(([font.name for font in fonts], Path(destination), overwrite))
        report = DownloadReport(destination=Path(destination))
        for font in fonts:
            path = Path(destination) / font.filename
            if font.name in state.failing:
                result = DownloadResult(
                    font, path, DownloadStatus.FAILED, error="HTTP 503 Service Unavailable"
                )
            else:
                on_progress(font, 512, 1024)
                on_progress(font, 1024, 1024)
                result = DownloadResult(font, path, DownloadStatus.DOWNLOADED, size=1024)
            report.results.append(result)
            on_result(result)
        return report

    monkeypatch.setattr(cli, "get_font_downloads", fake_get_font_downloads)
    monkeypatch.setattr(cli, "download_fonts", fake_download_fonts)
    monkeypatch.setattr(tui, "run_tui", lambda **kwargs: state.tui.append(kwargs))
    return state


@pytest.fixture
def rich_output(monkeypatch):
    """Make the CLI draw with Rich into buffers: a 120-column terminal without colours."""
    out, err = io.StringIO(), io.StringIO()

    def console(file: io.StringIO) -> Console:
        return Console(
            file=file, force_terminal=True, color_system=None, width=120, highlight=False
        )

    monkeypatch.setattr(
        cli,
        "Ui",
        lambda plain=False: Ui(plain=plain, console=console(out), error_console=console(err)),
    )
    return SimpleNamespace(out=lambda: clean(out.getvalue()), err=lambda: clean(err.getvalue()))
