"""Scheduled background worker for nightly reconciliation (and Milestone 5 risk explanations)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import signal
import sys
import time
import psycopg

from app.config import settings
from app.db.migrate import apply_migrations
from app.errors import AppError
from app.services.reconciliation import cleanup_old_idempotency_keys, run_reconciliation
from app.services.risk import explain_unexplained_risk_flags


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [worker] %(levelname)s %(message)s",
)
logger = logging.getLogger("wallet.worker")

_running = True


def _handle_sigterm(signum, frame):
    global _running
    logger.info("Received signal %s, shutting down worker...", signum)
    _running = False


signal.signal(signal.SIGTERM, _handle_sigterm)
signal.signal(signal.SIGINT, _handle_sigterm)


def run_nightly_cycle(database_url: str | None = None) -> dict:
    """Execute one nightly reconciliation + idempotency cleanup cycle."""
    dsn = database_url or settings.database_url
    with psycopg.connect(dsn) as conn:
        try:
            report = run_reconciliation(conn)
            logger.info(
                "Reconciliation run_id=%s status=%s issues_found=%s",
                report["run_id"],
                report["status"],
                report["issues_found"],
            )
        except AppError as exc:
            if exc.code == "JOB_ALREADY_RUNNING":
                logger.info("Reconciliation skipped: another instance holds job_locks")
                return {"skipped": True}
            raise

        deleted = cleanup_old_idempotency_keys(conn, hours=24)
        if deleted:
            logger.info("Pruned %s expired idempotency_keys (>24h)", deleted)

        explained = explain_unexplained_risk_flags(conn)
        if explained:
            logger.info("Explained %s risk_flags via LLM", explained)
        return report


def seconds_until_next_run(hour: int, minute: int, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def main() -> None:
    apply_migrations(settings.database_url)
    logger.info(
        "Worker started. Nightly reconciliation scheduled at %02d:%02d UTC",
        settings.reconciliation_cron_hour,
        settings.reconciliation_cron_minute,
    )
    while _running:
        wait_secs = seconds_until_next_run(
            settings.reconciliation_cron_hour,
            settings.reconciliation_cron_minute,
        )
        logger.info("Sleeping %.0f seconds until next nightly run", wait_secs)
        # Sleep in small chunks so SIGTERM exits promptly
        slept = 0.0
        while _running and slept < wait_secs:
            chunk = min(5.0, wait_secs - slept)
            time.sleep(chunk)
            slept += chunk

        if not _running:
            break

        try:
            run_nightly_cycle(settings.database_url)
        except Exception:
            logger.exception("Nightly reconciliation cycle failed")


if __name__ == "__main__":
    if "--run-once" in sys.argv:
        apply_migrations(settings.database_url)
        print(run_nightly_cycle(settings.database_url))
    else:
        main()
