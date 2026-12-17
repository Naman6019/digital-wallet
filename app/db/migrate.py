"""Idempotent SQL migration runner using raw psycopg transactions."""

from __future__ import annotations

import os
from pathlib import Path
import psycopg


DEFAULT_DATABASE_URL = "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet"
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def apply_migrations(database_url: str | None = None, migrations_dir: Path | None = None) -> list[str]:
    """Apply all unapplied .sql migration files in lexical order.

    Returns the list of migration filenames applied in this call.
    """
    dsn = database_url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    mdir = migrations_dir or MIGRATIONS_DIR
    sql_files = sorted(mdir.glob("*.sql"))
    applied_now: list[str] = []

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version     TEXT PRIMARY KEY,
                        applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                    """
                )

        for sql_file in sql_files:
            version = sql_file.name
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,))
                    if cur.fetchone() is not None:
                        continue
                    sql_text = sql_file.read_text(encoding="utf-8")
                    cur.execute(sql_text)
                    cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
                    applied_now.append(version)

    return applied_now


if __name__ == "__main__":
    applied = apply_migrations()
    print(f"Applied migrations: {applied}")
