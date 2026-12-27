PYTHON ?= python3
PIP ?= $(PYTHON) -m pip
DJANGO ?= $(PYTHON) manage.py

.PHONY: install install-dev setup format lint typecheck django-check compile test security coverage metrics pre-commit check commitlint sbom qa observe extensions snapshot audit ci

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PIP) install -r requirements.txt

install-dev: install
	$(PIP) install -r requirements-dev.txt

setup: install-dev
	$(PYTHON) src/scripts/dev.py setup

format:
	$(PYTHON) -m ruff format src
	$(PYTHON) -m black src
	$(PYTHON) -m isort src

lint:
	$(PYTHON) -m ruff check src

typecheck:
	$(PYTHON) -m mypy --config-file pyproject.toml

django-check:
	$(DJANGO) check

compile:
	$(PYTHON) -m compileall src

test:
	$(PYTHON) -m pytest

security:
	$(PYTHON) src/scripts/dev.py security

coverage:
	$(PYTHON) src/scripts/dev.py coverage

metrics:
	$(PYTHON) src/scripts/dev.py metrics

qa:
	$(PYTHON) src/scripts/dev.py qa

observe:
	$(PYTHON) src/scripts/dev.py observe

extensions:
	$(PYTHON) src/scripts/dev.py extensions

snapshot:
	$(PYTHON) src/scripts/dev.py snapshot

audit:
	$(PYTHON) src/scripts/dev.py audit

ci:
	$(PYTHON) src/scripts/dev.py ci

pre-commit:
	pre-commit run --hook-stage manual --all-files

commitlint:
	npx commitlint --from origin/main --to HEAD

sbom:
	cyclonedx-py --format json --output sbom.cdx.json

check: django-check compile lint typecheck test
