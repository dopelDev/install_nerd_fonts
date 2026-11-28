"""Tests for the Textual interface, driven headlessly with ``App.run_test()``."""

from __future__ import annotations

from pathlib import Path

import pytest
from textual.widgets import Button, Input, ProgressBar, SelectionList, Static, Switch

from nerd_fonts import DownloadReport, DownloadResult, DownloadStatus, tui
from nerd_fonts.tui import ConfirmDownload, NerdFontsTui, format_font_label, run_tui

SIZE = (150, 45)


@pytest.fixture
def tui_env(monkeypatch, sample_fonts):
    """Serve the sample fonts instead of the network, fake downloads, record notifications."""
    state = {
        "fetches": 0,
        "fetch_args": [],
        "fonts": list(sample_fonts),
        "downloads": [],
        "fetch_error": None,
        "download_error": None,
        "failing": set(),
        "notifications": [],
    }

    def fake_get_font_downloads(url, timeout):
        state["fetches"] += 1
        state["fetch_args"].append((url, timeout))
        if state["fetch_error"] is not None:
            raise state["fetch_error"]
        return list(state["fonts"])

    def fake_download_fonts(
        fonts, destination, overwrite=False, timeout=None, on_progress=None, on_result=None
    ):
        if state["download_error"] is not None:
            raise state["download_error"]
        state["downloads"].append(([font.name for font in fonts], destination, overwrite))
        report = DownloadReport(destination=Path(destination))
        for font in fonts:
            failed = font.name in state["failing"]
            if not failed:
                on_progress(font, 50, 100)
                on_progress(font, 100, None)
            result = DownloadResult(
                font,
                Path(destination) / font.filename,
                DownloadStatus.FAILED if failed else DownloadStatus.DOWNLOADED,
                error="HTTP 503" if failed else None,
            )
            report.results.append(result)
            on_result(result)
        return report

    def fake_notify(self, message, *, title="", severity="information", timeout=None, markup=True):
        state["notifications"].append((severity, title, message))

    monkeypatch.setattr(tui, "get_font_downloads", fake_get_font_downloads)
    monkeypatch.setattr(tui, "download_fonts", fake_download_fonts)
    monkeypatch.setattr(NerdFontsTui, "notify", fake_notify)
    return state


async def settle(app, pilot) -> None:
    """Wait for background workers and the messages they post."""
    await app.workers.wait_for_complete()
    await pilot.pause()


def font_list(app: NerdFontsTui) -> SelectionList:
    return app.query_one("#fonts", SelectionList)


def text_of(app: NerdFontsTui, selector: str) -> str:
    return str(app.query_one(selector, Static).content)


def selected_names(app: NerdFontsTui) -> list[str]:
    return [font.name for font in font_list(app).selected]


async def set_input(app: NerdFontsTui, pilot, selector: str, value: str) -> None:
    app.query_one(selector, Input).value = value
    await pilot.pause()


async def confirm_download(app: NerdFontsTui, pilot, key: str = "y") -> None:
    await pilot.press("d")
    await pilot.pause()
    assert isinstance(app.screen, ConfirmDownload)
    await pilot.press(key)
    await settle(app, pilot)


