"""Tests for the download helpers: atomic writes, zip validation, progress and reports."""

from __future__ import annotations

import io
import zipfile

import pytest
import requests

from nerd_fonts import (
    DownloadError,
    DownloadStatus,
    FontDownload,
    InvalidArchiveError,
    download_font,
    download_fonts,
)

RELEASE_URL = "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.4.0"


def make_font(name: str, filename: str | None = None) -> FontDownload:
    filename = filename or f"{name}.zip"
    return FontDownload(name=name, url=f"{RELEASE_URL}/{filename}", filename=filename)


def zip_bytes(member: str = "Font-Regular.ttf", data: bytes = b"glyphs") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(member, data)
    return buffer.getvalue()


def leftovers(directory) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


class TestDownloadFont:
    def test_creates_the_destination_and_writes_the_archive(self, tmp_path, http_mock):
        font = make_font("FiraCode")
        body = zip_bytes()
        http_mock.get(font.url, body=body)
        destination = tmp_path / "a" / "b"

        path = download_font(font, destination=destination)

        assert path == destination / "FiraCode.zip"
        assert path.read_bytes() == body
        assert leftovers(destination) == ["FiraCode.zip"]

    def test_expands_the_home_directory(self, tmp_path, http_mock, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path))
        font = make_font("Hack")
        http_mock.get(font.url, body=zip_bytes())

        assert download_font(font, destination="~/fonts") == tmp_path / "fonts" / "Hack.zip"

    def test_keeps_a_valid_existing_archive(self, tmp_path):
        font = make_font("Hack")
        existing = tmp_path / "Hack.zip"
        existing.write_bytes(zip_bytes(data=b"old"))

        # No URL is registered: a request would raise ConnectionError.
        assert download_font(font, destination=tmp_path) == existing
        assert zipfile.ZipFile(existing).read("Font-Regular.ttf") == b"old"

    def test_replaces_an_existing_file_that_is_not_a_zip(self, tmp_path, http_mock):
        font = make_font("Hack")
        (tmp_path / "Hack.zip").write_bytes(b"half a download")
        http_mock.get(font.url, body=zip_bytes(data=b"new"))

        path = download_font(font, destination=tmp_path)

        assert zipfile.ZipFile(path).read("Font-Regular.ttf") == b"new"

    def test_overwrite_downloads_a_valid_archive_again(self, tmp_path, http_mock):
        font = make_font("Hack")
        (tmp_path / "Hack.zip").write_bytes(zip_bytes(data=b"old"))
        http_mock.get(font.url, body=zip_bytes(data=b"new"))

        path = download_font(font, destination=tmp_path, overwrite=True)

        assert zipfile.ZipFile(path).read("Font-Regular.ttf") == b"new"

    def test_http_errors_leave_no_file(self, tmp_path, http_mock):
        font = make_font("Hack")
        http_mock.get(font.url, status=404)

        with pytest.raises(DownloadError, match=r"Hack\.zip: HTTP 404 Not Found"):
            download_font(font, destination=tmp_path)
        assert leftovers(tmp_path) == []

    def test_a_broken_transfer_leaves_no_partial_file(self, tmp_path, http_mock, monkeypatch):
        font = make_font("Hack")
        http_mock.get(font.url, body=zip_bytes())

        def broken_iter_content(self, chunk_size=1, decode_unicode=False):
            yield b"PK\x03\x04 the first chunk"
            raise requests.exceptions.ChunkedEncodingError("connection broken")

        monkeypatch.setattr(requests.Response, "iter_content", broken_iter_content)

        with pytest.raises(DownloadError):
            download_font(font, destination=tmp_path)
        assert leftovers(tmp_path) == []

    def test_an_interrupted_transfer_leaves_no_partial_file(self, tmp_path, http_mock, monkeypatch):
        font = make_font("Hack")
        http_mock.get(font.url, body=zip_bytes())

        def interrupted_iter_content(self, chunk_size=1, decode_unicode=False):
            yield b"PK\x03\x04 the first chunk"
            raise KeyboardInterrupt

        monkeypatch.setattr(requests.Response, "iter_content", interrupted_iter_content)

        with pytest.raises(KeyboardInterrupt):
            download_font(font, destination=tmp_path)
        assert leftovers(tmp_path) == []

    def test_rejects_data_that_is_not_a_zip_archive(self, tmp_path, http_mock):
        font = make_font("Hack")
        http_mock.get(font.url, body=b"<html>rate limited</html>")

        with pytest.raises(InvalidArchiveError, match="did not send a zip archive"):
            download_font(font, destination=tmp_path)
        assert leftovers(tmp_path) == []

    def test_disk_errors_become_download_errors(self, tmp_path, http_mock):
        font = make_font("Hack")
        http_mock.get(font.url, body=zip_bytes())
        blocker = tmp_path / "not-a-directory"
        blocker.write_text("")

        with pytest.raises(DownloadError, match=r"Hack\.zip: "):
            download_font(font, destination=blocker)

    @pytest.mark.parametrize("filename", ["../evil.zip", "sub/evil.zip", "..", ".", "a\\b.zip"])
    def test_refuses_unsafe_file_names(self, tmp_path, filename):
        font = make_font("Evil", filename=filename)
        with pytest.raises(DownloadError, match="unsafe file name"):
            download_font(font, destination=tmp_path / "fonts")
        assert leftovers(tmp_path) == []

    def test_reports_progress_with_the_announced_size(self, tmp_path, http_mock):
        font = make_font("Hack")
        body = zip_bytes(data=b"x" * 5000)
        http_mock.get(font.url, body=body, headers={"Content-Length": str(len(body))})
        events = []

        download_font(
            font,
            destination=tmp_path,
            on_progress=lambda f, done, total: events.append((f.name, done, total)),
        )

        assert events
        assert events[-1] == ("Hack", len(body), len(body))
        assert [done for _, done, _ in events] == sorted(done for _, done, _ in events)


