"""Tests for the Fire command line interface (nerd_fonts.cli).

The CLI runs through ``main()`` so exit codes are checked too. Plain output is captured
with capsys (it is not a terminal); the ``rich_output`` fixture (conftest.py) makes the
CLI draw with Rich into buffers.
"""

from __future__ import annotations

import json
import re
from importlib import metadata
from pathlib import Path

import pytest
from helpers import answer, run

from nerd_fonts import NERD_FONTS_URL, FetchError, PageFormatError, cli


class TestList:
    def test_plain_listing(self, env, capsys):
        assert run("list") == 0
        out = capsys.readouterr().out
        assert "Total: 7 | Visible: 7 | Selected: 7 | Include: all | Exclude: none\n" in out
        assert "  1. FiraCode\n     file: FiraCode.zip\n     url:  https://" in out
        assert out.endswith("7 fonts matched.\n")

    def test_names_only(self, env, capsys):
        assert run("list", "--include=fira", "--names-only") == 0
        assert capsys.readouterr().out == "FiraCode\nFiraMono\n"

    def test_comma_separated_values_arrive_as_a_tuple(self, env, capsys):
        assert run("list", "--include=fira,hack", "--names-only") == 0
        assert capsys.readouterr().out == "FiraCode\nFiraMono\nHack\n"

    def test_numbers_are_treated_as_text(self, env, capsys):
        assert run("list", "--include=123") == 0
        assert "0 fonts matched." in capsys.readouterr().out

    @pytest.mark.parametrize(
        ("limit", "message"),
        [("2", "... 5 more fonts hidden by --limit."), ("6", "... 1 more font hidden")],
    )
    def test_limit(self, env, capsys, limit, message):
        assert run("list", f"--limit={limit}") == 0
        assert message in capsys.readouterr().out

    def test_json(self, env, capsys):
        assert run("list", "--include=hack", "--format=json") == 0
        data = json.loads(capsys.readouterr().out)
        assert data["total"] == data["shown"] == 1
        assert data["include"] == ["hack"]
        assert data["exclude"] == []
        assert data["fonts"][0]["filename"] == "Hack.zip"

    def test_rich_table(self, env, rich_output):
        assert run("list", "--include=fira") == 0
        out = rich_output.out()
        assert "Nerd Fonts" in out
        assert re.search(r"#\s+Name\s+File\s+URL", out)
        assert "FiraMono.zip" in out
        assert "Total 2  ·  Visible 2" in out

    def test_plain_format_and_plain_flag_on_a_terminal(self, env, rich_output):
        assert run("list", "--include=hack", "--format=plain") == 0
        assert run("list", "--include=hack", "--plain") == 0
        out = rich_output.out()
        assert out.count("  1. Hack\n     file: Hack.zip") == 2
        assert "URL" not in out

    def test_global_options_reach_the_fetch(self, env):
        assert run("list", "--timeout=5", "--url=https://example.com/f", "--names-only") == 0
        assert env.fetches == [("https://example.com/f", 5.0)]

    @pytest.mark.parametrize(
        ("argv", "message"),
        [
            (["list", "--limit=abc"], "--limit must be a whole number of 1 or more, got 'abc'."),
            (["list", "--limit=0"], "--limit must be a whole number of 1 or more, got 0."),
            (["list", "--include"], "--include needs a value, for example --include=Fira."),
            (["list", "--format=xml"], "--format must be one of table, plain, json"),
            (["list", "--names-only=maybe"], "--names-only is a yes/no flag, got 'maybe'."),
            (["list", "--timeout=0"], "--timeout must be a positive number of seconds"),
            (["list", "--plain=maybe"], "--plain is a yes/no flag"),
            (["download", "hack", "--yes=2"], "--yes is a yes/no flag, got 2."),
            (["list", "--url="], "URL must not be empty."),
        ],
    )
    def test_usage_errors(self, env, capsys, argv, message):
        assert run(*argv) == 2
        assert f"error: {message}" in capsys.readouterr().err

    def test_yes_no_words(self, env, capsys):
        assert run("list", "--include=hack", "--names-only=yes") == 0
        assert run("list", "--include=hack", "--names-only=0") == 0
        assert run("list", "--include=hack", "--names-only=no") == 0
        out = capsys.readouterr().out
        assert out.startswith("Hack\n")
        assert out.count("file: Hack.zip") == 2


