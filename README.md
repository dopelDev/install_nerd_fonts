# Easy Download Nerd Fonts

Browse, filter and download [Nerd Fonts](https://www.nerdfonts.com/font-downloads) from the
terminal. `nerd-fonts` reads the official download page, picks fonts by name, shows what it
is about to download and asks before downloading.

- Command line built on [Python Fire](https://github.com/google/python-fire), with output
  drawn by [Rich](https://github.com/Textualize/rich): tables, panels, a spinner and progress
  bars.
- An interactive menu (`nerd-fonts menu`) and a [Textual](https://github.com/Textualize/textual)
  interface with a checklist (`nerd-fonts tui`).
- Safe downloads: retries, files written atomically, zip archives validated, archives that
  are already there kept.

## Install

Python 3.11 or newer.

```bash
$ git clone https://github.com/dopelDev/install_nerd_fonts.git
$ cd install_nerd_fonts
$ make install                 # .venv with the pinned dependencies and the package
$ .venv/bin/nerd-fonts list
```

Without Make:

```bash
$ python3 -m venv .venv
$ .venv/bin/pip install -r requirements.txt
$ .venv/bin/pip install --no-deps -e .
```

The command is also available as `python -m nerd_fonts`. From the repository root,
`python3 install_nerd_fonts.py <command>` keeps working.

## Commands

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
of one command.

Filters match any part of a font name or file name, ignore case, and take several values
separated by commas: `--include=Fira,Hack`.

```bash
$ nerd-fonts list --include=mono --exclude=propo
$ nerd-fonts list --names-only                       # one name per line, for scripts
$ nerd-fonts list --format=json --limit=5
$ nerd-fonts show Fira
$ nerd-fonts download Fira --destination=~/fonts
$ nerd-fonts download Mono --exclude=Propo --dry-run  # preview only
$ nerd-fonts download-all --destination=fonts --yes
$ nerd-fonts tui --destination=fonts
```

### Options

| Option | Commands | Meaning |
| --- | --- | --- |
| `--include=TEXT` | list, menu, tui | Keep the fonts that match |
| `--exclude=TEXT` | list, download, download-all, menu, tui | Remove the fonts that match |
| `--limit=N` | list, show | Show at most N fonts |
| `--names-only` | list | Only the names, one per line |
| `--format=table\|plain\|json` | list, show | Output format (default `table`) |
| `--destination=DIR` | download, download-all, menu, tui | Where the `.zip` files go (default `.`, created when missing, `~` expanded) |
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

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success, including a download you cancelled at the confirmation |
| 1 | Error: network, download page, nothing matched, or at least one download failed |
| 2 | Usage error: invalid option or value, or no answer to the confirmation |
| 130 | Interrupted with Ctrl+C |

### Shell completion

Fire generates the completion script:

```bash
$ nerd-fonts -- --completion > ~/.nerd-fonts-completion.bash
$ echo 'source ~/.nerd-fonts-completion.bash' >> ~/.bashrc
```

Use `nerd-fonts -- --completion fish` for fish.

### Interactive interfaces

`nerd-fonts menu` keeps the numbered options of the original text menu: preview, details,
include and exclude filters, destination, overwrite, download, refresh, open the TUI and quit.
Errors are shown without closing the menu, and Ctrl+D leaves it.

`nerd-fonts tui` opens the Textual interface: include/exclude filters, an editable
destination, an overwrite switch, a checklist of fonts, a preview of the selection, a
confirmation before downloading, a progress bar and notifications. The selection is kept
when the filters change or the list is refreshed; All, Clear and Invert act on the visible
fonts.

| Key | Action |
| --- | --- |
| `a` / `c` / `i` | Select all visible / clear / invert |
| `space` | Tick or untick the highlighted font |
| `o` | Overwrite on or off |
| `d` | Download the ticked fonts (asks first: `y` downloads, `n` or `Esc` cancels) |
| `r` | Read the download page again |
| `/` | Go to the include filter; `Esc` goes back to the list |
| `q` | Quit |

## Use with Make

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

## Unzip downloaded fonts

```bash
$ ls fonts/*.zip | xargs -I _ sudo unzip _ -d <directory>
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

### Continuous integration (Gitea Actions)

`.gitea/workflows/tests.yml` runs on every push and pull request, on runners labelled
`ubuntu-latest`. Python 3.13 runs ruff; Python 3.11, 3.13 and 3.15 run pytest with
coverage. Gitea runs the workflow once Actions is enabled for the repository
(Settings > "Enable Repository Actions"). GitHub ignores the `.gitea/` directory.
