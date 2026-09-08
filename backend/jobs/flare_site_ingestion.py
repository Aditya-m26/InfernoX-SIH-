import logging
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.connection import SessionLocal
from app.services.flare_parser import parse_flare_csv
from app.database.repository import insert_flare_site

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

CSV_PATH = "data_cache/flare_survey/eog_global_flare_survey_2019_flare_list.csv"
SURVEY_YEAR = 2019


def main():
    sites = parse_flare_csv(CSV_PATH, survey_year=SURVEY_YEAR, country_iso="IND")

    db = SessionLocal()
    inserted = 0
    duplicates = 0
    try:
        for site in sites:
            result = insert_flare_site(db, site)
            if result is not None:
                inserted += 1
            else:
                duplicates += 1
    finally:
        db.close()

    logger.info(f"[FLARES] {inserted} inserted, {duplicates} duplicates")
    print(f"\nDone: {inserted} inserted, {duplicates} duplicates")


if __name__ == "__main__":
    main()
    