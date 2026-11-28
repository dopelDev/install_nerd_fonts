"""Fire command line interface: ``nerd-fonts <command> [options]``.

Fire builds the commands from :class:`NerdFontsCli` and its docstrings (``--help``);
:mod:`nerd_fonts.ui` draws the output with Rich. Expected failures end with a short
message and an exit code instead of a traceback:

- 0: success
- 1: error (network, download page, downloads)
- 2: usage error (Fire uses 2 as well)
- 130: interrupted with Ctrl+C

Annotations are evaluated at runtime on purpose (no ``from __future__ import
annotations``) because Fire prints them in ``--help``. Options that default to None have
no annotation: Fire would print ``Optional[str | None]``, and it may pass an int, a tuple
or a bool anyway, which the ``*_option`` helpers normalize.
"""

import functools
import platform
from collections.abc import Callable, Sequence
from importlib import metadata
from pathlib import Path
from typing import Any

import fire

from ._version import __version__
from .core import (
    DEFAULT_DESTINATION,
    DEFAULT_TIMEOUT,
    NERD_FONTS_URL,
    PREVIEW_LIMIT,
    DownloadReport,
    FontDownload,
    download_fonts,
    get_font_downloads,
    select_fonts,
    split_patterns,
)
from .errors import ExitCode, NerdFontsError, UsageError
from .ui import Ui, plural

PROGRAM = "nerd-fonts"
FORMATS = ("table", "plain", "json")
TRUE_WORDS = frozenset({"true", "yes", "y", "1", "on", "s", "si", "sí"})
FALSE_WORDS = frozenset({"false", "no", "n", "0", "off"})


# --- Validation of what Fire parsed ---------------------------------------------------
# Fire converts values before they reach the commands: --include=123 arrives as an int,
# --include=Fira,Mono as a tuple and a bare --include as True.


