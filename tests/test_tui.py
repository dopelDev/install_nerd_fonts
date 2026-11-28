"""Tests for the Textual interface, driven headlessly with ``App.run_test()``."""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.widgets import Input, SelectionList, Static

from nerd_fonts import DownloadReport, DownloadResult, DownloadStatus, tui
from nerd_fonts.tui import NerdFontsTui, format_font_label, run_tui

SIZE = (140, 45)


@pytest.fixture
def tui_env(monkeypatch, sample_fonts):
    """Serve the sample fonts instead of the network and record downloads."""
    state = {
        "fetches": 0,
        "fetch_args": [],
        "downloads": [],
        "fetch_error": None,
        "download_error": None,
        "failing": set(),
    }

    def fake_get_font_downloads(url, timeout):
        state["fetches"] += 1
        state["fetch_args"].append((url, timeout))
        if state["fetch_error"] is not None:
            raise state["fetch_error"]
        return list(sample_fonts)

    def fake_download_fonts(fonts, destination, overwrite=False, timeout=None):
        if state["download_error"] is not None:
            raise state["download_error"]
        state["downloads"].append(([font.name for font in fonts], destination, overwrite))
        report = DownloadReport(destination=Path(destination))
        for font in fonts:
            failed = font.name in state["failing"]
            report.results.append(
                DownloadResult(
                    font,
                    Path(destination) / font.filename,
                    DownloadStatus.FAILED if failed else DownloadStatus.DOWNLOADED,
                    error="HTTP 503" if failed else None,
                )
            )
        return report

    monkeypatch.setattr(tui, "get_font_downloads", fake_get_font_downloads)
    monkeypatch.setattr(tui, "download_fonts", fake_download_fonts)
    return state


async def settle(app: NerdFontsTui, pilot) -> None:
    """Wait for background workers and the messages they post."""
    await app.workers.wait_for_complete()
    await pilot.pause()


def font_list(app: NerdFontsTui) -> SelectionList:
    return app.query_one("#fonts", SelectionList)


def text_of(app: NerdFontsTui, selector: str) -> str:
    return str(app.query_one(selector, Static).renderable)


async def focus_fonts(app: NerdFontsTui, pilot) -> None:
    """Move focus off the filter inputs so single-letter bindings reach the app."""
    font_list(app).focus()
    await pilot.pause()


async def test_loads_fonts_and_selects_them_all(tui_env, sample_fonts):
    app = NerdFontsTui(destination="fonts")
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        assert font_list(app).option_count == len(sample_fonts)
        assert len(font_list(app).selected) == len(sample_fonts)
        assert text_of(app, "#status") == "Loaded 7 fonts."
        assert "Total: 7 | Visible: 7 | Selected: 7" in text_of(app, "#summary")
        assert "Destination: fonts" in text_of(app, "#summary")
        assert text_of(app, "#details").startswith("Selected preview")


async def test_initial_filters_come_from_the_arguments(tui_env):
    app = NerdFontsTui(include="fira", exclude="mono")
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        assert font_list(app).option_count == 1
        assert font_list(app).selected == [
            font for font in app.visible_fonts if font.name == "FiraCode"
        ]


