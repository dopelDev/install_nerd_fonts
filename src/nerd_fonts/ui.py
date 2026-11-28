"""Terminal output of the CLI, drawn with Rich.

Two styles:

- rich: colours, tables, panels, a spinner and progress bars, used when stdout is a
  terminal;
- plain: simple text lines without colour or wrapping, used with ``--plain`` and when the
  output goes to a pipe or a file.

Errors and warnings go to stderr. JSON output is always plain.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Protocol

from rich import box
from rich.console import Console
from rich.markup import escape
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TaskID,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.table import Table
from rich.text import Text

from .core import (
    PREVIEW_LIMIT,
    DownloadReport,
    DownloadResult,
    DownloadStatus,
    FontDownload,
    PatternInput,
    format_font_detail,
    format_font_preview,
    split_patterns,
)

YES_ANSWERS = frozenset({"y", "yes", "s", "si", "sí"})


def plural(count: int, noun: str) -> str:
    """``plural(1, "font")`` is "1 font"; ``plural(3, "font")`` is "3 fonts"."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def human_size(size: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(size)
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    return f"{value:.0f} B" if index == 0 else f"{value:.1f} {units[index]}"


def summary_text(
    *,
    total: int,
    visible: int,
    selected: int,
    destination: str | Path | None = None,
    include: PatternInput = None,
    exclude: PatternInput = None,
) -> list[tuple[str, str]]:
    parts = [
        ("Total", str(total)),
        ("Visible", str(visible)),
        ("Selected", str(selected)),
        ("Include", ", ".join(split_patterns(include)) or "all"),
        ("Exclude", ", ".join(split_patterns(exclude)) or "none"),
    ]
    if destination is not None:
        parts.append(("Destination", str(Path(destination))))
    return parts


class DownloadProgress(Protocol):
    def on_progress(self, font: FontDownload, done: int, total: int | None) -> None: ...

    def on_result(self, result: DownloadResult) -> None: ...


