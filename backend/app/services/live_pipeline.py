import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.firms_service import run_ingestion

logger = logging.getLogger(__name__)


def run_live_pipeline(db: Session) -> dict:
    """
    Master live-update pipeline.

    1. Fetch latest NASA FIRMS data
    2. Insert new detections
    3. Generate fast spatial features for new detections
    4. Return a compact status summary

    Intentionally does NOT run:
    - remote ESA WorldCover sampling
    - expensive historical event clustering
    """

    logger.info("=" * 60)
    logger.info("[LIVE] STARTING LIVE PIPELINE")
    logger.info("=" * 60)

    # ---------------------------------------------------------
    # STEP 1 — NASA FIRMS ingestion
    # ---------------------------------------------------------
    logger.info("[LIVE] STEP 1/2 — Fetching NASA FIRMS data...")

    ingestion_result = run_ingestion(db)

    logger.info(f"[LIVE] FIRMS ingestion complete: {ingestion_result}")

    # ---------------------------------------------------------
    # STEP 2 — Fast feature generation
    # ---------------------------------------------------------
    logger.info("[LIVE] STEP 2/2 — Generating spatial features...")

    feature_result = db.execute(
        text(
            """
            INSERT INTO ml_features (
                fire_id,
                distance_to_facility_m,
                nearest_facility_type,
                nearest_facility_name,
                land_cover,
                computed_at
            )
            SELECT
                f.id,
                nearest.distance_m,
                nearest.facility_type,
                nearest.name,
                NULL,
                NOW()
            FROM fire_detections f

            CROSS JOIN LATERAL (
                SELECT
                    i.facility_type,
                    i.name,
                    ST_Distance(
                        f.geometry::geography,
                        i.geometry::geography
                    ) AS distance_m
                FROM industrial_facilities i
                ORDER BY f.geometry <-> i.geometry
                LIMIT 1
            ) nearest

            LEFT JOIN ml_features existing
                ON existing.fire_id = f.id

            WHERE existing.fire_id IS NULL

            ON CONFLICT (fire_id) DO NOTHING
            """
        )
    )

    db.commit()

    features_created = feature_result.rowcount

    logger.info(
        f"[LIVE] Spatial features generated: {features_created}"
    )

    # ---------------------------------------------------------
    # SUMMARY
    # ---------------------------------------------------------
    total_fires = db.execute(
        text("SELECT COUNT(*) FROM fire_detections")
    ).scalar()

    total_features = db.execute(
        text("SELECT COUNT(*) FROM ml_features")
    ).scalar()

    latest_detection = db.execute(
        text(
            """
            SELECT acquired_at
            FROM fire_detections
            ORDER BY acquired_at DESC
            LIMIT 1
            """
        )
    ).scalar()

    result = {
        "status": "success",
        "pipeline": "live_update",
        "ingestion": ingestion_result,
        "features_created": features_created,
        "total_detections": total_fires,
        "total_features": total_features,
        "latest_detection": latest_detection,
    }

    logger.info("=" * 60)
    logger.info("[LIVE] PIPELINE COMPLETE")
    logger.info(f"[LIVE] Total detections : {total_fires}")
    logger.info(f"[LIVE] Total features   : {total_features}")
    logger.info(f"[LIVE] Latest detection : {latest_detection}")
    logger.info("=" * 60)

    return result