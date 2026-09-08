import logging
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from app.database.connection import SessionLocal
from sqlalchemy import text

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

logger = logging.getLogger(__name__)


def main():
    db = SessionLocal()

    try:
        logger.info("=" * 70)
        logger.info("[LABELS] BULK LABEL GENERATION")
        logger.info("=" * 70)

        # ============================================================
        # STEP 1 — INDUSTRIAL FIRE
        # ============================================================

        logger.info("[LABELS] Step 1 — Industrial proximity")

        result = db.execute(text("""
            INSERT INTO fire_labels (
                fire_id,
                label,
                label_source,
                confidence,
                match_distance_m,
                created_at
            )
            SELECT
                mf.fire_id,
                'industrial_fire',
                'osm_facility_proximity_heuristic',
                CASE
                    WHEN mf.distance_to_facility_m <= 500
                        THEN 'high'
                    ELSE 'medium'
                END,
                mf.distance_to_facility_m,
                NOW()
            FROM ml_features mf
            WHERE mf.distance_to_facility_m <= 2000
              AND mf.nearest_facility_type IN (
                    'power_plant',
                    'mining',
                    'works',
                    'industrial_zone'
              )
              AND NOT EXISTS (
                    SELECT 1
                    FROM fire_labels fl
                    WHERE fl.fire_id = mf.fire_id
              )
            ON CONFLICT (fire_id) DO NOTHING
        """))

        db.commit()

        logger.info(
            "[LABELS] Industrial created: %s",
            result.rowcount
        )


        # ============================================================
        # STEP 2 — PERSISTENT THERMAL SOURCE
        # ============================================================

        logger.info("[LABELS] Step 2 — Known flare sites")

        result = db.execute(text("""
            INSERT INTO fire_labels (
                fire_id,
                label,
                label_source,
                confidence,
                match_distance_m,
                created_at
            )
            SELECT
                f.id,
                'persistent_thermal_source',
                'viirs_nightfire_2019',
                'high',
                ST_Distance(
                    f.geometry::geography,
                    k.geometry::geography
                ),
                NOW()
            FROM fire_detections f
            CROSS JOIN LATERAL (
                SELECT geometry
                FROM known_flare_sites k
                WHERE ST_DWithin(
                    f.geometry::geography,
                    k.geometry::geography,
                    1000
                )
                ORDER BY f.geometry <-> k.geometry
                LIMIT 1
            ) k
            WHERE NOT EXISTS (
                SELECT 1
                FROM fire_labels fl
                WHERE fl.fire_id = f.id
            )
            ON CONFLICT (fire_id) DO NOTHING
        """))

        db.commit()

        logger.info(
            "[LABELS] Flare labels created: %s",
            result.rowcount
        )


        # ============================================================
        # STEP 3 — AGRICULTURAL BURNING
        #
        # Only assign when the evidence actually supports it.
        # ============================================================

        logger.info("[LABELS] Step 3 — Agricultural burning")

        result = db.execute(text("""
            INSERT INTO fire_labels (
                fire_id,
                label,
                label_source,
                confidence,
                match_distance_m,
                created_at
            )
            SELECT
                mf.fire_id,
                'agricultural_burning',
                'landcover_season_heuristic',
                'low',
                mf.distance_to_facility_m,
                NOW()
            FROM ml_features mf
            JOIN fire_detections f
                ON f.id = mf.fire_id
            WHERE mf.land_cover = 'cropland'
              AND EXTRACT(
                    MONTH FROM f.acquired_at
                  ) IN (10, 11, 12, 1, 2, 3)
              AND NOT EXISTS (
                    SELECT 1
                    FROM fire_labels fl
                    WHERE fl.fire_id = mf.fire_id
              )
            ON CONFLICT (fire_id) DO NOTHING
        """))

        db.commit()

        logger.info(
            "[LABELS] Agricultural created: %s",
            result.rowcount
        )


        # ============================================================
        # STEP 4 — WILDFIRE
        # ============================================================

        logger.info("[LABELS] Step 4 — Wildfire")

        result = db.execute(text("""
            INSERT INTO fire_labels (
                fire_id,
                label,
                label_source,
                confidence,
                match_distance_m,
                created_at
            )
            SELECT
                mf.fire_id,
                'wildfire',
                'landcover_isolation_heuristic',
                'low',
                mf.distance_to_facility_m,
                NOW()
            FROM ml_features mf
            WHERE mf.land_cover = 'tree_cover'
              AND (
                    mf.distance_to_facility_m IS NULL
                    OR mf.distance_to_facility_m > 2000
              )
              AND NOT EXISTS (
                    SELECT 1
                    FROM fire_labels fl
                    WHERE fl.fire_id = mf.fire_id
              )
            ON CONFLICT (fire_id) DO NOTHING
        """))

        db.commit()

        logger.info(
            "[LABELS] Wildfire created: %s",
            result.rowcount
        )


        # ============================================================
        # FINAL REPORT
        # ============================================================

        rows = db.execute(text("""
            SELECT
                label,
                confidence,
                COUNT(*) AS count
            FROM fire_labels
            GROUP BY label, confidence
            ORDER BY label, confidence
        """)).fetchall()

        total = db.execute(
            text("SELECT COUNT(*) FROM fire_labels")
        ).scalar()

        unlabeled = db.execute(text("""
            SELECT COUNT(*)
            FROM fire_detections f
            WHERE NOT EXISTS (
                SELECT 1
                FROM fire_labels fl
                WHERE fl.fire_id = f.id
            )
        """)).scalar()

        print("\n" + "=" * 60)
        print("LABEL GENERATION COMPLETE")
        print("=" * 60)

        for row in rows:
            print(
                f"{row.label:30} "
                f"{row.confidence:8} "
                f"{row.count}"
            )

        print("-" * 60)
        print(f"TOTAL LABELS     : {total}")
        print(f"REMAINING        : {unlabeled}")
        print("=" * 60)

    except Exception:
        db.rollback()
        logger.exception("[LABELS] FAILED")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()