class TestLoading:
    async def test_loads_fonts_and_selects_them_all(self, tui_env):
        app = NerdFontsTui(destination="fonts")
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            assert font_list(app).option_count == 7
            assert len(font_list(app).selected) == 7
            assert text_of(app, "#status") == "Loaded 7 fonts."
            summary = text_of(app, "#summary")
            assert "Total: 7 | Visible: 7 | Selected: 7" in summary
            assert summary.endswith("Destination: fonts | Overwrite: no")
            assert text_of(app, "#details").startswith("Selected preview")
            assert app.focused is font_list(app)

    async def test_load_errors_are_reported(self, tui_env):
        tui_env["fetch_error"] = ConnectionError("offline")
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            assert text_of(app, "#status") == "Failed to load fonts: offline"
            assert font_list(app).option_count == 0
            assert tui_env["notifications"] == [("error", "Could not load the fonts", "offline")]

    async def test_messages_are_not_read_as_markup(self, tui_env):
        tui_env["fetch_error"] = OSError("[Errno 111] Connection [b]refused")
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            assert text_of(app, "#status") == (
                "Failed to load fonts: [Errno 111] Connection [b]refused"
            )

    async def test_url_and_timeout_reach_the_fetch(self, tui_env):
        app = NerdFontsTui(url="https://example.com/fonts", timeout=5.0)
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            assert tui_env["fetch_args"] == [("https://example.com/fonts", 5.0)]

    async def test_refresh_keeps_the_choice(self, tui_env, sample_fonts):
        app = NerdFontsTui(include="fira")
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)
            await pilot.press("c")  # untick the two Fira fonts
            tui_env["fonts"] = sample_fonts[:-1]  # the last font disappears from the page

            await pilot.press("r")
            await settle(app, pilot)
            await set_input(app, pilot, "#include", "")

            assert tui_env["fetches"] == 2
            assert len(app.fonts) == 6
            assert selected_names(app) == ["Hack", "JetBrainsMono", "Meslo", "Nerd Font Symbols"]


