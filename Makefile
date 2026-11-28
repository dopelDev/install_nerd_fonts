PYTHON ?= python3
VENV ?= .venv
BIN := $(VENV)/bin
PIP := $(BIN)/pip
PY := $(BIN)/python
APP := -m nerd_fonts
DESTINATION ?= fonts
INCLUDE ?=
EXCLUDE ?=

.PHONY: help venv install install-dev list show menu download download-all tui test coverage lint format ci clean clean-downloads

help:
	@echo "Targets:"
	@echo "  make venv             Create the virtual environment"
	@echo "  make install          Install runtime dependencies"
	@echo "  make install-dev      Install runtime and dev dependencies"
	@echo "  make list             List available fonts"
	@echo "  make show INCLUDE=Fira"
	@echo "  make menu             Open the Fire CLI menu"
	@echo "  make download INCLUDE=Fira [EXCLUDE=Propo] [DESTINATION=fonts]"
	@echo "  make download-all [EXCLUDE=Propo] [DESTINATION=fonts]"
	@echo "  make tui              Open the Textual menu"
	@echo "  make test             Run pytest"
	@echo "  make coverage         Run pytest with coverage (fails under 80%)"
	@echo "  make lint             Run ruff check and ruff format --check"
	@echo "  make format           Apply ruff formatting and safe fixes"
	@echo "  make ci               Run the same checks as the Gitea workflow"
	@echo "  make clean            Remove Python, test and lint caches"
	@echo "  make clean-downloads  Remove downloaded zip files"

venv:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip

install: venv
	$(PIP) install -r requirements.txt
	$(PIP) install --no-deps -e .

install-dev: install
	@if [ -f requirements-dev.txt ]; then \
		$(PIP) install -r requirements-dev.txt; \
	else \
		$(PIP) install pytest; \
	fi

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

clean:
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -prune -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -prune -exec rm -rf {} +
	rm -rf htmlcov .coverage .coverage.*

clean-downloads:
	find . -maxdepth 2 -type f -name "*.zip" -delete