async def test_typing_filters_updates_the_list(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        app.query_one("#include", Input).value = "fira"
        await pilot.pause()
        assert font_list(app).option_count == 2

        app.query_one("#exclude", Input).value = "mono"
        await pilot.pause()
        assert font_list(app).option_count == 1

        app.query_one("#destination", Input).value = "elsewhere"
        await pilot.pause()
        assert "Destination: elsewhere" in text_of(app, "#summary")
        assert font_list(app).option_count == 1


async def test_submitting_a_filter_reapplies_it(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        await pilot.click("#include")
        await pilot.press("h", "a", "c", "k", "enter")
        await pilot.pause()

        assert [font.name for font in app.visible_fonts] == ["Hack"]


async def test_selection_bindings(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("c")
        assert font_list(app).selected == []
        assert text_of(app, "#status") == "Cleared selection."
        assert text_of(app, "#details").startswith("No fonts selected.")

        await pilot.press("a")
        assert len(font_list(app).selected) == 7
        assert text_of(app, "#status") == "Selected 7 visible fonts."

        await pilot.press("i")
        await pilot.pause()
        assert font_list(app).selected == []
        assert text_of(app, "#status") == "Inverted visible selection."


async def test_space_toggles_the_highlighted_font(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("down", "space")
        await pilot.pause()

        assert len(font_list(app).selected) == 6
        assert "Selected: 6" in text_of(app, "#summary")


async def test_buttons(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        await pilot.click("#clear")
        assert font_list(app).selected == []

        await pilot.click("#select-all")
        assert len(font_list(app).selected) == 7

        await pilot.click("#invert")
        await pilot.pause()
        assert font_list(app).selected == []

        await pilot.click("#refresh")
        await settle(app, pilot)
        assert tui_env["fetches"] == 2


async def test_refresh_binding_reloads_the_list(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("r")
        await settle(app, pilot)

        assert tui_env["fetches"] == 2
        assert text_of(app, "#status") == "Loaded 7 fonts."


async def test_download_uses_the_destination_input(tui_env):
    app = NerdFontsTui(overwrite=True)
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        app.query_one("#include", Input).value = "fira"
        app.query_one("#destination", Input).value = "out"
        await pilot.pause()
        await focus_fonts(app, pilot)

        await pilot.press("d")
        await settle(app, pilot)

        assert tui_env["downloads"] == [(["FiraCode", "FiraMono"], Path("out"), True)]
        assert text_of(app, "#status") == "Downloaded or kept 2 files in out."


async def test_download_button(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        await pilot.click("#download")
        await settle(app, pilot)

        assert len(tui_env["downloads"]) == 1


async def test_failed_downloads_are_listed(tui_env):
    tui_env["failing"] = {"Hack"}
    app = NerdFontsTui(include="fira,hack", destination="out")
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("d")
        await settle(app, pilot)

        assert text_of(app, "#status") == ("Downloaded or kept 2 files in out. 1 failed: Hack.zip")


async def test_url_and_timeout_reach_the_fetch(tui_env):
    app = NerdFontsTui(url="https://example.com/fonts", timeout=5.0)
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        assert tui_env["fetch_args"] == [("https://example.com/fonts", 5.0)]


async def test_download_with_nothing_selected(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("c", "d")
        await settle(app, pilot)

        assert tui_env["downloads"] == []
        assert text_of(app, "#status") == "No fonts selected."


async def test_download_errors_are_reported(tui_env):
    tui_env["download_error"] = OSError("disk full")
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)

        await pilot.press("d")
        await settle(app, pilot)

        assert text_of(app, "#status") == "Download failed: disk full"


async def test_load_errors_are_reported(tui_env):
    tui_env["fetch_error"] = ConnectionError("offline")
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)

        assert text_of(app, "#status") == "Failed to load fonts: offline"
        assert font_list(app).option_count == 0


@pytest.mark.xfail(strict=True, reason="an empty selection is treated as 'select everything'")
async def test_clearing_then_filtering_keeps_the_selection_empty(tui_env):
    app = NerdFontsTui()
    async with app.run_test(size=SIZE) as pilot:
        await settle(app, pilot)
        await focus_fonts(app, pilot)
        await pilot.press("c")

        app.query_one("#include", Input).value = "fira"
        await pilot.pause()

        assert font_list(app).selected == []


def test_format_font_label(sample_fonts):
    assert format_font_label(sample_fonts[0]) == "FiraCode | FiraCode.zip"


def test_run_tui_starts_the_app_with_the_options(monkeypatch):
    started = []
    monkeypatch.setattr(NerdFontsTui, "run", lambda self: started.append(self))

    run_tui(destination="out", include="fira", exclude="mono", overwrite=True)

    (app,) = started
    assert (app.initial_destination, app.initial_include, app.initial_exclude) == (
        "out",
        "fira",
        "mono",
    )
    assert app.overwrite is True
