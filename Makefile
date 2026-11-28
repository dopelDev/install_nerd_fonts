PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PIP := $(BIN)/pip
PY := $(BIN)/python
APP := -m nerd_fonts
DESTINATION ?= fonts
INCLUDE ?=
EXCLUDE ?=

# Installs run again only when a requirements file, pyproject.toml or the version changes
# (the version is stored in the installed metadata).
INSTALL_STAMP := $(VENV)/.install.stamp
DEV_STAMP := $(VENV)/.install-dev.stamp
DOCS_STAMP := $(VENV)/.install-docs.stamp
CHROMIUM ?=
V ?=

.PHONY: help venv install install-dev list show menu download download-all tui version test coverage lint format ci screenshots release-notes clean clean-downloads

help:
	@echo "Targets:"
	@echo "  make venv             Create the virtual environment"
	@echo "  make install          Install runtime dependencies and the package"
	@echo "  make install-dev      Install runtime and dev dependencies"
	@echo "  make list             List available fonts"
	@echo "  make show INCLUDE=Fira"
	@echo "  make menu             Open the interactive CLI menu"
	@echo "  make download INCLUDE=Fira [EXCLUDE=Propo] [DESTINATION=fonts]"
	@echo "  make download-all [EXCLUDE=Propo] [DESTINATION=fonts]"
	@echo "  make tui              Open the Textual menu"
	@echo "  make version          Show the installed versions"
	@echo "  make test             Run pytest"
	@echo "  make coverage         Run pytest with coverage (fails under 80%)"
	@echo "  make lint             Run ruff check and ruff format --check"
	@echo "  make format           Apply ruff formatting and safe fixes"
	@echo "  make ci               Run the same checks as the Gitea workflow"
	@echo "  make screenshots [CHROMIUM=/usr/bin/chromium]  Regenerate docs/images"
	@echo "  make release-notes V=0.3.0  Print the CHANGELOG notes of a version"
	@echo "  make clean            Remove Python, test and lint caches"
	@echo "  make clean-downloads  Remove downloaded zip files"

$(PY):
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip

venv: $(PY)

$(INSTALL_STAMP): $(PY) requirements.txt pyproject.toml src/nerd_fonts/_version.py
	$(PIP) install -r requirements.txt
	$(PIP) install --no-deps -e .
	@touch $@

$(DEV_STAMP): $(INSTALL_STAMP) requirements-dev.txt
	$(PIP) install -r requirements-dev.txt
	@touch $@

$(DOCS_STAMP): $(INSTALL_STAMP) requirements-docs.txt
	$(PIP) install -r requirements-docs.txt
	@touch $@

install: $(INSTALL_STAMP)

install-dev: $(DEV_STAMP)

list: install
	$(PY) $(APP) list

show: install
	@if [ -z "$(INCLUDE)" ]; then \
		echo "Usage: make show INCLUDE=Fira"; \
		exit 1; \
	fi
	$(PY) $(APP) show "$(INCLUDE)"

menu: install
	$(PY) $(APP) menu --destination "$(DESTINATION)" --include "$(INCLUDE)" --exclude "$(EXCLUDE)"

download: install
	@if [ -z "$(INCLUDE)" ]; then \
		echo "Usage: make download INCLUDE=Fira [EXCLUDE=Propo] [DESTINATION=fonts]"; \
		exit 1; \
	fi
	$(PY) $(APP) download "$(INCLUDE)" --exclude "$(EXCLUDE)" --destination "$(DESTINATION)"

download-all: install
	$(PY) $(APP) download_all --exclude "$(EXCLUDE)" --destination "$(DESTINATION)"

tui: install
	$(PY) $(APP) tui --destination "$(DESTINATION)" --include "$(INCLUDE)" --exclude "$(EXCLUDE)"

version: install
	$(PY) $(APP) version

test: install-dev
	$(PY) -m pytest

coverage: install-dev
	$(PY) -m pytest --cov --cov-report=term-missing

lint: install-dev
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format: install-dev
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

ci: lint coverage

release-notes:
	@if [ -z "$(V)" ]; then \
		echo "Usage: make release-notes V=0.3.0" >&2; \
		exit 1; \
	fi
	@$(PYTHON) scripts/release_notes.py "$(V)"

screenshots: $(DOCS_STAMP)
	$(PY) scripts/screenshots.py $(if $(CHROMIUM),--chromium "$(CHROMIUM)")

clean:
	find . -path ./$(VENV) -prune -o -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -path ./$(VENV) -prune -o -type d -name ".pytest_cache" -prune -exec rm -rf {} +
	find . -path ./$(VENV) -prune -o -type d -name ".ruff_cache" -prune -exec rm -rf {} +
	rm -rf htmlcov .coverage .coverage.*

clean-downloads:
	find . -maxdepth 2 -path ./$(VENV) -prune -o -type f \( -name "*.zip" -o -name "*.zip.part" \) -print -delete
