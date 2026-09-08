import logging
from sqlalchemy.orm import Session

from app.services.firms_client import fetch_firms_csv
from app.services.parser import parse_firms_csv
from app.database.repository import insert_fire

logger = logging.getLogger(__name__)


def run_ingestion(db: Session) -> dict:
    """
    Full ingestion pipeline: fetch -> parse -> validate -> insert.
    Returns a summary dict, and never raises — errors are caught and logged
    so a broken FIRMS fetch doesn't crash the whole job or API.
    """
    summary = {
        "fetched": 0,
        "valid": 0,
        "invalid": 0,
        "inserted": 0,
        "duplicates": 0,
        "error": None,
    }

    logger.info("[FIRMS] Fetch started")
    try:
        csv_text = fetch_firms_csv()
    except Exception as e:
        logger.error(f"[FIRMS] Fetch failed: {e}")
        summary["error"] = str(e)
        return summary  # existing DB data is untouched; API keeps serving old data

    raw_row_count = max(len(csv_text.splitlines()) - 1, 0)  # minus header
    summary["fetched"] = raw_row_count
    logger.info(f"[FIRMS] {raw_row_count} records received")

    detections = parse_firms_csv(csv_text)
    summary["valid"] = len(detections)
    summary["invalid"] = raw_row_count - len(detections)
    logger.info(f"[VALIDATION] {summary['invalid']} invalid records")

    inserted = 0
    duplicates = 0
    for detection in detections:
        result = insert_fire(db, detection)
        if result is not None:
            inserted += 1
        else:
            duplicates += 1

    summary["inserted"] = inserted
    summary["duplicates"] = duplicates

    logger.info(f"[DATABASE] {len(detections)} records processed")
    logger.info(f"[DATABASE] {inserted} inserted")
    logger.info(f"[DATABASE] {duplicates} duplicates skipped")

    return summary