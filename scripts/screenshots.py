#!/usr/bin/env python3
"""Regenerate the README screenshots in docs/images/.

Every image is real output: the CLI and the TUI run in-process, Rich and Textual export
the terminal as SVG, and Playwright turns each SVG into a PNG with headless Chromium.
Rendering is offline: the browser is not allowed to fetch anything, so the text uses a
font installed on the system (FiraCode Nerd Font when available).

    pip install -r requirements-docs.txt
    python -m playwright install chromium            # or pass --chromium /usr/bin/chromium
    python scripts/screenshots.py                    # live download page, one real download
    python scripts/screenshots.py --page saved.html  # saved copy of the page instead
    python scripts/screenshots.py --offline          # test fixture and a simulated download
    python scripts/screenshots.py list menu          # only some of the images

Without --offline the script makes one request for the download page (none with --page)
and, for the download images, downloads the fonts matched by --download (default
"sharetech", about 4 MB; "hack" with --offline) into a temporary directory that is
deleted at the end.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import re
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rich.console import Console  # noqa: E402
from rich.text import Text  # noqa: E402

from nerd_fonts import cli, core, tui  # noqa: E402
from nerd_fonts.core import (  # noqa: E402
    DownloadReport,
    DownloadResult,
    DownloadStatus,
    FontDownload,
)
from nerd_fonts.ui import Ui  # noqa: E402

IMAGES_DIR = ROOT / "docs" / "images"
FIXTURE = ROOT / "tests" / "fixtures" / "font_downloads.html"
WIDTH = 100
TUI_SIZE = (120, 32)
FONT_STACK = (
    '"FiraCode Nerd Font Mono", "FiraCode Nerd Font", "Fira Code", "DejaVu Sans Mono", monospace'
)


def simulated_download_fonts(
    fonts: Sequence[FontDownload],
    destination,
    overwrite: bool = False,
    timeout: float | None = None,
    on_progress=None,
    on_result=None,
) -> DownloadReport:
    """Stand-in for core.download_fonts in --offline mode: no network, fixed sizes."""
    report = DownloadReport(destination=Path(destination))
    for font in fonts:
        size = 3_700_000
        for done in (size // 2, size):
            on_progress(font, done, size)
        result = DownloadResult(
            font, Path(destination) / font.filename, DownloadStatus.DOWNLOADED, size=size
        )
        report.results.append(result)
        on_result(result)
    return report


def recording_console() -> Console:
    return Console(
        record=True,
        width=WIDTH,
        file=io.StringIO(),
        force_terminal=True,
        force_interactive=False,  # live displays (progress bars) print only their final state
        color_system="truecolor",
        highlight=False,
    )


def run_cli(argv: Sequence[str], answers: Sequence[str] = ()) -> str:
    """Run ``nerd-fonts ARGV`` with typed ``answers`` and return the window as SVG."""
    console = recording_console()
    console.print(Text.assemble(("$ ", "bold green"), (f"nerd-fonts {' '.join(argv)}", "bold")))
    replies = iter(answers)

    def typed_input(prompt: str = "") -> str:
        answer = next(replies, None)
        if answer is None:
            raise EOFError
        console.print(answer, markup=False, highlight=False)  # echo, as a terminal would
        return answer

    def make_ui(plain: bool = False) -> Ui:
        return Ui(plain=plain, console=console, error_console=console)

    with mock.patch("builtins.input", typed_input), mock.patch.object(cli, "Ui", make_ui):
        cli.main(list(argv))
    return console.export_svg(title=f"nerd-fonts {argv[0]}")


async def tui_screens(confirm: bool) -> str:
    """The TUI with one font unticked, optionally with the download dialog open."""
    app = tui.NerdFontsTui(destination="fonts", include="mono")
    async with app.run_test(size=TUI_SIZE) as pilot:
        await app.workers.wait_for_complete()
        await pilot.pause()
        await pilot.press("down", "down", "space")  # untick one font
        await pilot.pause()
        if confirm:
            await pilot.press("d")
            await pilot.pause()
        return app.export_screenshot(title="nerd-fonts tui")


def use_local_fonts(svg: str) -> str:
    """Drop the web fonts of the SVG template and prefer the fonts on this system."""
    svg = re.sub(r"@font-face\s*\{[^}]*\}", "", svg)
    return svg.replace("font-family: Fira Code, monospace", f"font-family: {FONT_STACK}")


def save_pngs(svgs: dict[str, str], output: Path, chromium: str | None, scale: float) -> list[Path]:
    from playwright.sync_api import sync_playwright

    output.mkdir(parents=True, exist_ok=True)
    paths = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium)
        try:
            page = browser.new_page(device_scale_factor=scale)
            page.route("**/*", lambda route: route.abort())  # offline rendering
            for name, svg in svgs.items():
                page.set_content(
                    f'<!doctype html><body style="margin:0">{use_local_fonts(svg)}</body>'
                )
                path = output / f"{name}.png"
                page.locator("body > svg").screenshot(path=path, omit_background=True)
                paths.append(path)
        finally:
            browser.close()
    return paths


def load_fonts(args: argparse.Namespace) -> list[FontDownload]:
    if args.offline:
        html = FIXTURE.read_text(encoding="utf-8")
    elif args.page:
        html = args.page.read_text(encoding="utf-8")
    else:
        html = core.fetch_download_page()
    return core.parse_font_downloads(html, base_url=core.NERD_FONTS_URL)


def scenes(download_filter: str) -> dict[str, Callable[[], str]]:
    """Image name -> function that renders it. "download-again" needs "download" first."""
    download = ["download", download_filter, "--destination=fonts"]
    return {
        "list": lambda: run_cli(["list", "--include=fira,hack,jetbrains", "--limit=3"]),
        "show": lambda: run_cli(["show", "hack"]),
        "download": lambda: run_cli(download, answers=["y"]),
        "download-again": lambda: run_cli([*download, "--yes"]),
        "error": lambda: run_cli(["download", "nope", "--yes"]),
        "menu": lambda: run_cli(["menu", "--include=mono"], answers=["0"]),
        "tui": lambda: asyncio.run(tui_screens(confirm=False)),
        "tui-confirm": lambda: asyncio.run(tui_screens(confirm=True)),
    }


def main(argv: Sequence[str] | None = None) -> int:
    names = list(scenes("sharetech"))
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("images", nargs="*", choices=names, help="images to render (all)")
    parser.add_argument("--chromium", help="Chromium executable (default: Playwright's own)")
    parser.add_argument("--page", type=Path, help="saved copy of the download page")
    parser.add_argument(
        "--offline", action="store_true", help="test fixture and a simulated download"
    )
    parser.add_argument(
        "--download",
        help="INCLUDE of the download images (sharetech; hack with --offline)",
    )
    parser.add_argument("--scale", type=float, default=1.5, help="device scale factor (1.5)")
    parser.add_argument(
        "--output", type=Path, default=IMAGES_DIR, help="folder for the PNGs (docs/images)"
    )
    args = parser.parse_args(argv)

    wanted = args.images or names
    if "download-again" in wanted and "download" not in wanted:
        wanted = ["download", *wanted]  # the second run needs the first one's file
    fonts = load_fonts(args)
    svgs: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as workdir, contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(cli, "get_font_downloads", lambda **_: list(fonts)))
        stack.enter_context(mock.patch.object(tui, "get_font_downloads", lambda **_: list(fonts)))
        if args.offline:
            stack.enter_context(mock.patch.object(cli, "download_fonts", simulated_download_fonts))
        stack.enter_context(contextlib.chdir(workdir))  # downloads land in <tmp>/fonts
        renderers = scenes(args.download or ("hack" if args.offline else "sharetech"))
        for name in names:
            if name in wanted:
                svgs[name] = renderers[name]()

    for path in save_pngs(svgs, args.output.resolve(), args.chromium, args.scale):
        print(f"{path}  ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
