import logging
import os
import sys
import time

# Allow running this script directly with:
# python jobs/backfill_historical_firms.py
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database.connection import SessionLocal
from app.services.parser import parse_firms_csv
from app.database.repository import insert_fire


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)


# ============================================================
# CONFIGURATION
# ============================================================

CSV_FILE = r"C:\Users\adity\Downloads\DL_FIRE_J2V-C2_800808\fire_nrt_J2V-C2_800808.csv"

DATA_SOURCE = "NASA_FIRMS_NOAA21_BACKFILL"


def main():
    start_time = time.perf_counter()

    print("=" * 70)
    print("NASA FIRMS HISTORICAL BACKFILL")
    print("Satellite: NOAA-21 (J2)")
    print("=" * 70)

    # --------------------------------------------------------
    # 1. Check that the CSV exists
    # --------------------------------------------------------

    if not os.path.isfile(CSV_FILE):
        print(f"\nERROR: CSV file not found:")
        print(CSV_FILE)
        return

    file_size_mb = os.path.getsize(CSV_FILE) / (1024 * 1024)

    print(f"\nCSV file:")
    print(CSV_FILE)
    print(f"File size: {file_size_mb:.2f} MB")

    # --------------------------------------------------------
    # 2. Read the CSV
    # --------------------------------------------------------

    print("\n[1/3] Reading CSV...")

    with open(CSV_FILE, "r", encoding="utf-8-sig") as file:
        csv_text = file.read()

    raw_row_count = max(len(csv_text.splitlines()) - 1, 0)

    print(f"Raw CSV rows: {raw_row_count:,}")

    # --------------------------------------------------------
    # 3. Parse using the EXISTING FIRMS parser
    # --------------------------------------------------------

    print("\n[2/3] Parsing FIRMS records...")

    parse_start = time.perf_counter()

    detections = parse_firms_csv(
        csv_text,
        source=DATA_SOURCE,
    )

    parse_time = time.perf_counter() - parse_start

    invalid = raw_row_count - len(detections)

    print(f"Valid records:   {len(detections):,}")
    print(f"Invalid records: {invalid:,}")
    print(f"Parsing time:    {parse_time:.2f} seconds")

    # --------------------------------------------------------
    # 4. Insert into database
    # --------------------------------------------------------

    print("\n[3/3] Inserting into database...")
    print("This may take some time because each detection is")
    print("inserted through the existing repository function.")

    db = SessionLocal()

    inserted = 0
    duplicates = 0

    try:
        for index, detection in enumerate(detections, start=1):

            result = insert_fire(db, detection)

            if result is not None:
                inserted += 1
            else:
                duplicates += 1

            # Progress every 500 records
            if index % 500 == 0 or index == len(detections):
                elapsed = time.perf_counter() - start_time

                print(
                    f"Progress: {index:,}/{len(detections):,} "
                    f"| inserted={inserted:,} "
                    f"| duplicates={duplicates:,} "
                    f"| elapsed={elapsed:.1f}s"
                )

    finally:
        db.close()

    # --------------------------------------------------------
    # 5. Final summary
    # --------------------------------------------------------

    total_time = time.perf_counter() - start_time

    print("\n" + "=" * 70)
    print("BACKFILL COMPLETE")
    print("=" * 70)

    print(f"Raw CSV rows : {raw_row_count:,}")
    print(f"Valid rows   : {len(detections):,}")
    print(f"Invalid rows : {invalid:,}")
    print(f"Inserted     : {inserted:,}")
    print(f"Duplicates   : {duplicates:,}")
    print(f"Total time   : {total_time:.2f} seconds")
    print(f"Total time   : {total_time / 60:.2f} minutes")
    print("=" * 70)


if __name__ == "__main__":
    main()