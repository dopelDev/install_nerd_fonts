"""Browse, filter and download Nerd Fonts from the official download page.

The public API of :mod:`nerd_fonts.core` is re-exported here, so
``from nerd_fonts import select_fonts`` keeps working.
"""

from __future__ import annotations

from .core import (
    DEFAULT_DESTINATION,
    DEFAULT_TIMEOUT,
    NERD_FONTS_URL,
    PREVIEW_LIMIT,
    FontDownload,
    download_font,
    download_fonts,
    fetch_download_page,
    find_font_details,
    font_matches,
    format_font_detail,
    format_font_preview,
    format_font_row,
    get_font_downloads,
    normalize_pattern,
    parse_font_downloads,
    select_fonts,
    split_patterns,
    summarize_selection,
)

__version__ = "0.2.0"

__all__ = [
    "DEFAULT_DESTINATION",
    "DEFAULT_TIMEOUT",
    "NERD_FONTS_URL",
    "PREVIEW_LIMIT",
    "FontDownload",
    "__version__",
    "download_font",
    "download_fonts",
    "fetch_download_page",
    "find_font_details",
    "font_matches",
    "format_font_detail",
    "format_font_preview",
    "format_font_row",
    "get_font_downloads",
    "normalize_pattern",
    "parse_font_downloads",
    "select_fonts",
    "split_patterns",
    "summarize_selection",
]
