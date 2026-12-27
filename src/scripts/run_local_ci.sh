#!/usr/bin/env bash
set -euo pipefail

echo "Running local CI: ruff, mypy, tests"

python -m ruff check .
python -m mypy -p yayay
python manage.py test

echo "Local CI complete."
