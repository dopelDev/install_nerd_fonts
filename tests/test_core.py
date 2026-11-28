"""Tests for fetching and parsing the download page, the filters and the text helpers."""

from __future__ import annotations

from pathlib import Path

import pytest
import requests

from nerd_fonts import (
    NERD_FONTS_URL,
    FetchError,
    FontDownload,
    PageFormatError,
    create_session,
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
from nerd_fonts.core import USER_AGENT, describe_request_error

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

    def test_names_drop_an_upper_case_zip_extension(self, sample_fonts):
        assert by_filename(sample_fonts, "Meslo.ZIP").name == "Meslo"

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

    @pytest.mark.parametrize(
        "href",
        [
            "/x/..%2F..%2Fevil.zip",
            "/x/%2Fetc%2Fevil.zip",
            "/x/..%5Cevil.zip",
            "/x/.zip",
            "/x/..zip",
            "/x/evil%00.zip",
        ],
    )
    def test_skips_links_whose_file_name_could_escape_the_destination(self, href):
        html = f'<a href="{href}">bad</a><a href="/x/Good.zip">good</a>'
        assert [font.filename for font in parse_font_downloads(html)] == ["Good.zip"]

    def test_page_without_zip_links_gives_an_empty_list(self):
        html = '<html><body><a href="/about">About</a><a href=" ">blank</a></body></html>'
        assert parse_font_downloads(html) == []

    def test_to_dict(self):
        font = make_font("Hack")
        assert font.to_dict() == {"name": "Hack", "filename": "Hack.zip", "url": font.url}


class TestFetching:
    def test_fetch_download_page_returns_the_html(self, http_mock):
        http_mock.get(NERD_FONTS_URL, body="<html>ok</html>")
        assert fetch_download_page() == "<html>ok</html>"

    def test_requests_identify_the_tool(self, http_mock):
        http_mock.get(NERD_FONTS_URL, body="ok")
        fetch_download_page()
        assert http_mock.calls[0].request.headers["User-Agent"] == USER_AGENT

    def test_http_errors_become_fetch_errors(self, http_mock):
        http_mock.get(NERD_FONTS_URL, status=404)
        with pytest.raises(FetchError, match="HTTP 404 Not Found") as error:
            fetch_download_page()
        assert error.value.hint

    def test_connection_errors_become_fetch_errors(self, http_mock):
        http_mock.get(NERD_FONTS_URL, body=requests.ConnectionError("refused"))
        with pytest.raises(FetchError, match="could not connect"):
            fetch_download_page()

    def test_server_errors_are_retried(self, http_mock):
        # Responses registered for the same URL are served in order.
        http_mock.get(NERD_FONTS_URL, status=503)
        http_mock.get(NERD_FONTS_URL, status=429)
        http_mock.get(NERD_FONTS_URL, body="<html>third time lucky</html>")

        with create_session(retries=3, backoff=0) as session:
            assert fetch_download_page(session=session) == "<html>third time lucky</html>"
        assert len(http_mock.calls) == 3

    def test_retries_give_up_with_a_fetch_error(self, http_mock):
        http_mock.get(NERD_FONTS_URL, status=503)
        with create_session(retries=2, backoff=0) as session, pytest.raises(FetchError):
            fetch_download_page(session=session)
        assert len(http_mock.calls) == 3

    def test_get_font_downloads_parses_the_fetched_page(self, http_mock, download_page_html):
        http_mock.get(NERD_FONTS_URL, body=download_page_html)
        assert len(get_font_downloads()) == 7

    def test_a_page_without_archives_is_reported(self, http_mock):
        http_mock.get(NERD_FONTS_URL, body="<html><a href='/about'>About</a></html>")
        with pytest.raises(PageFormatError, match=r"No \.zip downloads"):
            get_font_downloads()

    def test_unregistered_urls_never_reach_the_network(self):
        with pytest.raises(requests.ConnectionError):
            requests.get(NERD_FONTS_URL, timeout=5)

    @pytest.mark.parametrize(
        ("error", "expected"),
        [
            (requests.Timeout("slow"), "the request timed out"),
            (requests.ConnectionError("down"), "could not connect"),
            (requests.TooManyRedirects("loop"), "loop"),
            (requests.RequestException(), "RequestException"),
        ],
    )
    def test_describe_request_error(self, error, expected):
        assert describe_request_error(error) == expected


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
            ("fira,FIRA, Fira", ["fira"]),
            (123, ["123"]),
            (1.5, ["1.5"]),
        ],
    )
    def test_split_patterns(self, value, expected):
        assert split_patterns(value) == expected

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
        assert names == ["FiraCode", "Hack", "Meslo", "Nerd Font Symbols"]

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
            "Total: 7 | Visible: 2 | Selected: 1 | Include: all | Exclude: none | "
            "Destination: fonts"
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
