import logging
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from apscheduler.schedulers.blocking import BlockingScheduler
from app.database.connection import SessionLocal
from app.services.firms_service import run_ingestion

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def scheduled_ingestion():
    db = SessionLocal()
    try:
        summary = run_ingestion(db)
        logger.info(f"[SCHEDULER] Ingestion run complete: {summary}")
    finally:
        db.close()


if __name__ == "__main__":
    scheduler = BlockingScheduler()

    # Runs every 30 minutes. FIRMS NRT data itself only updates every
    # few hours, so 30 min is a safe, non-wasteful polling interval.
    scheduler.add_job(scheduled_ingestion, "interval", minutes=30)

    logger.info("[SCHEDULER] Starting — ingestion will run every 30 minutes")

    # Run once immediately on startup, then let the interval take over
    scheduled_ingestion()

    scheduler.start()