"""Read-only check of a restored Vouch database.

Run after a restore drill, before you point the API at the copy:

    RESTORE_DATABASE_URL=postgresql://... python -m scripts.verify_restore

Exit 0 only when every expected table exists, the Alembic version is readable
and the core tables can be counted. It never writes to the database.
"""

import argparse
import os

import psycopg

TABLES = (
    "users",
    "commitments",
    "commitment_jurors",
    "evidence",
    "votes",
    "jury_pools",
    "milestones",
    "reputation_events",
    "notifications",
    "sources",
    "dao_proposals",
    "anchor_batches",
    "alembic_version",
)
CORE_COUNTS = ("users", "commitments", "evidence", "votes")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a restored Vouch database")
    parser.add_argument(
        "--url",
        default=os.environ.get("RESTORE_DATABASE_URL", ""),
        help="Postgres URL to check (default: RESTORE_DATABASE_URL)",
    )
    args = parser.parse_args()
    if not args.url:
        print("FAIL: set RESTORE_DATABASE_URL or pass --url")
        return 2

    failures: list[str] = []
    try:
        with psycopg.connect(args.url, connect_timeout=15) as conn:
            existing = {
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'"
                ).fetchall()
            }
            for table in TABLES:
                if table not in existing:
                    failures.append(f"missing table: {table}")

            if "alembic_version" in existing:
                version = conn.execute(
                    "SELECT version_num FROM alembic_version"
                ).fetchone()
                if version is None:
                    failures.append("alembic_version has no row")
                else:
                    print(f"alembic head: {version[0]}")

            for table in CORE_COUNTS:
                if table in existing:
                    count = conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                    print(f"{table}: {count} rows")
                    if count == 0:
                        failures.append(f"{table} is empty; restore may be incomplete")
    except Exception as exc:  # noqa: BLE001 - a check reports, it does not raise
        print(f"FAIL: cannot read database: {exc}")
        return 1

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print("PASS: restore looks complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
