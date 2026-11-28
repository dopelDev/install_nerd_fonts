"""Interactive menu of ``nerd-fonts menu``, drawn with Rich.

The options and their numbers are the same as in the original text menu. Errors are
shown and the menu stays open; closing stdin (Ctrl+D) leaves it.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .core import PREVIEW_LIMIT, FontDownload, select_fonts
from .errors import NerdFontsError, UsageError

if TYPE_CHECKING:
    from .cli import NerdFontsCli

OPTIONS = (
    ("1", "Preview selected fonts"),
    ("2", "Show detailed font/group matches"),
    ("3", "Set include group/filter"),
    ("4", "Set exclude group/filter"),
    ("5", "Set destination directory"),
    ("6", "Toggle overwrite"),
    ("7", "Download current selection"),
    ("8", "Refresh Nerd Fonts list"),
    ("9", "Open Textual TUI"),
    ("0", "Quit"),
)


class InteractiveMenu:
    def __init__(
        self,
        cli: NerdFontsCli,
        *,
        destination: Path,
        include: str | None,
        exclude: str | None,
        overwrite: bool,
    ) -> None:
        self.cli = cli
        self.ui = cli._ui
        self.destination = destination
        self.include = include or ""
        self.exclude = exclude or ""
        self.overwrite = overwrite
        self.fonts: list[FontDownload] = []

    def run(self) -> None:
        self.fonts = self.cli._fetch()
        while True:
            selected = select_fonts(self.fonts, include=self.include, exclude=self.exclude)
            self.draw(selected)
            try:
                keep_going = self.handle(self.ui.ask("Choose an option").strip(), selected)
            except EOFError:
                self.ui.note("No more input: leaving the menu.")
                return
            except NerdFontsError as exc:
                self.ui.error(str(exc), hint=exc.hint)
                keep_going = True
            if not keep_going:
                return

    def draw(self, selected: list[FontDownload]) -> None:
        self.ui.title("Nerd Fonts CLI Menu")
        self.ui.selection_summary(
            total=len(self.fonts),
            visible=len(selected),
            selected=len(selected),
            destination=self.destination,
            include=self.include,
            exclude=self.exclude,
        )
        self.ui.menu(OPTIONS, overwrite=self.overwrite)

    def handle(self, choice: str, selected: list[FontDownload]) -> bool:
        """Run one option; return False to leave the menu."""
        ui = self.ui
        if choice == "1":
            ui.download_preview(
                selected,
                title="Selected Fonts Preview",
                destination=self.destination,
                include=self.include,
                exclude=self.exclude,
            )
        elif choice == "2":
            query = ui.ask("Search detail for group/font text").strip()
            if query:
                ui.title(f"Details for: {query}")
                ui.font_details(select_fonts(self.fonts, include=query), limit=PREVIEW_LIMIT)
        elif choice == "3":
            self.include = ui.ask("Include text, comma-separated. Empty means all").strip()
        elif choice == "4":
            self.exclude = ui.ask("Exclude text, comma-separated. Empty means none").strip()
        elif choice == "5":
            self.set_destination(ui.ask("Destination directory", default=str(self.destination)))
        elif choice == "6":
            self.overwrite = not self.overwrite
            ui.note(f"Overwrite existing files: {self.overwrite}")
        elif choice == "7":
            self.download(selected)
        elif choice == "8":
            ui.note("Refreshing Nerd Fonts list...")
            self.fonts = self.cli._fetch()
        elif choice == "9":
            self.cli._open_tui(
                destination=self.destination,
                include=self.include,
                exclude=self.exclude,
                overwrite=self.overwrite,
            )
        elif choice == "0":
            ui.note("Bye.")
            return False
        else:
            ui.warning("Unknown option.")
        return True

    def set_destination(self, value: str) -> None:
        value = value.strip()
        if not value:
            return
        path = Path(value).expanduser()
        if path.exists() and not path.is_dir():
            raise UsageError(f"{path} exists and is not a directory.")
        self.destination = path

    def download(self, selected: list[FontDownload]) -> None:
        if not selected:
            self.ui.warning("No fonts matched the current filters.")
            return
        self.cli._download(
            selected,
            title="Download preview",
            destination=self.destination,
            overwrite=self.overwrite,
            yes=False,
            include=self.include,
            exclude=self.exclude,
        )
