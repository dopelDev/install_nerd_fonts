"""Fetch, parse, filter and download Nerd Fonts archives.

Nothing here writes to the terminal. Callers get return values, the typed errors of
:mod:`nerd_fonts.errors` and progress callbacks, and decide how to show them (the Rich
CLI or the Textual TUI).
"""

from __future__ import annotations

import os
import zipfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ._version import __version__
from .errors import DownloadError, FetchError, InvalidArchiveError, PageFormatError

NERD_FONTS_URL = "https://www.nerdfonts.com/font-downloads"
DEFAULT_TIMEOUT = 30
DEFAULT_DESTINATION = "fonts"
PREVIEW_LIMIT = 12
DEFAULT_RETRIES = 3
DEFAULT_BACKOFF = 1.0
RETRY_STATUSES = (429, 500, 502, 503, 504)
CHUNK_SIZE = 1024 * 1024
PARTIAL_SUFFIX = ".part"
USER_AGENT = f"install-nerd-fonts/{__version__}"

PatternInput = str | int | float | Iterable[str | int | float] | None


@dataclass(frozen=True)
class FontDownload:
    name: str
    url: str
    filename: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "filename": self.filename, "url": self.url}


class DownloadStatus(StrEnum):
    DOWNLOADED = "downloaded"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True)
class DownloadResult:
    font: FontDownload
    path: Path
    status: DownloadStatus
    size: int = 0
    error: str | None = None


@dataclass
class DownloadReport:
    """Outcome of a batch of downloads, in the order they ran."""

    destination: Path
    results: list[DownloadResult] = field(default_factory=list)

    def _having(self, status: DownloadStatus) -> list[DownloadResult]:
        return [result for result in self.results if result.status is status]

    @property
    def downloaded(self) -> list[DownloadResult]:
        return self._having(DownloadStatus.DOWNLOADED)

    @property
    def skipped(self) -> list[DownloadResult]:
        return self._having(DownloadStatus.SKIPPED)

    @property
    def failed(self) -> list[DownloadResult]:
        return self._having(DownloadStatus.FAILED)

    @property
    def paths(self) -> list[Path]:
        """Archives that are on disk now: downloaded or kept."""
        return [r.path for r in self.results if r.status is not DownloadStatus.FAILED]

    @property
    def ok(self) -> bool:
        return not self.failed


ProgressCallback = Callable[[FontDownload, int, int | None], None]
ResultCallback = Callable[[DownloadResult], None]


# --- HTTP -------------------------------------------------------------------------------