class TestDownloadFonts:
    def test_reports_each_result_and_continues_after_a_failure(self, tmp_path, http_mock):
        good, missing, kept = make_font("FiraCode"), make_font("Gone"), make_font("Hack")
        http_mock.get(good.url, body=zip_bytes())
        http_mock.get(missing.url, status=404)
        (tmp_path / "Hack.zip").write_bytes(zip_bytes())
        seen = []

        report = download_fonts([good, missing, kept], destination=tmp_path, on_result=seen.append)

        assert [result.status for result in report.results] == [
            DownloadStatus.DOWNLOADED,
            DownloadStatus.FAILED,
            DownloadStatus.SKIPPED,
        ]
        assert seen == report.results
        assert report.failed[0].error == "HTTP 404 Not Found"
        assert report.paths == [tmp_path / "FiraCode.zip", tmp_path / "Hack.zip"]
        assert [r.font for r in report.downloaded] == [good]
        assert [r.font for r in report.skipped] == [kept]
        assert report.ok is False
        assert report.destination == tmp_path
        assert report.downloaded[0].size == len(zip_bytes())

    def test_an_unsafe_name_fails_only_that_font(self, tmp_path, http_mock):
        good = make_font("Hack")
        http_mock.get(good.url, body=zip_bytes())

        report = download_fonts(
            [make_font("Evil", filename="../evil.zip"), good], destination=tmp_path
        )

        assert [r.status for r in report.results] == [
            DownloadStatus.FAILED,
            DownloadStatus.DOWNLOADED,
        ]
        assert report.results[0].path == tmp_path / "evil.zip"

    def test_everything_ok(self, tmp_path, http_mock):
        fonts = [make_font("Hack"), make_font("FiraCode")]
        for font in fonts:
            http_mock.get(font.url, body=zip_bytes())

        report = download_fonts(fonts, destination=tmp_path)

        assert report.ok
        assert report.paths == [tmp_path / "Hack.zip", tmp_path / "FiraCode.zip"]


def test_empty_keep_alive_chunks_are_skipped(tmp_path, http_mock, monkeypatch):
    font = make_font("Hack")
    body = zip_bytes()
    http_mock.get(font.url, body=body)

    def chunks_with_keep_alive(self, chunk_size=1, decode_unicode=False):
        yield b""
        yield body

    monkeypatch.setattr(requests.Response, "iter_content", chunks_with_keep_alive)

    assert download_font(font, destination=tmp_path).read_bytes() == body
