"""Tests for the Rich output layer (nerd_fonts.ui) that the CLI tests do not reach."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from helpers import answer, clean
from rich.console import Console

from nerd_fonts import DownloadReport, DownloadResult, DownloadStatus, FontDownload
from nerd_fonts.ui import Ui, human_size, plural

FONT = FontDownload(name="Hack", url="https://example.com/Hack.zip", filename="Hack.zip")


def make_ui(plain: bool = False, width: int = 100):
    out, err = io.StringIO(), io.StringIO()

    def console(file):
        return Console(file=file, force_terminal=True, color_system=None, width=width)

    ui = Ui(plain=plain, console=console(out), error_console=console(err))
    return ui, (lambda: clean(out.getvalue())), (lambda: clean(err.getvalue()))


def test_long_urls_stay_on_one_line_in_the_table():
    url = "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.5.1/JetBrainsMono.zip"
    font = FontDownload(name="JetBrainsMono", url=url, filename="JetBrainsMono.zip")
    ui, out, _ = make_ui(width=70)

    ui.font_table([font])

    rows = [line for line in out().splitlines() if "JetBrainsMono.zip" in line]
    assert len(rows) == 1
    assert "https://github.com/" in rows[0]
    assert rows[0].rstrip().endswith("…")
    assert url not in out()


def test_short_urls_are_shown_in_full():
    ui, out, _ = make_ui(width=120)
    ui.font_table([FONT])
    assert FONT.url in out()


@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (5 * 1024**2, "5.0 MB"),
        (3 * 1024**4, "3.0 TB"),
    ],
)
def test_human_size(size, text):
    assert human_size(size) == text


def test_plural():
    assert plural(1, "font") == "1 font"
    assert plural(0, "font") == "0 fonts"
    assert plural(2, "more font") == "2 more fonts"


def test_plain_is_chosen_when_stdout_is_not_a_terminal():
    assert Ui(console=Console(file=io.StringIO())).rich is False
    assert Ui(plain=True, console=Console(file=io.StringIO(), force_terminal=True)).rich is False
    assert Ui(console=Console(file=io.StringIO(), force_terminal=True)).rich is True


def test_line_keeps_markup_and_long_lines_intact():
    ui, out, _ = make_ui(plain=True)
    ui.line("[bold]not markup[/bold] :smile: " + "x" * 150)
    assert out() == "[bold]not markup[/bold] :smile: " + "x" * 150 + "\n"


def test_json_is_valid_and_unstyled():
    ui, out, _ = make_ui()
    ui.json({"name": "Fira Código"})
    assert json.loads(out()) == {"name": "Fira Código"}


@pytest.mark.parametrize("plain", [True, False])
def test_messages(plain):
    ui, out, err = make_ui(plain=plain)
    ui.note("a note")
    ui.success("all good")
    ui.warning("careful")
    ui.error("broken", hint="fix it")
    assert "a note" in out()
    assert "all good" in out()
    assert "careful" in err()
    assert "broken" in err()
    assert "fix it" in err()
    if plain:
        assert "warning: careful" in err()
        assert "error: broken\nhint: fix it\n" in err()
    else:
        assert "Error" in err()


def test_error_without_hint():
    ui, _, err = make_ui(plain=True)
    ui.error("broken")
    assert err() == "error: broken\n"


@pytest.mark.parametrize("plain", [True, False])
def test_ask_and_confirm(monkeypatch, plain):
    ui, out, _ = make_ui(plain=plain)
    answer(monkeypatch, "fonts", "", "s", "nope")
    assert ui.ask("Destination", default="fonts") == "fonts"
    assert ui.confirm("Go?", default=True) is True
    assert ui.confirm("Go?") is True
    assert ui.confirm("Go?") is False
    with pytest.raises(EOFError):
        ui.confirm("Go?")
    if not plain:
        assert "Destination [fonts]:" in out()


def test_status_spinner_only_in_rich_mode():
    ui, _, _ = make_ui()
    with ui.status("Working"):
        pass
    plain_ui, plain_out, _ = make_ui(plain=True)
    with plain_ui.status("Working"):
        pass
    assert plain_out() == ""


def test_rich_preview_with_more_fonts_than_the_limit():
    ui, out, _ = make_ui()
    fonts = [
        FontDownload(f"Font{i}", f"https://e.com/Font{i}.zip", f"Font{i}.zip") for i in range(4)
    ]
    ui.download_preview(fonts, title="Preview", destination=Path("out"), limit=2)
    text = out()
    assert "Font1.zip" in text
    assert "Font2.zip" not in text
    assert "... 2 more fonts" in text
    assert "Destination out" in text


def results(*statuses: DownloadStatus) -> list[DownloadResult]:
    return [
        DownloadResult(
            FontDownload(f"F{i}", f"https://e.com/F{i}.zip", f"F{i}.zip"),
            Path("out") / f"F{i}.zip",
            status,
            size=2048,
            error="HTTP 503" if status is DownloadStatus.FAILED else None,
        )
        for i, status in enumerate(statuses)
    ]


def test_plain_progress_lines():
    ui, out, _ = make_ui(plain=True)
    with ui.download_progress(3) as progress:
        items = results(DownloadStatus.DOWNLOADED, DownloadStatus.SKIPPED, DownloadStatus.FAILED)
        for item in items:
            progress.on_progress(item.font, 1, 2)
            progress.on_result(item)
    assert out().splitlines() == [
        "downloaded  out/F0.zip  (2.0 KB)",
        "kept        out/F1.zip  (already present)",
        "failed      F2.zip: HTTP 503",
    ]


def test_rich_progress_covers_every_outcome():
    ui, out, _ = make_ui()
    downloaded, skipped, failed, failed_late, quick = results(
        DownloadStatus.DOWNLOADED,
        DownloadStatus.SKIPPED,
        DownloadStatus.FAILED,
        DownloadStatus.FAILED,
        DownloadStatus.DOWNLOADED,
    )
    with ui.download_progress(5) as progress:
        progress.on_progress(downloaded.font, 1024, 2048)
        progress.on_result(downloaded)
        progress.on_result(skipped)
        progress.on_result(failed)  # failed before any byte arrived
        progress.on_progress(failed_late.font, 10, None)
        progress.on_result(failed_late)  # failed half way
        progress.on_result(quick)  # finished without progress events
    text = out()
    assert "✓ F0.zip" in text
    assert "= F1.zip (already present)" in text
    assert "✗ F2.zip: HTTP 503" in text
    assert "✗ F3.zip: HTTP 503" in text
    assert "✓ F4.zip" in text


def test_rich_report():
    ui, out, _ = make_ui()
    report = DownloadReport(destination=Path("out"), results=results(DownloadStatus.DOWNLOADED))
    ui.download_report(report)
    assert "1 downloaded, 0 already present, 0 failed → out" in out()
    assert "Failed downloads" not in out()


def test_file_names_are_not_read_as_markup():
    ui, out, _ = make_ui()
    font = FontDownload("[red]x[/red]", "https://e.com/x.zip", "[bold]x.zip")
    ui.font_table([font])
    with ui.download_progress(1) as progress:
        result = DownloadResult(font, Path("out/x.zip"), DownloadStatus.FAILED, error="[oops]")
        progress.on_progress(font, 1, 2)
        progress.on_result(result)
    assert "[red]x[/red]" in out()
    assert "[bold]x.zip" in out()
    assert "[oops]" in out()


def test_rich_error_without_hint():
    ui, _, err = make_ui()
    ui.error("broken")
    assert "broken" in err()


def test_plain_table_without_urls():
    ui, out, _ = make_ui(plain=True)
    ui.font_table([FONT], show_url=False)
    assert out() == "\n  1. Hack\n     file: Hack.zip\n"
