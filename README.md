# Easy Download Nerd Fonts

## Use

```bash
$ git clone https://github.com/dopelDev/install_nerd_fonts.git
$ cd install_nerd_fonts
$ python3 -m pip install -r requirements.txt
```

## Use with Make

Create a virtual environment and install dependencies:

```bash
$ make install
```

List available fonts:

```bash
$ make list
```

Inspect matching fonts:

```bash
$ make show INCLUDE=Fira
```

Open the Fire CLI menu:

```bash
$ make menu
```

Open the Textual menu:

```bash
$ make tui
```

Download matching fonts:

```bash
$ make download INCLUDE=Fira DESTINATION=fonts
```

Run the tests and the CI checks (see [Development](#development)):

```bash
$ make test
$ make ci
```

Clean local generated files:

```bash
$ make clean
$ make clean-downloads
```

List available fonts:

```bash
$ python3 install_nerd_fonts.py list
```

Show details for a matching font or group:

```bash
$ python3 install_nerd_fonts.py show Fira
```

Open the interactive Fire CLI menu:

```bash
$ python3 install_nerd_fonts.py menu --destination fonts
```

Download a group or matching font name:

```bash
$ python3 install_nerd_fonts.py download Fira --destination fonts
```

Exclude matching fonts from a download:

```bash
$ python3 install_nerd_fonts.py download Mono --exclude Propo --destination fonts
```

Open the Textual menu to choose which fonts to download:

```bash
$ python3 install_nerd_fonts.py tui --destination fonts
```

The Textual menu includes include/exclude filters, an editable destination, a selected-font preview, selection actions, and download status.

Download all fonts:

```bash
$ python3 install_nerd_fonts.py download_all --destination fonts
```

Downloads show a preview first and ask for confirmation. Use `--yes=True` to skip the confirmation in automation.

Unzip downloaded fonts:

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

The test suite never touches the network: every HTTP request goes through a mock, and a
request to an unregistered URL makes the test fail. The only exception is an opt-in smoke
test that makes one request to the real download page:

```bash
$ .venv/bin/python -m pytest -m network
```

### Continuous integration (Gitea Actions)

`.gitea/workflows/tests.yml` runs on every push and pull request, on runners labelled
`ubuntu-latest`. Python 3.13 runs ruff; Python 3.11, 3.13 and 3.15 run pytest with
coverage. Gitea runs the workflow once Actions is enabled for the repository
(Settings > "Enable Repository Actions"). GitHub ignores the `.gitea/` directory.
