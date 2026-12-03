#!/usr/bin/env bash
set -euo pipefail

TASK_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EVIDENCE_DIR="$TASK_DIR/evidence"
mkdir -p "$EVIDENCE_DIR"
DB_FILE="$TASK_DIR/.tmp/2131-migration-$$.sqlite3"
mkdir -p "$TASK_DIR/.tmp"
trap 'rm -f "$DB_FILE"' EXIT
export DATABASE_URL="sqlite+pysqlite:///$DB_FILE"
cd "$TASK_DIR"

{
  printf '$ DATABASE_URL=<task-local temporary sqlite> alembic upgrade head\n'
  .venv/bin/python -m alembic upgrade head
  printf '\n$ DATABASE_URL=<task-local temporary sqlite> alembic downgrade -1\n'
  .venv/bin/python -m alembic downgrade -1
  printf '\n$ DATABASE_URL=<task-local temporary sqlite> alembic upgrade head\n'
  .venv/bin/python -m alembic upgrade head
  printf '\n$ DATABASE_URL=<task-local temporary sqlite> alembic current\n'
  .venv/bin/python -m alembic current
} 2>&1 | tee "$EVIDENCE_DIR/migration-check.txt"
