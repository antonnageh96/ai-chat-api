#!/usr/bin/env sh
set -eu

ruff check app tests alembic
ruff format --check app tests alembic
pytest
