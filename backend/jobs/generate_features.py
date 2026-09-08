import logging
import sys
import os
import time

sys.path.append(
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)

from sqlalchemy import text
from app.database.connection import SessionLocal

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

BATCH_SIZE = 5000


def main():
    start_time = time.perf_counter()
    db = SessionLocal()

    try:
        total = db.execute(
            text("""
                SELECT COUNT(*)
                FROM fire_detections f
                LEFT JOIN ml_features m
                    ON m.fire_id = f.id
                WHERE m.fire_id IS NULL
            """)
        ).scalar()

        logger.info(
            f"[FEATURES] Fires requiring features: {total:,}"
        )

        last_id = 0
        processed = 0

        while True:

            rows = db.execute(
                text("""
                    SELECT
                        f.id AS fire_id,
                        ST_Distance(
                            f.geometry::geography,
                            i.geometry::geography
                        ) AS distance_m,
                        i.facility_type,
                        i.name
                    FROM fire_detections f
                    LEFT JOIN ml_features m
                        ON m.fire_id = f.id
                    LEFT JOIN LATERAL (
                        SELECT
                            geometry,
                            facility_type,
                            name
                        FROM industrial_facilities
                        ORDER BY geometry <-> f.geometry
                        LIMIT 1
                    ) i ON TRUE
                    WHERE m.fire_id IS NULL
                      AND f.id > :last_id
                    ORDER BY f.id
                    LIMIT :batch_size
                """),
                {
                    "last_id": last_id,
                    "batch_size": BATCH_SIZE,
                },
            ).mappings().all()

            if not rows:
                break

            values = [
                {
                    "fire_id": row["fire_id"],
                    "distance_to_facility_m": (
                        round(float(row["distance_m"]), 1)
                        if row["distance_m"] is not None
                        else None
                    ),
                    "nearest_facility_type": row["facility_type"],
                    "nearest_facility_name": row["name"],
                    "land_cover": None,
                }
                for row in rows
            ]

            db.execute(
                text("""
                    INSERT INTO ml_features (
                        fire_id,
                        distance_to_facility_m,
                        nearest_facility_type,
                        nearest_facility_name,
                        land_cover
                    )
                    VALUES (
                        :fire_id,
                        :distance_to_facility_m,
                        :nearest_facility_type,
                        :nearest_facility_name,
                        :land_cover
                    )
                    ON CONFLICT (fire_id)
                    DO NOTHING
                """),
                values,
            )

            db.commit()

            processed += len(rows)
            last_id = rows[-1]["fire_id"]

            elapsed = time.perf_counter() - start_time
            rate = processed / elapsed if elapsed else 0
            remaining = max(total - processed, 0)
            eta = remaining / rate if rate else 0

            logger.info(
                f"[FEATURES] "
                f"{processed:,}/{total:,} "
                f"({processed / total * 100:.1f}%) | "
                f"{rate:.1f} fires/sec | "
                f"ETA {eta / 60:.1f} min"
            )

        elapsed = time.perf_counter() - start_time

        logger.info(
            f"[FEATURES] COMPLETE | "
            f"Processed {processed:,} | "
            f"Time {elapsed / 60:.2f} min"
        )

    finally:
        db.close()


if __name__ == "__main__":
    main()