class TestShow:
    def test_plain_details(self, env, capsys):
        assert run("show", "hack") == 0
        out = capsys.readouterr().out
        assert "Details for: hack" in out
        assert "Name: Hack\nFile: Hack.zip\nURL:  https://" in out

    def test_limit_and_no_match(self, env, capsys):
        assert run("show", "mono", "--limit=1") == 0
        assert run("show", "zzz") == 0
        out = capsys.readouterr().out
        assert "... 2 more matches" in out
        assert out.rstrip().endswith("No fonts matched.")

    def test_json(self, env, capsys):
        assert run("show", "mono", "--format=json", "--limit=1") == 0
        data = json.loads(capsys.readouterr().out)
        assert data["query"] == ["mono"]
        assert data["total"] == 3
        assert [font["name"] for font in data["fonts"]] == ["FiraMono"]

    def test_rich_panels(self, env, rich_output):
        assert run("show", "o", "--limit=1") == 0
        assert run("show", "zzz") == 0
        out = rich_output.out()
        assert "Details for: o" in out
        assert "FiraCode" in out
        assert re.search(r"File\s+FiraCode\.zip", out)
        assert "more matches" in out
        assert "No fonts matched." in out

    def test_empty_query(self, env, capsys):
        assert run("show", " , ") == 2
        assert "error: QUERY must not be empty." in capsys.readouterr().err


class TestDownload:
    def test_yes_skips_the_question(self, env, capsys):
        assert run("download", "fira", "--yes", "--destination=out") == 0
        assert env.downloads == [(["FiraCode", "FiraMono"], Path("out"), False)]
        out = capsys.readouterr().out
        assert "downloaded  out/FiraCode.zip  (1.0 KB)" in out
        assert (
            "Downloaded or kept 2 files in out (2 downloaded, 0 already present, 0 failed)." in out
        )

    @pytest.mark.parametrize("reply", ["y", "YES", "s", "sí"])
    def test_confirmation_accepted(self, env, monkeypatch, reply):
        answer(monkeypatch, reply)
        assert run("download", "hack", "--overwrite") == 0
        assert env.downloads == [(["Hack"], Path("fonts"), True)]

    def test_confirmation_refused(self, env, monkeypatch, capsys):
        answer(monkeypatch, "n")
        assert run("download", "hack") == 0
        assert env.downloads == []
        assert "Download cancelled." in capsys.readouterr().out

    def test_closed_stdin_asks_for_yes(self, env, monkeypatch, capsys):
        answer(monkeypatch)
        assert run("download", "hack") == 2
        err = capsys.readouterr().err
        assert "error: No answer to the confirmation: standard input is closed." in err
        assert "hint: Pass --yes to download without asking." in err
        assert env.downloads == []

    def test_dry_run(self, env, capsys):
        assert run("download", "hack", "--dry-run") == 0
        assert env.downloads == []
        assert "Dry run: nothing was downloaded." in capsys.readouterr().out

    def test_no_match_is_an_error(self, env, capsys):
        assert run("download", "zzz", "--yes") == 1
        assert run("download", "fira", "--exclude=fira", "--yes") == 1
        err = capsys.readouterr().err
        assert "error: No fonts match 'zzz'." in err
        assert "hint: Run 'nerd-fonts list' to see the available names." in err
        assert "error: No fonts match 'fira' after excluding 'fira'." in err

    @pytest.mark.parametrize("include", ["", " , "])
    def test_include_is_required(self, env, capsys, include):
        assert run("download", include, "--yes") == 2
        assert "error: INCLUDE must not be empty." in capsys.readouterr().err

    def test_failures_end_with_exit_code_1(self, env, capsys):
        env.failing = {"Hack"}
        assert run("download", "fira,hack", "--yes") == 1
        captured = capsys.readouterr()
        assert "failed      Hack.zip: HTTP 503 Service Unavailable" in captured.out
        assert "error: 1 of 3 downloads failed." in captured.err
        assert "hint: Run the same command again to retry" in captured.err

    def test_destination_must_be_a_directory(self, env, capsys, tmp_path):
        target = tmp_path / "file.txt"
        target.write_text("")
        assert run("download", "hack", "--yes", f"--destination={target}") == 2
        assert run("download", "hack", "--yes", "--destination=") == 2
        err = capsys.readouterr().err
        assert "exists and is not a directory." in err
        assert "--destination needs a directory" in err

    def test_destination_expands_the_home_directory(self, env, monkeypatch, tmp_path):
        monkeypatch.setenv("HOME", str(tmp_path))
        assert run("download", "hack", "--yes", "--destination=~/fonts") == 0
        assert env.downloads[0][1] == tmp_path / "fonts"

    def test_rich_download(self, env, rich_output):
        assert run("download", "fira", "--yes") == 0
        out = rich_output.out()
        assert "Download preview" in out
        assert "✓ FiraCode.zip" in out
        assert "2 downloaded, 0 already present, 0 failed" in out

    def test_rich_failures(self, env, rich_output):
        env.failing = {"FiraMono"}
        assert run("download", "fira", "--yes") == 1
        assert "Failed downloads" in rich_output.out()
        err = rich_output.err()
        assert "Error" in err
        assert "1 of 2 downloads failed." in err

    def test_rich_confirmation(self, env, rich_output, monkeypatch):
        answer(monkeypatch, "y")
        assert run("download", "hack") == 0
        assert env.downloads == [(["Hack"], Path("fonts"), False)]