def text_option(value: Any, option: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise UsageError(f"--{option} needs a value, for example --{option}=Fira.")
    if isinstance(value, list | tuple | set):
        return ",".join(str(item) for item in value)
    return str(value)


def required_text(value: Any, option: str) -> str:
    text = text_option(value, option)
    if text is None or not split_patterns(text):
        raise UsageError(f"{option.upper()} must not be empty.")
    return text


def flag_option(value: Any, option: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        word = value.strip().casefold()
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
    raise UsageError(f"--{option} is a yes/no flag, got {value!r}.")


def limit_option(value: Any, option: str = "limit") -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise UsageError(f"--{option} must be a whole number of 1 or more, got {value!r}.")
    return value


def timeout_option(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        raise UsageError(f"--timeout must be a positive number of seconds, got {value!r}.")
    return float(value)


def choice_option(value: Any, option: str, choices: Sequence[str]) -> str:
    text = value.strip().casefold() if isinstance(value, str) else None
    if text not in choices:
        raise UsageError(f"--{option} must be one of {', '.join(choices)}, got {value!r}.")
    return text


def destination_option(value: Any) -> Path:
    if value is None or isinstance(value, bool) or not str(value).strip():
        raise UsageError("--destination needs a directory, for example --destination=fonts.")
    path = Path(str(value)).expanduser()
    if path.exists() and not path.is_dir():
        raise UsageError(f"--destination {path} exists and is not a directory.")
    return path


# --- Commands ---------------------------------------------------------------------------


def _command(method: Callable[..., None]) -> Callable[..., None]:
    """Report expected errors as a message and an exit code instead of a traceback."""

    @functools.wraps(method)
    def wrapper(self: "NerdFontsCli", *args: Any, **kwargs: Any) -> None:
        try:
            method(self, *args, **kwargs)
        except NerdFontsError as exc:
            self._ui.error(str(exc), hint=exc.hint)
            if self._debug:
                self._ui.print_exception()
            raise SystemExit(int(exc.exit_code)) from None
        except KeyboardInterrupt:
            self._ui.warning("Interrupted.")
            raise SystemExit(int(ExitCode.INTERRUPTED)) from None

    return wrapper


class NerdFontsCli:
    """Browse, filter and download Nerd Fonts from nerdfonts.com.

    Global options go after the command, for example: nerd-fonts list --plain

    Args:
        plain: Plain text output: no colours, tables or progress bars.
        timeout: Seconds to wait for each HTTP request (default 30).
        url: Download page to read the font list from.
        debug: Show the traceback of errors.
    """

    def __init__(
        self,
        plain: bool = False,
        timeout: float = DEFAULT_TIMEOUT,
        url: str = NERD_FONTS_URL,
        debug: bool = False,
    ) -> None:
        self._ui = Ui(plain=flag_option(plain, "plain"))
        self._debug = flag_option(debug, "debug")
        self._timeout = timeout_option(timeout)
        self._url = required_text(url, "url")

    # Helpers are private: Fire turns every public attribute into a command.

    def _fetch(self, quiet: bool = False) -> list[FontDownload]:
        if quiet:
            return get_font_downloads(url=self._url, timeout=self._timeout)
        with self._ui.status("Fetching the Nerd Fonts download page..."):
            return get_font_downloads(url=self._url, timeout=self._timeout)

    def _output(self, output: str) -> Ui:
        return self._ui.as_plain() if output == "plain" else self._ui

    def _download(
        self,
        fonts: Sequence[FontDownload],
        *,
        title: str,
        destination: Path,
        overwrite: bool,
        yes: bool,
        dry_run: bool = False,
        include: str | None = None,
        exclude: str | None = None,
    ) -> DownloadReport | None:
        """Preview, confirm, download and report. Returns None when nothing ran."""
        self._ui.download_preview(
            fonts, title=title, destination=destination, include=include, exclude=exclude
        )
        if dry_run:
            self._ui.note("Dry run: nothing was downloaded.")
            return None
        if not yes:
            question = f"Download {plural(len(fonts), 'font')} to {destination}?"
            try:
                accepted = self._ui.confirm(question)
            except EOFError:
                self._ui.line()
                raise UsageError(
                    "No answer to the confirmation: standard input is closed.",
                    hint="Pass --yes to download without asking.",
                ) from None
            if not accepted:
                self._ui.note("Download cancelled.")
                return None

        with self._ui.download_progress(len(fonts)) as progress:
            report = download_fonts(
                fonts,
                destination=destination,
                overwrite=overwrite,
                timeout=self._timeout,
                on_progress=progress.on_progress,
                on_result=progress.on_result,
            )
        self._ui.download_report(report)
        return report

    @staticmethod
    def _check(report: DownloadReport | None) -> None:
        if report is not None and report.failed:
            raise NerdFontsError(
                f"{len(report.failed)} of {len(report.results)} downloads failed.",
                hint="Run the same command again to retry: complete files are kept.",
            )

    def _open_tui(
        self, destination: Path, include: str | None, exclude: str | None, overwrite: bool
    ) -> None:
        from .tui import run_tui

        run_tui(
            destination=destination,
            include=include,
            exclude=exclude,
            overwrite=overwrite,
            url=self._url,
            timeout=self._timeout,
        )

    @_command
    def list(
        self,
        include=None,
        exclude=None,
        names_only: bool = False,
        limit=None,
        format: str = "table",
    ) -> None:
        """List the fonts on the download page.

        Args:
            include: Text a font name or file must contain; comma-separated for several.
            exclude: Text that removes matching fonts; comma-separated for several.
            names_only: Print only the names, one per line (for scripts).
            limit: Show at most this many fonts.
            format: table (default), plain or json.
        """
        include = text_option(include, "include")
        exclude = text_option(exclude, "exclude")
        names_only = flag_option(names_only, "names-only")
        limit = limit_option(limit)
        output = choice_option(format, "format", FORMATS)

        fonts = select_fonts(
            self._fetch(quiet=names_only or output == "json"), include=include, exclude=exclude
        )
        shown = fonts[:limit] if limit else fonts

        if names_only:
            self._ui.font_names(shown)
            return
        if output == "json":
            self._ui.json(
                {
                    "total": len(fonts),
                    "shown": len(shown),
                    "include": split_patterns(include),
                    "exclude": split_patterns(exclude),
                    "fonts": [font.to_dict() for font in shown],
                }
            )
            return

        ui = self._output(output)
        ui.title("Nerd Fonts")
        ui.selection_summary(
            total=len(fonts),
            visible=len(shown),
            selected=len(shown),
            include=include,
            exclude=exclude,
        )
        ui.font_table(shown)
        if len(fonts) > len(shown):
            ui.note(f"... {plural(len(fonts) - len(shown), 'more font')} hidden by --limit.")
        ui.note(f"{plural(len(fonts), 'font')} matched.")

    @_command
    def show(self, query: str, limit: int = PREVIEW_LIMIT, format: str = "table") -> None:
        """Show the name, file and URL of the fonts that match QUERY.

        Args:
            query: Text to look for in names and files; comma-separated for several.
            limit: Show at most this many matches (default 12).
            format: table (default), plain or json.
        """
        query = required_text(query, "query")
        limit = limit_option(limit) or PREVIEW_LIMIT
        output = choice_option(format, "format", FORMATS)

        matches = select_fonts(self._fetch(quiet=output == "json"), include=query)
        if output == "json":
            self._ui.json(
                {
                    "query": split_patterns(query),
                    "total": len(matches),
                    "fonts": [font.to_dict() for font in matches[:limit]],
                }
            )
            return

        ui = self._output(output)
        ui.title(f"Details for: {query}")
        ui.font_details(matches, limit=limit)

    @_command
    def download(
        self,
        include: str,
        exclude=None,
        destination: str = DEFAULT_DESTINATION,
        overwrite: bool = False,
        yes: bool = False,
        dry_run: bool = False,
    ) -> None:
        """Download the fonts whose name or file contains INCLUDE.

        Shows a preview and asks for confirmation first.

        Args:
            include: Text a font must contain; comma-separated for several. Required.
            exclude: Text that removes matching fonts; comma-separated for several.
            destination: Directory for the .zip files; created when missing.
            overwrite: Download again the archives that already exist.
            yes: Do not ask for confirmation.
            dry_run: Show what would be downloaded, then stop.
        """
        include = required_text(include, "include")
        exclude = text_option(exclude, "exclude")
        target = destination_option(destination)
        overwrite = flag_option(overwrite, "overwrite")
        yes = flag_option(yes, "yes")
        dry_run = flag_option(dry_run, "dry-run")

        fonts = select_fonts(self._fetch(), include=include, exclude=exclude)
        if not fonts:
            raise NerdFontsError(
                f"No fonts match {include!r}"
                + (f" after excluding {exclude!r}." if exclude else "."),
                hint="Run 'nerd-fonts list' to see the available names.",
            )
        report = self._download(
            fonts,
            title="Download preview",
            destination=target,
            overwrite=overwrite,
            yes=yes,
            dry_run=dry_run,
            include=include,
            exclude=exclude,
        )
        self._check(report)

    @_command
    def download_all(
        self,
        exclude=None,
        destination: str = DEFAULT_DESTINATION,
        overwrite: bool = False,
        yes: bool = False,
        dry_run: bool = False,
    ) -> None:
        """Download every font on the page, except the excluded ones.

        Shows a preview and asks for confirmation first. Also available as download-all.

        Args:
            exclude: Text that removes matching fonts; comma-separated for several.
            destination: Directory for the .zip files; created when missing.
            overwrite: Download again the archives that already exist.
            yes: Do not ask for confirmation.
            dry_run: Show what would be downloaded, then stop.
        """
        exclude = text_option(exclude, "exclude")
        target = destination_option(destination)
        overwrite = flag_option(overwrite, "overwrite")
        yes = flag_option(yes, "yes")
        dry_run = flag_option(dry_run, "dry-run")

        fonts = select_fonts(self._fetch(), exclude=exclude)
        if not fonts:
            raise NerdFontsError(f"Every font was excluded by {exclude!r}.")
        report = self._download(
            fonts,
            title="Download all preview",
            destination=target,
            overwrite=overwrite,
            yes=yes,
            dry_run=dry_run,
            exclude=exclude,
        )
        self._check(report)

    @_command
    def menu(
        self,
        destination: str = DEFAULT_DESTINATION,
        include=None,
        exclude=None,
        overwrite: bool = False,
    ) -> None:
        """Interactive menu: set filters, preview and download step by step.

        Args:
            destination: Initial directory for the .zip files.
            include: Initial include filter; comma-separated for several.
            exclude: Initial exclude filter; comma-separated for several.
            overwrite: Start with overwriting of existing archives turned on.
        """
        from .menu import InteractiveMenu

        InteractiveMenu(
            self,
            destination=destination_option(destination),
            include=text_option(include, "include"),
            exclude=text_option(exclude, "exclude"),
            overwrite=flag_option(overwrite, "overwrite"),
        ).run()

    @_command
    def tui(
        self,
        destination: str = DEFAULT_DESTINATION,
        include=None,
        exclude=None,
        overwrite: bool = False,
    ) -> None:
        """Open the Textual interface to pick fonts from a checklist.

        Args:
            destination: Initial directory for the .zip files.
            include: Initial include filter; comma-separated for several.
            exclude: Initial exclude filter; comma-separated for several.
            overwrite: Download again the archives that already exist.
        """
        self._open_tui(
            destination=destination_option(destination),
            include=text_option(include, "include"),
            exclude=text_option(exclude, "exclude"),
            overwrite=flag_option(overwrite, "overwrite"),
        )

    @_command
    def version(self) -> None:
        """Show the version of install-nerd-fonts and of the libraries it uses."""
        parts = [f"Python {platform.python_version()}"]
        for package in ("fire", "rich", "textual", "requests"):
            try:
                parts.append(f"{package} {metadata.version(package)}")
            except metadata.PackageNotFoundError:
                continue
        self._ui.line(f"install-nerd-fonts {__version__} ({', '.join(parts)})")


def _exit_status(code: object) -> int:
    if code is None:
        return int(ExitCode.OK)
    if isinstance(code, int):
        return code
    return int(ExitCode.ERROR)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return its exit code; ``argv`` defaults to ``sys.argv[1:]``."""
    try:
        fire.Fire(NerdFontsCli, command=None if argv is None else list(argv), name=PROGRAM)
    except SystemExit as exc:
        return _exit_status(exc.code)
    except NerdFontsError as exc:
        # Raised while Fire builds NerdFontsCli, for example by an invalid --timeout.
        Ui().error(str(exc), hint=exc.hint)
        return int(exc.exit_code)
    except KeyboardInterrupt:
        Ui().warning("Interrupted.")
        return int(ExitCode.INTERRUPTED)
    return int(ExitCode.OK)
