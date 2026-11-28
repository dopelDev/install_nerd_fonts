# Easy Download Nerd Fonts

Browse, filter and download [Nerd Fonts](https://www.nerdfonts.com/font-downloads) from the
terminal. `nerd-fonts` reads the official download page, picks fonts by name, shows what it
is about to download and asks before downloading.

![The Textual interface: filters, a checklist of fonts and a preview of the selection](docs/images/tui.png)

- Command line built on [Python Fire](https://github.com/google/python-fire), with output
  drawn by [Rich](https://github.com/Textualize/rich): tables, panels, a spinner and progress
  bars.
- An interactive menu (`nerd-fonts menu`) and a [Textual](https://github.com/Textualize/textual)
  interface with a checklist (`nerd-fonts tui`).
- Safe downloads: retries, files written atomically, zip archives validated, archives that
  are already there kept.

## Quick start

Python 3.11 or newer.

```bash
$ git clone https://github.com/dopelDev/install_nerd_fonts.git
$ cd install_nerd_fonts
$ make install                   # .venv with the pinned dependencies and the package
$ source .venv/bin/activate      # puts nerd-fonts on your PATH
```

Find the fonts you want. Filters match part of a name, ignore case and take several values
separated by commas:

```bash
$ nerd-fonts list --include=fira,hack,jetbrains --limit=3
```

![nerd-fonts list: a table with the matching fonts](docs/images/list.png)

Download them. You get a preview, a confirmation and a progress bar:

```bash
$ nerd-fonts download sharetech --destination=fonts
```

![nerd-fonts download: preview, confirmation, progress bar and summary](docs/images/download.png)

Prefer to tick fonts in a list? Run `nerd-fonts tui`.

Then [install the downloaded fonts](#install-the-downloaded-fonts).

## Usage guide

### Look up a font

`show` prints the name, the file and the download URL of every match:

```bash
$ nerd-fonts show hack
```

![nerd-fonts show: a panel with the file and URL of Hack](docs/images/show.png)

`nerd-fonts list` without filters lists every font on the page; add `--exclude` to remove
matches, for example `--include=mono --exclude=propo`.

### Download fonts

`download INCLUDE` downloads the fonts that match INCLUDE, and `download-all` downloads every
font except the ones you `--exclude`. Both show the preview first:

- answer `y` to download, anything else to cancel; `--yes` skips the question;
- `--dry-run` shows the preview and stops;
- `--destination=DIR` chooses the folder (default `fonts`, created when missing, `~`
  expanded).

Run the same command again and the archives that are already there are kept, so a second run
only retries what failed or is missing. `--overwrite` downloads everything again.

![Running the download again: the archive is already present](docs/images/download-again.png)

### Interactive menu

`nerd-fonts menu` walks you through the same steps with numbered options: preview, details,
filters, destination, overwrite, download, refresh and the TUI. Errors are shown without
closing the menu, and Ctrl+D leaves it.

![nerd-fonts menu: the numbered options](docs/images/menu.png)

### Terminal interface

`nerd-fonts tui` shows every font in a checklist (screenshot at the top of this page). Filter
with the inputs, tick or untick with `space`, and press `d` to download the ticked fonts after
a confirmation:

![The TUI asking before downloading 29 fonts](docs/images/tui-confirm.png)

| Key | Action |
| --- | --- |
| `a` / `c` / `i` | Select all visible / clear / invert |
| `space` | Tick or untick the highlighted font |
| `o` | Overwrite on or off |
| `d` | Download the ticked fonts (asks first: `y` downloads, `n` or `Esc` cancels) |
| `r` | Read the download page again |
| `/` | Go to the include filter; `Esc` goes back to the list |
| `q` | Quit |

The selection is kept when the filters change or the list is refreshed; All, Clear and Invert
act on the visible fonts.

### Scripts and automation

When the output goes to a pipe or a file, or with `--plain`, the commands print plain text
without colours or line wrapping. For scripts there are two stable formats:

```bash
$ nerd-fonts list --include=fira --names-only
FiraCode
FiraMono

$ nerd-fonts list --include=hack --format=json
{
  "total": 1,
  "shown": 1,
  "include": [
    "hack"
  ],
  "exclude": [],
  "fonts": [
    {
      "name": "Hack",
      "filename": "Hack.zip",
      "url": "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.5.1/Hack.zip"
    }
  ]
}
```

In unattended jobs pass `--yes`: without it, a download whose standard input is closed stops
with exit code 2 instead of waiting for an answer.

### When something goes wrong

Expected problems end with a short message, a hint and an exit code, never a traceback
(`--debug` adds it):

![An error: no fonts match 'nope', with a hint](docs/images/error.png)

| Code | Meaning |
| --- | --- |
| 0 | Success, including a download you cancelled at the confirmation |
| 1 | Error: network, download page, nothing matched, or at least one download failed |
| 2 | Usage error: invalid option or value, or no answer to the confirmation |
| 130 | Interrupted with Ctrl+C |

### Install the downloaded fonts

On Linux, unzip each archive into your user fonts folder and refresh the font cache:

```bash
$ for zip in fonts/*.zip; do unzip -o "$zip" -d ~/.local/share/fonts/"$(basename "$zip" .zip)"; done
$ fc-cache -f
```

For every user of the machine, unzip into `/usr/local/share/fonts` with `sudo` instead.

## Reference

### Commands

| Command | What it does |
| --- | --- |
| `nerd-fonts list` | List the fonts on the download page |
| `nerd-fonts show QUERY` | Name, file and URL of the fonts that match QUERY |
| `nerd-fonts download INCLUDE` | Download the fonts that match INCLUDE |
| `nerd-fonts download-all` | Download every font, except the excluded ones |
| `nerd-fonts menu` | Interactive menu: filters, preview and download step by step |
| `nerd-fonts tui` | Textual interface to pick fonts from a checklist |
| `nerd-fonts version` | Versions of the tool and of its libraries |

Run `nerd-fonts` alone to list the commands and `nerd-fonts COMMAND --help` for the options
of one command. The command is also available as `python -m nerd_fonts`, and from the
repository root `python3 install_nerd_fonts.py <command>` keeps working.

### Options

| Option | Commands | Meaning |
| --- | --- | --- |
| `--include=TEXT` | list, menu, tui | Keep the fonts that match |
| `--exclude=TEXT` | list, download, download-all, menu, tui | Remove the fonts that match |
| `--limit=N` | list, show | Show at most N fonts |
| `--names-only` | list | Only the names, one per line |
| `--format=table\|plain\|json` | list, show | Output format (default `table`) |
| `--destination=DIR` | download, download-all, menu, tui | Where the `.zip` files go (default `fonts`, created when missing, `~` expanded) |
| `--overwrite` | download, download-all, menu, tui | Download again the archives that already exist |
| `--yes` | download, download-all | Do not ask for confirmation |
| `--dry-run` | download, download-all | Show the preview and stop |

Global options go **after** the command (`nerd-fonts list --plain`). Before the command they
need an explicit value (`nerd-fonts --plain=True list`): a bare flag would take the command
name as its value.

| Global option | Meaning |
| --- | --- |
| `--plain` | Plain text: no colours, tables or progress bars |
| `--timeout=SECONDS` | Timeout of each HTTP request (default 30) |
| `--url=URL` | Download page to read the list from |
| `--debug` | Show the traceback of errors |

### Output

On a terminal the output uses Rich. When it goes to a pipe or a file, or with `--plain`, it is
plain text without colours and without line wrapping, so tools like `grep` and `cut` work on
it. `--format=json` prints machine-readable JSON, and `--names-only` prints one name per line.
Rich also honours `NO_COLOR`.

### Downloads

- Every download shows a preview and asks for confirmation; `--yes` skips the question. When
  standard input is closed (cron, CI) the command stops with exit code 2 instead of waiting.
- Fonts are downloaded one after another, never in parallel. Connection errors, HTTP 429 and
  5xx answers are retried up to 3 times, with exponential backoff, honouring `Retry-After`.
- Each archive is written to `<name>.zip.part` and renamed only when it is a complete zip
  file, so an interrupted download never leaves a broken `.zip` behind.
- A valid archive that is already in the destination is kept (`--overwrite` downloads it
  again); a file with that name that is not a zip archive is replaced.
- A failed font does not stop the others. Run the same command again to retry the failed
  ones: the archives that finished are kept.

### Shell completion

Fire generates the completion script:

```bash
$ nerd-fonts -- --completion > ~/.nerd-fonts-completion.bash
$ echo 'source ~/.nerd-fonts-completion.bash' >> ~/.bashrc
```

Use `nerd-fonts -- --completion fish` for fish.

### Install without Make

```bash
$ python3 -m venv .venv
$ .venv/bin/pip install -r requirements.txt
$ .venv/bin/pip install --no-deps -e .
```

### Use with Make

`make install` creates `.venv` and installs the dependencies; later targets reinstall only
when `requirements.txt` or `pyproject.toml` change.

```bash
$ make list
$ make show INCLUDE=Fira
$ make menu
$ make tui
$ make download INCLUDE=Fira DESTINATION=fonts
$ make download-all EXCLUDE=Propo DESTINATION=fonts
$ make version
$ make clean             # Python, test and lint caches
$ make clean-downloads   # downloaded .zip and .zip.part files
```

## Development

`make install-dev` installs the runtime and development dependencies
(`requirements.txt` and `requirements-dev.txt`) into `.venv`. Then:

```bash
$ make test       # pytest; tests marked "network" are skipped
$ make coverage   # pytest with coverage, fails under 80%
$ make lint       # ruff check + ruff format --check
$ make format     # apply ruff formatting and safe fixes
$ make ci         # lint + coverage: the same checks as the Gitea workflow
```

The code lives in `src/nerd_fonts/`:

| Module | Role |
| --- | --- |
| `core.py` | Fetch and parse the page, filters, downloads. No terminal output |
| `errors.py` | Typed errors and exit codes |
| `cli.py` | Fire commands, validation of what Fire parses, exit codes |
| `ui.py` | Rich output (rich and plain styles) |
| `menu.py` | Interactive menu |
| `tui.py` | Textual interface |

The test suite never touches the network: every HTTP request goes through a mock, and a
request to an unregistered URL makes the test fail. The only exception is an opt-in smoke
test that makes one request to the real download page:

```bash
$ .venv/bin/python -m pytest -m network
```

`requirements.txt` pins the runtime dependencies (checked against [OSV](https://osv.dev) on
2026-11-28: no known advisories); `pyproject.toml` declares the supported ranges.

### Screenshots

The images in `docs/images/` are real output. `scripts/screenshots.py` runs the commands and
the TUI, exports them as SVG with Rich and Textual, and turns them into PNG with
[Playwright](https://playwright.dev/python/) and headless Chromium. Chromium renders offline,
with the fonts installed on the system (FiraCode Nerd Font when available).

```bash
$ make screenshots                            # needs: .venv/bin/python -m playwright install chromium
$ make screenshots CHROMIUM=/usr/bin/chromium  # or use an installed Chromium
```

It makes one request for the download page and downloads one small font (about 4 MB) to a
temporary folder. `.venv/bin/python scripts/screenshots.py --help` lists the options, such as
`--offline` (no network) and rendering only some images.

### Releasing

[docs/RELEASING.md](docs/RELEASING.md) lists the steps: everything up to pushing the tag
happens with git, and the release pages on Gitea and GitHub are published by hand, so no API
token is needed. `make release-notes V=X.Y.Z` prints the notes of a version from
[CHANGELOG.md](CHANGELOG.md).

### Continuous integration (Gitea Actions)

`.gitea/workflows/tests.yml` runs on every push and pull request, on runners labelled
`ubuntu-latest`. Python 3.13 runs ruff; Python 3.11, 3.13 and 3.15 run pytest with
coverage. Gitea runs the workflow once Actions is enabled for the repository
(Settings > "Enable Repository Actions"). GitHub ignores the `.gitea/` directory.