def create_session(
    retries: int = DEFAULT_RETRIES,
    backoff: float = DEFAULT_BACKOFF,
) -> requests.Session:
    """Return a session that retries connection errors and 429/5xx answers.

    Retries wait ``backoff * 2 ** (attempt - 1)`` seconds and honour ``Retry-After``.
    """
    retry = Retry(
        total=retries,
        connect=retries,
        read=retries,
        status=retries,
        backoff_factor=backoff,
        status_forcelist=RETRY_STATUSES,
        allowed_methods=frozenset({"GET", "HEAD"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


@contextmanager
def _session_scope(session: requests.Session | None) -> Iterator[requests.Session]:
    """Use the caller's session, or a new one that is closed afterwards."""
    if session is not None:
        yield session
        return
    with create_session() as own_session:
        yield own_session


def describe_request_error(exc: requests.RequestException) -> str:
    """Short, human description of a requests error."""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return f"HTTP {exc.response.status_code} {exc.response.reason or ''}".strip()
    if isinstance(exc, requests.Timeout):
        return "the request timed out"
    if isinstance(exc, requests.ConnectionError):
        return "could not connect"
    return str(exc) or type(exc).__name__


def fetch_download_page(
    url: str = NERD_FONTS_URL,
    timeout: float = DEFAULT_TIMEOUT,
    session: requests.Session | None = None,
) -> str:
    """Return the HTML of the download page, or raise FetchError."""
    with _session_scope(session) as http:
        try:
            response = http.get(url, timeout=timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise FetchError(
                f"Could not fetch {url}: {describe_request_error(exc)}.",
                hint="Check the connection, or try again later.",
            ) from exc
        return response.text


# --- Parsing ----------------------------------------------------------------------------


def _strip_zip_suffix(filename: str) -> str:
    return filename[: -len(".zip")] if filename.lower().endswith(".zip") else filename


def _archive_filename(url: str) -> str | None:
    """File name of a ``.zip`` URL, or None when the URL is not a usable archive.

    The decoded name must be a single path component, so a link such as
    ``..%2F..%2Fevil.zip`` can never write outside the destination directory.
    """
    path = urlparse(url).path
    if not path.lower().endswith(".zip"):
        return None
    name = unquote(PurePosixPath(path).name)
    if "/" in name or "\\" in name or "\x00" in name or not _strip_zip_suffix(name).strip(". "):
        return None
    return name


def parse_font_downloads(html: str, base_url: str = NERD_FONTS_URL) -> list[FontDownload]:
    """Return every distinct ``.zip`` link of the page, sorted by font name."""
    soup = BeautifulSoup(html, "html.parser")
    fonts: dict[str, FontDownload] = {}

    for tag in soup.find_all(href=True):
        href = tag.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        url = urljoin(base_url, href.strip())
        filename = _archive_filename(url)
        if filename is None:
            continue
        fonts.setdefault(
            url, FontDownload(name=_strip_zip_suffix(filename), url=url, filename=filename)
        )

    return sorted(fonts.values(), key=lambda font: font.name.casefold())


def get_font_downloads(
    url: str = NERD_FONTS_URL,
    timeout: float = DEFAULT_TIMEOUT,
    session: requests.Session | None = None,
) -> list[FontDownload]:
    """Fetch and parse the download page; raise PageFormatError if it lists no archive."""
    fonts = parse_font_downloads(
        fetch_download_page(url, timeout=timeout, session=session), base_url=url
    )
    if not fonts:
        raise PageFormatError(
            f"No .zip downloads found on {url}.",
            hint="The page layout may have changed. Check the URL or update install-nerd-fonts.",
        )
    return fonts


# --- Filtering --------------------------------------------------------------------------


def normalize_pattern(value: str) -> str:
    return value.strip().casefold()


def split_patterns(values: PatternInput) -> list[str]:
    """Turn ``"Fira, Mono"``, ``("Fira", "Mono")`` or ``123`` into lower-case patterns."""
    if values is None:
        return []
    raw_values = [values] if isinstance(values, str | int | float) else list(values)

    patterns: list[str] = []
    for value in raw_values:
        for part in str(value).split(","):
            pattern = normalize_pattern(part)
            if pattern and pattern not in patterns:
                patterns.append(pattern)
    return patterns


def font_matches(font: FontDownload, patterns: Iterable[str]) -> bool:
    name = font.name.casefold()
    filename = font.filename.casefold()
    return any(pattern in name or pattern in filename for pattern in patterns)


def select_fonts(
    fonts: Sequence[FontDownload],
    include: PatternInput = None,
    exclude: PatternInput = None,
) -> list[FontDownload]:
    include_patterns = split_patterns(include)
    exclude_patterns = split_patterns(exclude)

    selected = [
        font for font in fonts if not include_patterns or font_matches(font, include_patterns)
    ]
    if exclude_patterns:
        selected = [font for font in selected if not font_matches(font, exclude_patterns)]

    return selected


# --- Text formatting (plain output and the TUI) -----------------------------------------


def format_font_row(
    font: FontDownload,
    index: int | None = None,
    selected: bool | None = None,
) -> str:
    prefix = ""
    if selected is not None:
        prefix = "[x] " if selected else "[ ] "
    if index is not None:
        prefix = f"{prefix}{index:>3}. "

    return f"{prefix}{font.name} ({font.filename})"


def format_font_detail(font: FontDownload) -> str:
    return "\n".join(
        [
            f"Name: {font.name}",
            f"File: {font.filename}",
            f"URL:  {font.url}",
        ]
    )


def format_font_preview(
    fonts: Sequence[FontDownload],
    limit: int = PREVIEW_LIMIT,
    selected: bool | None = None,
) -> str:
    preview_fonts = list(fonts[:limit])
    rows = [
        format_font_row(font, index=index, selected=selected)
        for index, font in enumerate(preview_fonts, start=1)
    ]
    remaining = len(fonts) - len(preview_fonts)
    if remaining > 0:
        rows.append(f"... {remaining} more fonts")
    return "\n".join(rows) if rows else "No fonts matched."


def summarize_selection(
    total_count: int,
    visible_count: int,
    selected_count: int,
    destination: str | Path = DEFAULT_DESTINATION,
    include: PatternInput = None,
    exclude: PatternInput = None,
) -> str:
    include_text = ", ".join(split_patterns(include)) or "all"
    exclude_text = ", ".join(split_patterns(exclude)) or "none"
    return (
        f"Total: {total_count} | Visible: {visible_count} | "
        f"Selected: {selected_count} | Include: {include_text} | "
        f"Exclude: {exclude_text} | Destination: {Path(destination)}"
    )


def find_font_details(
    fonts: Sequence[FontDownload],
    query: PatternInput,
    limit: int = PREVIEW_LIMIT,
) -> str:
    matches = select_fonts(fonts, include=query)
    details = [format_font_detail(font) for font in matches[:limit]]
    remaining = len(matches) - len(details)
    if remaining > 0:
        details.append(f"... {remaining} more matches")
    return "\n\n".join(details) if details else "No fonts matched."


# --- Downloads --------------------------------------------------------------------------


def _output_path(destination: Path, font: FontDownload) -> Path:
    name = PurePosixPath(font.filename).name
    if name != font.filename or "\\" in name or name in {"", ".", ".."}:
        raise DownloadError(font, "unsafe file name")
    return destination / name


def _content_length(response: requests.Response) -> int | None:
    value = response.headers.get("Content-Length", "")
    return int(value) if value.isdigit() else None


def _stream_to_file(
    font: FontDownload,
    target: Path,
    timeout: float,
    session: requests.Session,
    on_progress: ProgressCallback | None,
) -> int:
    with session.get(font.url, stream=True, timeout=timeout) as response:
        response.raise_for_status()
        total = _content_length(response)
        done = 0
        with target.open("wb") as output:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                if not chunk:
                    continue
                output.write(chunk)
                done += len(chunk)
                if on_progress is not None:
                    on_progress(font, done, total)
    return done


def _download_one(
    font: FontDownload,
    destination: Path,
    overwrite: bool,
    timeout: float,
    session: requests.Session,
    on_progress: ProgressCallback | None,
) -> DownloadResult:
    output_path = _output_path(destination, font)
    if output_path.is_file() and not overwrite and zipfile.is_zipfile(output_path):
        return DownloadResult(
            font, output_path, DownloadStatus.SKIPPED, size=output_path.stat().st_size
        )

    partial_path = output_path.with_name(output_path.name + PARTIAL_SUFFIX)
    try:
        destination.mkdir(parents=True, exist_ok=True)
        size = _stream_to_file(font, partial_path, timeout, session, on_progress)
        if not zipfile.is_zipfile(partial_path):
            raise InvalidArchiveError(font, "the server did not send a zip archive")
        os.replace(partial_path, output_path)
    except requests.RequestException as exc:
        raise DownloadError(font, describe_request_error(exc)) from exc
    except OSError as exc:
        raise DownloadError(font, exc.strerror or str(exc)) from exc
    finally:
        # Best effort: the destination itself may be the problem (not a directory).
        with suppress(OSError):
            partial_path.unlink(missing_ok=True)

    return DownloadResult(font, output_path, DownloadStatus.DOWNLOADED, size=size)


def download_font(
    font: FontDownload,
    destination: str | Path = DEFAULT_DESTINATION,
    overwrite: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
    session: requests.Session | None = None,
    on_progress: ProgressCallback | None = None,
) -> Path:
    """Download one archive and return its path.

    The file is written to ``<name>.part`` and renamed only when it is a complete zip
    archive, so an interrupted download never leaves a broken ``.zip`` behind. A valid
    existing archive is kept unless ``overwrite`` is true; an existing file that is not a
    zip archive is replaced. Raises DownloadError (InvalidArchiveError for non-zip data).
    """
    with _session_scope(session) as http:
        result = _download_one(
            font, Path(destination).expanduser(), overwrite, timeout, http, on_progress
        )
    return result.path


def download_fonts(
    fonts: Sequence[FontDownload],
    destination: str | Path = DEFAULT_DESTINATION,
    overwrite: bool = False,
    timeout: float = DEFAULT_TIMEOUT,
    session: requests.Session | None = None,
    on_progress: ProgressCallback | None = None,
    on_result: ResultCallback | None = None,
) -> DownloadReport:
    """Download archives one after another (never in parallel) and report each result.

    A failed font does not stop the others: check ``report.failed``. A KeyboardInterrupt
    stops the batch after removing the partial file of the font in progress.
    """
    destination_path = Path(destination).expanduser()
    report = DownloadReport(destination=destination_path)

    with _session_scope(session) as http:
        for font in fonts:
            try:
                result = _download_one(
                    font, destination_path, overwrite, timeout, http, on_progress
                )
            except DownloadError as exc:
                result = DownloadResult(
                    font,
                    destination_path / PurePosixPath(font.filename).name,
                    DownloadStatus.FAILED,
                    error=exc.reason,
                )
            report.results.append(result)
            if on_result is not None:
                on_result(result)

    return report
