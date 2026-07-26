#!/usr/bin/env bash
set -euo pipefail

python -m ruff format --check payment_processor.py tests/test_payment_processor.py
python -m ruff check payment_processor.py tests
python -m bandit -q -c pyproject.toml -r payment_processor.py
python -m pytest