class Ui:
    """Everything the CLI prints goes through this object."""

    def __init__(
        self,
        plain: bool = False,
        console: Console | None = None,
        error_console: Console | None = None,
    ) -> None:
        self.console = console if console is not None else Console(highlight=False)
        self.error_console = (
            error_console if error_console is not None else Console(stderr=True, highlight=False)
        )
        self.rich = not plain and self.console.is_terminal

    def as_plain(self) -> Ui:
        """A plain-text view that writes to the same consoles."""
        return Ui(plain=True, console=self.console, error_console=self.error_console)

    # --- Text -----------------------------------------------------------------------

    def line(self, text: str = "") -> None:
        """Print text as it is: no markup, highlighting, emoji codes or wrapping."""
        self.console.print(text, markup=False, highlight=False, emoji=False, soft_wrap=True)

    def note(self, message: str) -> None:
        if self.rich:
            self.console.print(Text(message, style="dim"))
        else:
            self.line(message)

    def success(self, message: str) -> None:
        if self.rich:
            self.console.print(Text(message, style="bold green"))
        else:
            self.line(message)

    def warning(self, message: str) -> None:
        if self.rich:
            self.error_console.print(Text(message, style="yellow"))
        else:
            self.error_console.print(
                f"warning: {message}", markup=False, highlight=False, emoji=False, soft_wrap=True
            )

    def error(self, message: str, hint: str | None = None) -> None:
        if self.rich:
            body = Text(message)
            if hint:
                body.append(f"\n{hint}", style="dim")
            self.error_console.print(
                Panel(body, title="Error", title_align="left", border_style="red", expand=False)
            )
            return
        for text in (f"error: {message}", f"hint: {hint}" if hint else None):
            if text:
                self.error_console.print(
                    text, markup=False, highlight=False, emoji=False, soft_wrap=True
                )

    def print_exception(self) -> None:
        self.error_console.print_exception()

    def json(self, data: Any) -> None:
        self.line(json.dumps(data, indent=2, ensure_ascii=False))

    def title(self, text: str) -> None:
        if self.rich:
            self.console.rule(Text(text, style="bold magenta"))
        else:
            self.line(f"\n{text}")
            self.line("-" * len(text))

    def selection_summary(
        self,
        *,
        total: int,
        visible: int,
        selected: int,
        destination: str | Path | None = None,
        include: PatternInput = None,
        exclude: PatternInput = None,
    ) -> None:
        parts = summary_text(
            total=total,
            visible=visible,
            selected=selected,
            destination=destination,
            include=include,
            exclude=exclude,
        )
        if not self.rich:
            self.line(" | ".join(f"{key}: {value}" for key, value in parts))
            return
        text = Text()
        for index, (key, value) in enumerate(parts):
            if index:
                text.append("  ·  ", style="dim")
            text.append(f"{key} ", style="dim")
            text.append(value, style="bold")
        self.console.print(text)

    # --- Fonts ----------------------------------------------------------------------

    def font_names(self, fonts: Sequence[FontDownload]) -> None:
        for font in fonts:
            self.line(font.name)

    def font_table(self, fonts: Sequence[FontDownload], *, show_url: bool = True) -> None:
        if not self.rich:
            self.line()
            for index, font in enumerate(fonts, start=1):
                self.line(f"{index:>3}. {font.name}")
                self.line(f"     file: {font.filename}")
                if show_url:
                    self.line(f"     url:  {font.url}")
            return
        if show_url:
            # One line per font: the URL column takes the width left by the other columns
            # and long URLs end in "…" (show, --format=json and --plain print them in full).
            table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan", expand=True)
            table.add_column("#", justify="right", style="dim", no_wrap=True)
            table.add_column("Name", style="bold", no_wrap=True, overflow="ellipsis")
            table.add_column("File", style="green", no_wrap=True, overflow="ellipsis")
            table.add_column("URL", style="blue", no_wrap=True, overflow="ellipsis", ratio=1)
        else:
            table = Table(box=box.SIMPLE_HEAVY, header_style="bold cyan")
            table.add_column("#", justify="right", style="dim", no_wrap=True)
            table.add_column("Name", style="bold", overflow="fold")
            table.add_column("File", style="green", overflow="fold")
        for index, font in enumerate(fonts, start=1):
            cells = [Text(str(index)), Text(font.name), Text(font.filename)]
            if show_url:
                cells.append(Text(font.url))
            table.add_row(*cells)
        self.console.print(table)

    def font_details(self, fonts: Sequence[FontDownload], limit: int = PREVIEW_LIMIT) -> None:
        shown = list(fonts[:limit])
        remaining = len(fonts) - len(shown)
        if not self.rich:
            blocks = [format_font_detail(font) for font in shown]
            if remaining > 0:
                blocks.append(f"... {remaining} more matches")
            self.line("\n\n".join(blocks) if blocks else "No fonts matched.")
            return
        if not shown:
            self.note("No fonts matched.")
            return
        for font in shown:
            body = Table.grid(padding=(0, 2))
            body.add_column(style="dim")
            body.add_column()
            body.add_row("File", Text(font.filename, style="green"))
            body.add_row("URL", Text(font.url, style="blue"))
            self.console.print(
                Panel(
                    body,
                    title=Text(font.name, style="bold"),
                    title_align="left",
                    border_style="cyan",
                    expand=False,
                )
            )
        if remaining > 0:
            self.note(f"... {remaining} more matches")

    def download_preview(
        self,
        fonts: Sequence[FontDownload],
        *,
        title: str,
        destination: Path,
        include: PatternInput = None,
        exclude: PatternInput = None,
        limit: int = PREVIEW_LIMIT,
    ) -> None:
        self.title(title)
        self.selection_summary(
            total=len(fonts),
            visible=len(fonts),
            selected=len(fonts),
            destination=destination,
            include=include,
            exclude=exclude,
        )
        if not self.rich:
            self.line()
            self.line(format_font_preview(fonts, limit=limit, selected=True))
            return
        self.font_table(fonts[:limit], show_url=False)
        if len(fonts) > limit:
            self.note(f"... {len(fonts) - limit} more fonts")

    # --- Questions ------------------------------------------------------------------

    def ask(self, prompt: str, default: str = "") -> str:
        """Read one line from stdin. Raises EOFError when stdin is closed."""
        if self.rich:
            text = Text(prompt, style="bold")
            if default:
                text.append(f" [{default}]", style="dim")
            text.append(": ")
            return self.console.input(text)
        shown = f"{prompt} [{default}]: " if default else f"{prompt}: "
        return input(shown)

    def confirm(self, question: str, default: bool = False) -> bool:
        """Yes/no question; also accepts s/si/sí. Raises EOFError when stdin is closed."""
        answer = self.ask(f"{question} [{'Y/n' if default else 'y/N'}]").strip().casefold()
        if not answer:
            return default
        return answer in YES_ANSWERS

    def menu(self, options: Sequence[tuple[str, str]], *, overwrite: bool) -> None:
        if not self.rich:
            self.line(f"Overwrite existing files: {overwrite}")
            self.line()
            for key, label in options:
                self.line(f"{key}. {label}")
            return
        self.note(f"Overwrite existing files: {'yes' if overwrite else 'no'}")
        table = Table(box=box.ROUNDED, show_header=False, border_style="cyan")
        table.add_column(style="bold yellow", justify="right")
        table.add_column()
        for key, label in options:
            table.add_row(key, Text(label))
        self.console.print(table)

    # --- Long operations ------------------------------------------------------------

    @contextmanager
    def status(self, message: str) -> Iterator[None]:
        """Spinner while something runs (rich style only)."""
        if not self.rich:
            yield
            return
        with self.console.status(Text(message), spinner="dots"):
            yield

    @contextmanager
    def download_progress(self, total_fonts: int) -> Iterator[DownloadProgress]:
        if not self.rich:
            yield PlainDownloadProgress(self)
            return
        progress = Progress(
            TextColumn("{task.description}"),
            BarColumn(bar_width=None),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            console=self.console,
            expand=True,
        )
        with progress:
            yield RichDownloadProgress(progress, total_fonts)

    def download_report(self, report: DownloadReport) -> None:
        counts = (
            f"{len(report.downloaded)} downloaded, {len(report.skipped)} already present, "
            f"{len(report.failed)} failed"
        )
        if not self.rich:
            self.line(
                f"\nDownloaded or kept {len(report.paths)} files in {report.destination} "
                f"({counts})."
            )
            return
        if report.failed:
            table = Table(box=box.SIMPLE, header_style="bold red", title="Failed downloads")
            table.add_column("File", overflow="fold")
            table.add_column("Reason", overflow="fold")
            for result in report.failed:
                table.add_row(Text(result.font.filename), Text(result.error or "unknown error"))
            self.console.print(table)
        style = "bold green" if report.ok else "bold yellow"
        self.console.print(Text(f"{counts} → {report.destination}", style=style))


