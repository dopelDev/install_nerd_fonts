"""Errors the CLI reports as a short message and an exit code, without a traceback."""

from __future__ import annotations

from enum import IntEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .core import FontDownload


class ExitCode(IntEnum):
    OK = 0
    ERROR = 1
    USAGE = 2
    INTERRUPTED = 130


class NerdFontsError(Exception):
    """Base class: an expected failure with a message for the user."""

    exit_code: ExitCode = ExitCode.ERROR

    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint


class UsageError(NerdFontsError):
    """Invalid command line input."""

    exit_code = ExitCode.USAGE


class FetchError(NerdFontsError):
    """The download page could not be fetched."""


class PageFormatError(NerdFontsError):
    """The download page has no font archives; its layout may have changed."""


class DownloadError(NerdFontsError):
    """A font archive could not be downloaded or saved."""

    def __init__(self, font: FontDownload, reason: str) -> None:
        super().__init__(f"{font.filename}: {reason}")
        self.font = font
        self.reason = reason


class InvalidArchiveError(DownloadError):
    """The downloaded file is not a zip archive."""
