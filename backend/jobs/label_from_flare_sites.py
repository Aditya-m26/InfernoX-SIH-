import logging
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database.connection import SessionLocal
from app.database.models import FireLabel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# VIIRS pixels are ~375m; flare site coordinates carry their own uncertainty,
# so we use roughly 2x pixel size as a reasonable "same location" threshold.
MATCH_THRESHOLD_METERS = 750


def main():
    db = SessionLocal()
    try:
        query = text("""
            SELECT f.id AS fire_id, s.catalog_id,
                   ST_Distance(f.geometry::geography, s.geometry::geography) AS distance_m
            FROM fire_detections f
            JOIN known_flare_sites s
              ON ST_DWithin(f.geometry::geography, s.geometry::geography, :threshold)
            LEFT JOIN fire_labels fl ON fl.fire_id = f.id
            WHERE fl.fire_id IS NULL
        """)

        matches = db.execute(query, {"threshold": MATCH_THRESHOLD_METERS}).fetchall()
        logger.info(f"[LABELS] Found {len(matches)} fires matching known flare sites")

        for match in matches:
            label = FireLabel(
                fire_id=match.fire_id,
                label="persistent_thermal_source",
                label_source="viirs_nightfire_2019",
                confidence="high",
                match_distance_m=round(match.distance_m, 1),
            )
            db.add(label)

        db.commit()
        logger.info(f"[LABELS] {len(matches)} labels created")
        print(f"\nDone: {len(matches)} fires labeled as persistent_thermal_source")

    finally:
        db.close()


if __name__ == "__main__":
    main()
    