class PlainDownloadProgress:
    """One line per finished font; the path comes first so scripts can cut it."""

    def __init__(self, ui: Ui) -> None:
        self._ui = ui

    def on_progress(self, font: FontDownload, done: int, total: int | None) -> None:
        return None

    def on_result(self, result: DownloadResult) -> None:
        if result.status is DownloadStatus.DOWNLOADED:
            self._ui.line(f"downloaded  {result.path}  ({human_size(result.size)})")
        elif result.status is DownloadStatus.SKIPPED:
            self._ui.line(f"kept        {result.path}  (already present)")
        else:
            self._ui.line(f"failed      {result.font.filename}: {result.error}")


class RichDownloadProgress:
    """A progress bar per font, labelled with its position in the batch.

    Task descriptions are Rich markup, so every file name is escaped.
    """

    def __init__(self, progress: Progress, total_fonts: int) -> None:
        self._progress = progress
        self._total_fonts = total_fonts
        self._finished = 0
        self._tasks: dict[str, TaskID] = {}

    def on_progress(self, font: FontDownload, done: int, total: int | None) -> None:
        task = self._tasks.get(font.url)
        if task is None:
            label = escape(f"[{self._finished + 1}/{self._total_fonts}] {font.filename}")
            task = self._progress.add_task(label, total=total)
            self._tasks[font.url] = task
        self._progress.update(task, completed=done, total=total)

    def on_result(self, result: DownloadResult) -> None:
        self._finished += 1
        task = self._tasks.get(result.font.url)
        name = escape(result.font.filename)
        if result.status is DownloadStatus.DOWNLOADED:
            description = f"[green]✓ {name}[/green]"
            if task is None:
                self._progress.console.print(description)
            else:
                self._progress.update(
                    task, description=description, completed=result.size, total=result.size
                )
        elif result.status is DownloadStatus.SKIPPED:
            self._progress.console.print(f"[dim]= {name} (already present)[/dim]")
        else:
            description = f"[red]✗ {name}: {escape(result.error or 'failed')}[/red]"
            if task is None:
                self._progress.console.print(description)
            else:
                self._progress.update(task, description=description)