class TestFilters:
    async def test_initial_filters_come_from_the_arguments(self, tui_env):
        app = NerdFontsTui(include="fira", exclude="mono")
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            assert selected_names(app) == ["FiraCode"]
            assert font_list(app).option_count == 1

    async def test_typing_filters_updates_the_list(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await set_input(app, pilot, "#include", "fira")
            assert font_list(app).option_count == 2

            await set_input(app, pilot, "#exclude", "mono")
            assert font_list(app).option_count == 1

            await set_input(app, pilot, "#destination", "~/elsewhere")
            assert f"Destination: {Path.home() / 'elsewhere'}" in text_of(app, "#summary")
            assert font_list(app).option_count == 1

    async def test_submitting_a_filter_reapplies_it(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.click("#include")
            await pilot.press("h", "a", "c", "k", "enter")
            await pilot.pause()

            assert [font.name for font in app.visible_fonts] == ["Hack"]

    async def test_slash_and_escape_move_the_focus(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("slash")
            assert app.focused is app.query_one("#include", Input)

            await pilot.press("escape")
            assert app.focused is font_list(app)


class TestSelection:
    async def test_bindings(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("c")
            assert selected_names(app) == []
            assert text_of(app, "#status") == "Cleared selection."
            assert text_of(app, "#details").startswith("No fonts selected.")

            await pilot.press("a")
            assert len(selected_names(app)) == 7
            assert text_of(app, "#status") == "Selected 7 visible fonts."

            await pilot.press("i")
            assert selected_names(app) == []
            assert text_of(app, "#status") == "Inverted visible selection."

    async def test_buttons(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.click("#clear")
            assert selected_names(app) == []

            await pilot.click("#select-all")
            assert len(selected_names(app)) == 7

            await pilot.click("#invert")
            assert selected_names(app) == []

            await pilot.click("#refresh")
            await settle(app, pilot)
            assert tui_env["fetches"] == 2

    async def test_space_toggles_the_highlighted_font(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("down", "space")
            await pilot.pause()

            assert len(selected_names(app)) == 6
            assert len(app.chosen) == 6
            assert "Selected: 6" in text_of(app, "#summary")

    async def test_selection_survives_filter_changes(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)
            await pilot.press("c")

            await set_input(app, pilot, "#include", "fira")
            assert selected_names(app) == []

            await pilot.press("a")
            await set_input(app, pilot, "#include", "")
            assert selected_names(app) == ["FiraCode", "FiraMono"]

            await set_input(app, pilot, "#include", "fira")
            await pilot.press("i")
            await set_input(app, pilot, "#include", "")
            assert selected_names(app) == []

    async def test_overwrite_switch_and_binding(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("o")
            await pilot.pause()

            assert app.overwrite is True
            assert app.query_one("#overwrite", Switch).value is True
            assert text_of(app, "#summary").endswith("Overwrite: yes")


class TestDownload:
    async def test_confirm_and_download(self, tui_env):
        app = NerdFontsTui(include="fira", destination="out", overwrite=True)
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("d")
            await pilot.pause()
            dialog = app.screen
            assert isinstance(dialog, ConfirmDownload)
            assert dialog.question == "Download 2 fonts to out?"
            assert "downloaded again" in dialog.detail

            await pilot.press("y")
            await settle(app, pilot)

            assert tui_env["downloads"] == [(["FiraCode", "FiraMono"], Path("out"), True)]
            assert text_of(app, "#status") == "Downloaded or kept 2 files in out."
            assert tui_env["notifications"] == [
                ("information", "Done", "Downloaded or kept 2 files in out.")
            ]
            progress = app.query_one("#progress", ProgressBar)
            assert progress.display is False
            assert progress.progress == 2
            assert app.query_one("#download", Button).disabled is False
            assert app.downloading is False

    @pytest.mark.parametrize("key", ["n", "escape"])
    async def test_cancel_with_a_key(self, tui_env, key):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await confirm_download(app, pilot, key)

            assert tui_env["downloads"] == []
            assert text_of(app, "#status") == "Download cancelled."
            assert not isinstance(app.screen, ConfirmDownload)

    @pytest.mark.parametrize(("button", "downloads"), [("#yes", 1), ("#no", 0)])
    async def test_dialog_buttons(self, tui_env, button, downloads):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.click("#download")
            await pilot.pause()
            await pilot.click(button)
            await settle(app, pilot)

            assert len(tui_env["downloads"]) == downloads

    def test_dialog_text_without_overwrite(self):
        dialog = ConfirmDownload(1, Path("fonts"), overwrite=False)
        assert dialog.question == "Download 1 font to fonts?"
        assert dialog.detail == "Archives that already exist are kept."

    async def test_failed_downloads_are_listed(self, tui_env):
        tui_env["failing"] = {"Hack"}
        app = NerdFontsTui(include="fira,hack", destination="out")
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await confirm_download(app, pilot)

            message = "Downloaded or kept 2 files in out. 1 failed: Hack.zip"
            assert text_of(app, "#status") == message
            assert ("error", "", "Hack.zip: HTTP 503") in tui_env["notifications"]
            assert ("warning", "", message) in tui_env["notifications"]

    async def test_nothing_selected(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await pilot.press("c", "d")
            await pilot.pause()

            assert not isinstance(app.screen, ConfirmDownload)
            assert text_of(app, "#status") == "No fonts selected."

    async def test_download_errors_are_reported(self, tui_env):
        tui_env["download_error"] = OSError("disk full")
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)

            await confirm_download(app, pilot)

            assert text_of(app, "#status") == "Download failed: disk full"
            assert tui_env["notifications"] == [("error", "Download failed", "disk full")]
            assert app.query_one("#download", Button).disabled is False

    async def test_only_one_download_at_a_time(self, tui_env):
        app = NerdFontsTui()
        async with app.run_test(size=SIZE) as pilot:
            await settle(app, pilot)
            app.downloading = True

            await pilot.press("d")
            await pilot.pause()

            assert not isinstance(app.screen, ConfirmDownload)
            assert tui_env["notifications"] == [("warning", "", "A download is already running.")]


def test_format_font_label(sample_fonts):
    assert format_font_label(sample_fonts[0]) == "FiraCode | FiraCode.zip"


def test_run_tui_starts_the_app_with_the_options(monkeypatch):
    started = []
    monkeypatch.setattr(NerdFontsTui, "run", lambda self: started.append(self))

    run_tui(destination="out", include="fira", exclude="mono", overwrite=True, timeout=5.0)

    (app,) = started
    assert (app.initial_destination, app.initial_include, app.initial_exclude) == (
        "out",
        "fira",
        "mono",
    )
    assert app.overwrite is True
    assert app.timeout == 5.0