class TestDownloadAll:
    def test_downloads_everything_not_excluded(self, env, capsys):
        assert run("download_all", "--exclude=mono", "--yes") == 0
        assert env.downloads[0][0] == ["FiraCode", "Hack", "Meslo", "Nerd Font Symbols"]
        assert "Download all preview" in capsys.readouterr().out

    def test_hyphenated_name(self, env):
        assert run("download-all", "--yes") == 0
        assert len(env.downloads[0][0]) == 7

    def test_default_answer_is_no(self, env, monkeypatch, capsys):
        answer(monkeypatch, "")
        assert run("download_all") == 0
        assert env.downloads == []
        assert "Download cancelled." in capsys.readouterr().out

    def test_dry_run(self, env):
        assert run("download-all", "--dry-run") == 0
        assert env.downloads == []

    def test_everything_excluded(self, env, capsys):
        assert run("download_all", "--exclude=a,e,i,o,u", "--yes") == 1
        assert "error: Every font was excluded by 'a,e,i,o,u'." in capsys.readouterr().err

    def test_failures(self, env):
        env.failing = {"Hack"}
        assert run("download_all", "--yes") == 1


class TestErrors:
    def test_fetch_errors_are_short_messages(self, env, capsys):
        env.fetch_error = FetchError("Could not fetch X: could not connect.", hint="Retry.")
        assert run("list") == 1
        err = capsys.readouterr().err
        assert err == "error: Could not fetch X: could not connect.\nhint: Retry.\n"

    def test_debug_adds_the_traceback(self, env, capsys):
        env.fetch_error = PageFormatError("No .zip downloads found.")
        assert run("list", "--debug") == 1
        err = capsys.readouterr().err
        assert "error: No .zip downloads found." in err
        assert "Traceback" in err

    def test_rich_error_panel(self, env, rich_output):
        env.fetch_error = FetchError("Could not fetch X.", hint="Check the connection.")
        assert run("show", "hack") == 1
        err = rich_output.err()
        assert "Error" in err
        assert "Could not fetch X." in err
        assert "Check the connection." in err

    def test_ctrl_c_in_a_command(self, env, capsys):
        env.fetch_error = KeyboardInterrupt()
        assert run("list") == 130
        assert "warning: Interrupted." in capsys.readouterr().err

    def test_ctrl_c_outside_a_command(self, monkeypatch, capsys):
        def interrupted(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(cli.fire, "Fire", interrupted)
        assert run("list") == 130
        assert "warning: Interrupted." in capsys.readouterr().err

    def test_unknown_command(self, env):
        assert run("does-not-exist") == 2

    def test_command_help(self, env, capsys):
        # Fire writes --help to stderr.
        assert run("list", "--help") == 0
        err = capsys.readouterr().err
        assert "--include=INCLUDE" in err
        assert "Text a font name or file must contain" in err

    def test_without_a_command_lists_the_commands(self, env, capsys):
        assert run() == 0
        out = capsys.readouterr().out
        for command in ("download", "download_all", "list", "menu", "show", "tui", "version"):
            assert f"     {command}\n" in out
        assert "_fetch" not in out
        assert "_ui" not in out

    @pytest.mark.parametrize(("code", "status"), [(None, 0), (3, 3), ("message", 1)])
    def test_exit_status(self, code, status):
        assert cli._exit_status(code) == status


class TestOtherCommands:
    def test_tui_receives_the_options(self, env):
        assert run("tui", "--destination=out", "--include=fira", "--overwrite") == 0
        assert env.tui == [
            {
                "destination": Path("out"),
                "include": "fira",
                "exclude": None,
                "overwrite": True,
                "url": NERD_FONTS_URL,
                "timeout": 30.0,
            }
        ]

    def test_version(self, capsys):
        assert run("version") == 0
        out = capsys.readouterr().out
        assert re.match(r"install-nerd-fonts \d+\.\d+\.\d+ \(Python \d+\.\d+\.\d+, fire ", out)

    def test_version_skips_missing_libraries(self, monkeypatch, capsys):
        real_version = metadata.version

        def fake_version(name):
            if name == "textual":
                raise metadata.PackageNotFoundError(name)
            return real_version(name)

        monkeypatch.setattr(cli.metadata, "version", fake_version)
        assert run("version") == 0
        out = capsys.readouterr().out
        assert "textual" not in out
        assert "rich " in out
