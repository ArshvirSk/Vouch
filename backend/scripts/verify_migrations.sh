#!/usr/bin/env bash
# Apply, roll back, and re-apply all Alembic migrations on one database.
# The database must be empty before the first run. Use a fresh Postgres.
#
# Usage:
#   cd backend
#   export VOUCH_DATABASE_URL=postgresql+asyncpg://...
#   export VOUCH_DATABASE_URL_SYNC=postgresql://...
#   ./scripts/verify_migrations.sh
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python}"

echo "migration check: upgrade head"
"$PYTHON" -m alembic upgrade head

echo "migration check: downgrade base"
"$PYTHON" -m alembic downgrade base

echo "migration check: upgrade head again"
"$PYTHON" -m alembic upgrade head

echo "migration check: PASS (upgrade -> downgrade base -> upgrade)"
