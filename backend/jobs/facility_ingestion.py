import logging
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.connection import SessionLocal
from app.services.overpass_client import fetch_maharashtra_facilities
from app.services.overpass_parser import parse_overpass_elements
from app.database.repository import insert_facility

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    logger.info("[FACILITIES] Fetch started")
    elements = fetch_maharashtra_facilities()

    facilities = parse_overpass_elements(elements)

    db = SessionLocal()
    inserted = 0
    duplicates = 0
    try:
        for facility in facilities:
            result = insert_facility(db, facility)
            if result is not None:
                inserted += 1
            else:
                duplicates += 1
    finally:
        db.close()

    logger.info(f"[DATABASE] {len(facilities)} facilities processed")
    logger.info(f"[DATABASE] {inserted} inserted")
    logger.info(f"[DATABASE] {duplicates} duplicates skipped")
    print(f"\nDone: {inserted} inserted, {duplicates} duplicates")


if __name__ == "__main__":
    main()