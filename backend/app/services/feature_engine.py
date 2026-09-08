import logging
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.landcover_client import get_landcover_class

logger = logging.getLogger(__name__)


def get_nearest_facility(db: Session, fire_id: int) -> dict:
    """
    Finds the nearest industrial facility to a given fire using PostGIS's
    KNN operator (<->), then computes the real distance in meters.
    """
    query = text("""
        SELECT
            i.facility_type,
            i.name,
            ST_Distance(f.geometry::geography, i.geometry::geography) AS distance_m
        FROM fire_detections f
        CROSS JOIN LATERAL (
            SELECT facility_type, name, geometry
            FROM industrial_facilities
            ORDER BY geometry <-> f.geometry
            LIMIT 1
        ) i
        WHERE f.id = :fire_id
    """)

    result = db.execute(query, {"fire_id": fire_id}).fetchone()

    if result is None:
        return {"distance_to_facility_m": None, "nearest_facility_type": None, "nearest_facility_name": None}

    return {
        "distance_to_facility_m": round(result.distance_m, 1),
        "nearest_facility_type": result.facility_type,
        "nearest_facility_name": result.name,
    }


def generate_features_for_fire(db: Session, fire_id: int, latitude: float, longitude: float) -> dict:
    """
    Computes the full feature set for a single fire detection.
    Never raises — missing pieces (e.g. failed land cover lookup) become None
    rather than blocking the whole feature row.
    """
    spatial = get_nearest_facility(db, fire_id)

    try:
        land_cover = get_landcover_class(latitude, longitude)
    except Exception as e:
        logger.warning(f"[FEATURES] Land cover lookup failed for fire {fire_id}: {e}")
        land_cover = None

    return {
        "fire_id": fire_id,
        "distance_to_facility_m": spatial["distance_to_facility_m"],
        "nearest_facility_type": spatial["nearest_facility_type"],
        "nearest_facility_name": spatial["nearest_facility_name"],
        "land_cover": land_cover,
    }