#!/usr/bin/env bash
# Fast checks: lint, format, unit tests (no hardware, no network).
set -euo pipefail
cd "$(dirname "$0")/.."
uv run ruff check .
uv run ruff format --check .
uv run pytest
