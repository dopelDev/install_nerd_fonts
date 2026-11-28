"""Textual interface of ``nerd-fonts tui``: pick fonts from a checklist and download them.

The selection is kept in ``NerdFontsTui.chosen`` (font URLs), so it survives filter
changes and refreshes; the checklist only shows it for the visible fonts. Dynamic text
(file names, errors) is never parsed as Textual markup.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import BindingType
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    ProgressBar,
    SelectionList,
    Static,
    Switch,
)
from textual.widgets.selection_list import Selection

from .core import (
    DEFAULT_DESTINATION,
    DEFAULT_TIMEOUT,
    NERD_FONTS_URL,
    DownloadReport,
    DownloadResult,
    DownloadStatus,
    FontDownload,
    download_fonts,
    format_font_detail,
    format_font_preview,
    get_font_downloads,
    select_fonts,
    summarize_selection,
)
from .ui import plural


def format_font_label(font: FontDownload) -> str:
    return f"{font.name} | {font.filename}"


class ConfirmDownload(ModalScreen[bool]):
    """Ask before downloading: ``y`` or the Download button confirms; ``n``/Escape cancel."""

    BINDINGS: ClassVar[list[BindingType]] = [
        ("y", "answer(True)", "Download"),
        ("n", "answer(False)", "Cancel"),
        ("escape", "answer(False)", "Cancel"),
    ]

    DEFAULT_CSS = """
    ConfirmDownload {
        align: center middle;
    }

    #dialog {
        width: 70;
        height: auto;
        padding: 1 2;
        border: thick $accent;
        background: $surface;
    }

    #dialog-text {
        margin-bottom: 1;
    }

    #dialog-buttons {
        height: auto;
        align-horizontal: right;
    }

    #dialog-buttons Button {
        margin-left: 1;
    }
    """

    def __init__(self, count: int, destination: Path, overwrite: bool) -> None:
        super().__init__()
        self.question = f"Download {plural(count, 'font')} to {destination}?"
        self.detail = (
            "Archives that already exist will be downloaded again."
            if overwrite
            else "Archives that already exist are kept."
        )

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(Content(f"{self.question}\n{self.detail}"), id="dialog-text")
            with Horizontal(id="dialog-buttons"):
                yield Button("Download", id="yes", variant="primary")
                yield Button("Cancel", id="no")

    def on_mount(self) -> None:
        self.query_one("#yes", Button).focus()

    @on(Button.Pressed, "#yes")
    def confirm(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#no")
    def cancel(self) -> None:
        self.dismiss(False)

    def action_answer(self, value: bool) -> None:
        self.dismiss(value)


class NerdFontsTui(App[None]):
    TITLE = "Nerd Fonts"
    SUB_TITLE = "Pick the fonts to download"
    AUTO_FOCUS = "#fonts"

    CSS = """
    Screen {
        layout: vertical;
    }

    #body {
        height: 1fr;
        padding: 1 2;
    }

    #filters {
        height: auto;
        margin-bottom: 1;
    }

    #overwrite-box {
        width: auto;
        height: auto;
    }

    #overwrite-label {
        padding: 1 1 0 0;
    }

    #summary {
        height: 3;
        margin-bottom: 1;
        padding: 0 1;
        border: solid $accent;
    }

    #main {
        height: 1fr;
    }

    #font-panel {
        width: 2fr;
        height: 1fr;
    }

    #detail-panel {
        width: 1fr;
        height: 1fr;
        margin-left: 1;
    }

    #fonts {
        height: 1fr;
        border: solid $accent;
    }

    #details {
        height: 1fr;
        padding: 1;
        border: solid $accent;
    }

    #actions {
        height: auto;
        margin-top: 1;
    }

    #progress {
        margin-top: 1;
    }

    #status {
        height: 3;
        margin-top: 1;
    }

    Input {
        width: 1fr;
        margin-right: 1;
    }

    Button {
        margin-right: 1;
    }
    """

    BINDINGS: ClassVar[list[BindingType]] = [
        ("q", "quit", "Quit"),
        ("r", "refresh", "Refresh"),
        ("a", "select_all_visible", "All"),
        ("c", "clear_selection", "Clear"),
        ("i", "invert_selection", "Invert"),
        ("o", "toggle_overwrite", "Overwrite"),
        ("d", "download_selected", "Download"),
        ("slash", "focus_filter", "Filter"),
        ("escape", "focus_fonts", "Fonts"),
    ]

    def __init__(
        self,
        destination: str | Path = DEFAULT_DESTINATION,
        include: str | None = None,
        exclude: str | None = None,
        overwrite: bool = False,
        url: str = NERD_FONTS_URL,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        super().__init__()
        self.initial_destination = str(destination)
        self.initial_include = include or ""
        self.initial_exclude = exclude or ""
        self.overwrite = overwrite
        self.url = url
        self.timeout = timeout
        self.fonts: list[FontDownload] = []
        self.visible_fonts: list[FontDownload] = []
        self.chosen: set[str] = set()
        self.loaded = False
        self.downloading = False

    # --- Layout ---------------------------------------------------------------------

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="body"):
            with Horizontal(id="filters"):
                yield Input(
                    value=self.initial_include,
                    placeholder="Include group or font text",
                    id="include",
                )
                yield Input(
                    value=self.initial_exclude,
                    placeholder="Exclude group or font text",
                    id="exclude",
                )
                yield Input(
                    value=self.initial_destination,
                    placeholder="Destination directory",
                    id="destination",
                )
                with Horizontal(id="overwrite-box"):
                    yield Label("Overwrite", id="overwrite-label")
                    yield Switch(value=self.overwrite, id="overwrite")
                yield Button("Refresh", id="refresh")
            yield Static("Loading Nerd Fonts downloads...", id="summary", markup=False)
            with Horizontal(id="main"):
                with Vertical(id="font-panel"):
                    yield Label("Fonts")
                    yield SelectionList[FontDownload](id="fonts")
                with Vertical(id="detail-panel"):
                    yield Label("Details")
                    yield Static("Select fonts to preview downloads.", id="details", markup=False)
            with Horizontal(id="actions"):
                yield Button("All visible", id="select-all")
                yield Button("Clear", id="clear")
                yield Button("Invert", id="invert")
                yield Button("Download selected", id="download", variant="primary")
            yield ProgressBar(id="progress", show_eta=False)
            yield Static("Ready.", id="status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#progress", ProgressBar).display = False
        self.load_fonts()

    # --- Helpers --------------------------------------------------------------------

    @property
    def font_list(self) -> SelectionList[FontDownload]:
        return self.query_one("#fonts", SelectionList)

    def show_status(self, message: str) -> None:
        self.query_one("#status", Static).update(message)

    def destination(self) -> Path:
        value = self.query_one("#destination", Input).value.strip()
        return Path(value or DEFAULT_DESTINATION).expanduser()

    def selected_fonts(self) -> list[FontDownload]:
        """The visible fonts that are ticked, in list order."""
        return [font for font in self.visible_fonts if font.url in self.chosen]

    # --- Loading --------------------------------------------------------------------

    @work(thread=True, exclusive=True, group="load")
    def load_fonts(self) -> None:
        try:
            fonts = get_font_downloads(url=self.url, timeout=self.timeout)
        except Exception as exc:
            self.call_from_thread(self.load_failed, exc)
            return
        self.call_from_thread(self.set_fonts, fonts)

    def load_failed(self, error: Exception) -> None:
        self.show_status(f"Failed to load fonts: {error}")
        self.notify(str(error), title="Could not load the fonts", severity="error", markup=False)

    def set_fonts(self, fonts: list[FontDownload]) -> None:
        urls = {font.url for font in fonts}
        # First load: everything is ticked. Refresh: keep the choice for fonts still listed.
        self.chosen = set(urls) if not self.loaded else self.chosen & urls
        self.loaded = True
        self.fonts = fonts
        self.show_status(f"Loaded {len(fonts)} fonts.")
        self.apply_filters()

    # --- Filtering and selection ----------------------------------------------------

    def apply_filters(self) -> None:
        include = self.query_one("#include", Input).value
        exclude = self.query_one("#exclude", Input).value
        self.visible_fonts = select_fonts(self.fonts, include=include, exclude=exclude)
        self.rebuild_list()

    def rebuild_list(self) -> None:
        font_list = self.font_list
        font_list.clear_options()
        font_list.add_options(
            Selection(Content(format_font_label(font)), font, font.url in self.chosen)
            for font in self.visible_fonts
        )
        self.refresh_panels()

    def refresh_panels(self) -> None:
        self.update_summary()
        self.update_details()

    def update_summary(self) -> None:
        include = self.query_one("#include", Input).value
        exclude = self.query_one("#exclude", Input).value
        summary = summarize_selection(
            total_count=len(self.fonts),
            visible_count=len(self.visible_fonts),
            selected_count=len(self.selected_fonts()),
            destination=self.destination(),
            include=include,
            exclude=exclude,
        )
        overwrite = "yes" if self.overwrite else "no"
        self.query_one("#summary", Static).update(f"{summary} | Overwrite: {overwrite}")

    def update_details(self) -> None:
        selected = self.selected_fonts()
        details = self.query_one("#details", Static)
        if selected:
            details.update(
                "Selected preview\n\n"
                f"{format_font_preview(selected, selected=True)}\n\n"
                "First selected font\n\n"
                f"{format_font_detail(selected[0])}"
            )
            return
        details.update(
            "No fonts selected.\n\n"
            "Visible preview\n\n"
            f"{format_font_preview(self.visible_fonts, selected=False)}"
        )

    @on(Input.Submitted)
    def input_submitted(self, _: Input.Submitted) -> None:
        self.apply_filters()

    @on(Input.Changed)
    def input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "destination":
            self.update_summary()
            return
        self.apply_filters()

    @on(SelectionList.SelectionToggled)
    def selection_toggled(self, _: SelectionList.SelectionToggled) -> None:
        # The user ticked or unticked one font: copy the list's state into `chosen`.
        ticked = set(self.font_list.selected)
        for font in self.visible_fonts:
            if font in ticked:
                self.chosen.add(font.url)
            else:
                self.chosen.discard(font.url)
        self.refresh_panels()

    @on(SelectionList.SelectionHighlighted)
    def selection_highlighted(self, _: SelectionList.SelectionHighlighted) -> None:
        self.update_details()

    @on(Switch.Changed, "#overwrite")
    def overwrite_changed(self, event: Switch.Changed) -> None:
        self.overwrite = event.value
        self.update_summary()

    # --- Buttons --------------------------------------------------------------------

    @on(Button.Pressed, "#refresh")
    def refresh_pressed(self) -> None:
        self.action_refresh()

    @on(Button.Pressed, "#select-all")
    def select_all_pressed(self) -> None:
        self.action_select_all_visible()

    @on(Button.Pressed, "#clear")
    def clear_pressed(self) -> None:
        self.action_clear_selection()

    @on(Button.Pressed, "#invert")
    def invert_pressed(self) -> None:
        self.action_invert_selection()

    @on(Button.Pressed, "#download")
    def download_pressed(self) -> None:
        self.action_download_selected()

    # --- Actions --------------------------------------------------------------------

    def action_refresh(self) -> None:
        self.show_status("Refreshing Nerd Fonts downloads...")
        self.load_fonts()

    def action_select_all_visible(self) -> None:
        self.chosen |= {font.url for font in self.visible_fonts}
        self.rebuild_list()
        self.show_status(f"Selected {len(self.visible_fonts)} visible fonts.")

    def action_clear_selection(self) -> None:
        self.chosen -= {font.url for font in self.visible_fonts}
        self.rebuild_list()
        self.show_status("Cleared selection.")

    def action_invert_selection(self) -> None:
        visible = {font.url for font in self.visible_fonts}
        self.chosen = (self.chosen - visible) | (visible - self.chosen)
        self.rebuild_list()
        self.show_status("Inverted visible selection.")

    def action_toggle_overwrite(self) -> None:
        self.query_one("#overwrite", Switch).toggle()

    def action_focus_filter(self) -> None:
        self.query_one("#include", Input).focus()

    def action_focus_fonts(self) -> None:
        self.font_list.focus()

    def action_download_selected(self) -> None:
        if self.downloading:
            self.notify("A download is already running.", severity="warning")
            return
        selected_fonts = self.selected_fonts()
        if not selected_fonts:
            self.show_status("No fonts selected.")
            return
        destination = self.destination()

        def start(confirmed: bool | None) -> None:
            if not confirmed:
                self.show_status("Download cancelled.")
                return
            self.start_download(selected_fonts, destination)

        self.push_screen(ConfirmDownload(len(selected_fonts), destination, self.overwrite), start)

    # --- Downloading ----------------------------------------------------------------

    def start_download(self, fonts: list[FontDownload], destination: Path) -> None:
        self.downloading = True
        self.query_one("#download", Button).disabled = True
        progress = self.query_one("#progress", ProgressBar)
        progress.update(total=len(fonts), progress=0)
        progress.display = True
        self.show_status(f"Downloading {plural(len(fonts), 'font')} to {destination}...")
        self.download_selected(fonts, destination)

    @work(thread=True, exclusive=True, group="download")
    def download_selected(self, selected_fonts: list[FontDownload], destination: Path) -> None:
        total = len(selected_fonts)
        finished = 0

        def on_progress(font: FontDownload, done: int, size: int | None) -> None:
            percent = f" {done * 100 // size}%" if size else ""
            self.call_from_thread(
                self.show_status,
                f"Downloading {finished + 1}/{total}: {font.filename}{percent}",
            )

        def on_result(result: DownloadResult) -> None:
            nonlocal finished
            finished += 1
            self.call_from_thread(self.download_advanced, result)

        try:
            report = download_fonts(
                selected_fonts,
                destination=destination,
                overwrite=self.overwrite,
                timeout=self.timeout,
                on_progress=on_progress,
                on_result=on_result,
            )
        except Exception as exc:
            self.call_from_thread(self.download_finished, None, exc)
            return
        self.call_from_thread(self.download_finished, report, None)

    def download_advanced(self, result: DownloadResult) -> None:
        self.query_one("#progress", ProgressBar).advance(1)
        if result.status is DownloadStatus.FAILED:
            self.notify(f"{result.font.filename}: {result.error}", severity="error", markup=False)

    def download_finished(self, report: DownloadReport | None, error: Exception | None) -> None:
        self.downloading = False
        self.query_one("#download", Button).disabled = False
        self.query_one("#progress", ProgressBar).display = False
        if report is None:
            self.show_status(f"Download failed: {error}")
            self.notify(str(error), title="Download failed", severity="error", markup=False)
            return
        message = f"Downloaded or kept {len(report.paths)} files in {report.destination}."
        if report.failed:
            failed = ", ".join(result.font.filename for result in report.failed)
            message = f"{message} {len(report.failed)} failed: {failed}"
            self.notify(message, severity="warning", markup=False)
        else:
            self.notify(message, title="Done", markup=False)
        self.show_status(message)


def run_tui(
    destination: str | Path = DEFAULT_DESTINATION,
    include: str | None = None,
    exclude: str | None = None,
    overwrite: bool = False,
    url: str = NERD_FONTS_URL,
    timeout: float = DEFAULT_TIMEOUT,
) -> None:
    NerdFontsTui(
        destination=destination,
        include=include,
        exclude=exclude,
        overwrite=overwrite,
        url=url,
        timeout=timeout,
    ).run()
