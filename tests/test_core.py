"""Tests for the download-page parser, the filters and the download helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
import requests

from nerd_fonts import (
    NERD_FONTS_URL,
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
    parse_font_downloads,
    select_fonts,
    split_patterns,
    summarize_selection,
)

RELEASE_URL = "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.4.0"


def make_font(name: str) -> FontDownload:
    filename = f"{name}.zip"
    return FontDownload(name=name, url=f"{RELEASE_URL}/{filename}", filename=filename)


def by_filename(fonts: list[FontDownload], filename: str) -> FontDownload:
    return next(font for font in fonts if font.filename == filename)


class TestParseFontDownloads:
    def test_lists_each_zip_link_once_sorted_by_name(self, sample_fonts):
        assert [font.filename for font in sample_fonts] == [
            "FiraCode.zip",
            "FiraMono.zip",
            "Hack.zip",
            "JetBrainsMono.zip",
            "Meslo.ZIP",
            "Nerd Font Symbols.zip",
            "UbuntuMonoPropo.zip",
        ]

    def test_names_drop_the_zip_extension(self, sample_fonts):
        assert by_filename(sample_fonts, "FiraCode.zip").name == "FiraCode"

    def test_resolves_relative_links_against_the_page_url(self, sample_fonts):
        font = by_filename(sample_fonts, "JetBrainsMono.zip")
        assert font.url == "https://www.nerdfonts.com/releases/JetBrainsMono.zip"

    def test_decodes_percent_encoded_file_names(self, sample_fonts):
        font = by_filename(sample_fonts, "Nerd Font Symbols.zip")
        assert font.name == "Nerd Font Symbols"
        assert font.url.endswith("/Nerd%20Font%20Symbols.zip")

    def test_keeps_the_query_string_in_the_url_only(self, sample_fonts):
        font = by_filename(sample_fonts, "Meslo.ZIP")
        assert font.url.endswith("/Meslo.ZIP?raw=true")

    @pytest.mark.xfail(strict=True, reason="the .zip suffix is removed case-sensitively")
    def test_names_drop_an_upper_case_zip_extension(self, sample_fonts):
        assert by_filename(sample_fonts, "Meslo.ZIP").name == "Meslo"

    def test_page_without_zip_links_gives_an_empty_list(self):
        html = '<html><body><a href="/about">About</a></body></html>'
        assert parse_font_downloads(html) == []


class TestFetching:
    def test_fetch_download_page_returns_the_html(self, http_mock):
        http_mock.get(NERD_FONTS_URL, body="<html>ok</html>")
        assert fetch_download_page() == "<html>ok</html>"

    def test_fetch_download_page_raises_on_http_errors(self, http_mock):
        http_mock.get(NERD_FONTS_URL, status=503)
        with pytest.raises(requests.HTTPError):
            fetch_download_page()

    def test_get_font_downloads_parses_the_fetched_page(self, http_mock, download_page_html):
        http_mock.get(NERD_FONTS_URL, body=download_page_html)
        assert len(get_font_downloads()) == 7

    def test_unregistered_urls_never_reach_the_network(self):
        with pytest.raises(requests.ConnectionError):
            requests.get(NERD_FONTS_URL, timeout=5)


class TestPatterns:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (None, []),
            ("", []),
            ("Fira", ["fira"]),
            (" Fira , ,MONO ", ["fira", "mono"]),
            (("Fira", "Mono"), ["fira", "mono"]),
            (["Fira,Hack", "Mono"], ["fira", "hack", "mono"]),
        ],
    )
    def test_split_patterns(self, value, expected):
        assert split_patterns(value) == expected

    @pytest.mark.xfail(strict=True, raises=TypeError, reason="Fire turns --include=123 into int")
    def test_split_patterns_accepts_numbers(self):
        assert split_patterns(123) == ["123"]

    def test_font_matches_name_or_file_name(self):
        font = make_font("FiraCode")
        assert font_matches(font, ["fira"])
        assert font_matches(font, ["code.zip"])
        assert not font_matches(font, ["hack"])


class TestSelectFonts:
    def test_without_filters_returns_every_font(self, sample_fonts):
        assert select_fonts(sample_fonts) == sample_fonts

    def test_include_is_case_insensitive(self, sample_fonts):
        names = [font.name for font in select_fonts(sample_fonts, include="FIRA")]
        assert names == ["FiraCode", "FiraMono"]

    def test_include_accepts_several_patterns(self, sample_fonts):
        names = [font.name for font in select_fonts(sample_fonts, include="hack, ubuntu")]
        assert names == ["Hack", "UbuntuMonoPropo"]

    def test_exclude_removes_matches(self, sample_fonts):
        names = [font.name for font in select_fonts(sample_fonts, exclude="mono")]
        assert "FiraMono" not in names
        assert "JetBrainsMono" not in names
        assert "UbuntuMonoPropo" not in names
        assert "FiraCode" in names

    def test_include_and_exclude_combine(self, sample_fonts):
        names = [font.name for font in select_fonts(sample_fonts, include="fira", exclude="mono")]
        assert names == ["FiraCode"]

    def test_no_match_gives_an_empty_list(self, sample_fonts):
        assert select_fonts(sample_fonts, include="does-not-exist") == []


class TestFormatting:
    def test_format_font_row_variants(self):
        font = make_font("FiraCode")
        assert format_font_row(font) == "FiraCode (FiraCode.zip)"
        assert format_font_row(font, index=3) == "  3. FiraCode (FiraCode.zip)"
        assert format_font_row(font, selected=True) == "[x] FiraCode (FiraCode.zip)"
        assert format_font_row(font, index=1, selected=False) == "[ ]   1. FiraCode (FiraCode.zip)"

    def test_format_font_detail(self):
        font = make_font("Hack")
        assert format_font_detail(font) == (
            f"Name: Hack\nFile: Hack.zip\nURL:  {RELEASE_URL}/Hack.zip"
        )

    def test_format_font_preview_limits_rows(self, sample_fonts):
        preview = format_font_preview(sample_fonts, limit=2, selected=True)
        assert preview.splitlines() == [
            "[x]   1. FiraCode (FiraCode.zip)",
            "[x]   2. FiraMono (FiraMono.zip)",
            "... 5 more fonts",
        ]

    def test_format_font_preview_without_fonts(self):
        assert format_font_preview([]) == "No fonts matched."

    def test_summarize_selection_defaults(self):
        summary = summarize_selection(total_count=7, visible_count=2, selected_count=1)
        assert summary == (
            "Total: 7 | Visible: 2 | Selected: 1 | Include: all | Exclude: none | Destination: ."
        )

    def test_summarize_selection_with_filters(self):
        summary = summarize_selection(
            total_count=7,
            visible_count=1,
            selected_count=1,
            destination=Path("fonts"),
            include="Fira, Hack",
            exclude=("Mono",),
        )
        assert summary.endswith("Include: fira, hack | Exclude: mono | Destination: fonts")

    def test_find_font_details(self, sample_fonts):
        details = find_font_details(sample_fonts, query="fira")
        assert details.split("\n\n")[0].startswith("Name: FiraCode")
        assert "Name: FiraMono" in details

    def test_find_font_details_limit_and_no_match(self, sample_fonts):
        assert find_font_details(sample_fonts, query="fira", limit=1).endswith("... 1 more matches")
        assert find_font_details(sample_fonts, query="nothing") == "No fonts matched."


class TestDownloads:
    def test_download_font_creates_the_destination(self, tmp_path, http_mock):
        font = make_font("FiraCode")
        http_mock.get(font.url, body=b"PK\x03\x04fira")
        destination = tmp_path / "a" / "b"

        path = download_font(font, destination=destination)

        assert path == destination / "FiraCode.zip"
        assert path.read_bytes() == b"PK\x03\x04fira"

    def test_existing_files_are_kept_without_overwrite(self, tmp_path):
        font = make_font("Hack")
        existing = tmp_path / "Hack.zip"
        existing.write_bytes(b"old")

        # No URL is registered: a request would raise ConnectionError.
        assert download_font(font, destination=tmp_path) == existing
        assert existing.read_bytes() == b"old"

    def test_overwrite_downloads_again(self, tmp_path, http_mock):
        font = make_font("Hack")
        (tmp_path / "Hack.zip").write_bytes(b"old")
        http_mock.get(font.url, body=b"new")

        path = download_font(font, destination=tmp_path, overwrite=True)

        assert path.read_bytes() == b"new"

    def test_http_errors_raise_without_creating_a_file(self, tmp_path, http_mock):
        font = make_font("Hack")
        http_mock.get(font.url, status=404)

        with pytest.raises(requests.HTTPError):
            download_font(font, destination=tmp_path)
        assert not (tmp_path / "Hack.zip").exists()

    def test_download_fonts_returns_paths_in_order(self, tmp_path, http_mock):
        fonts = [make_font("Hack"), make_font("FiraCode")]
        for font in fonts:
            http_mock.get(font.url, body=font.name.encode())

        paths = download_fonts(fonts, destination=tmp_path)

        assert paths == [tmp_path / "Hack.zip", tmp_path / "FiraCode.zip"]
