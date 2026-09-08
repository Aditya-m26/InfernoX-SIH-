import logging
from datetime import timedelta
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

SPATIAL_THRESHOLD_METERS = 1500
TEMPORAL_THRESHOLD_HOURS = 72


def find_matching_event(db: Session, lat: float, lon: float, acquired_at):
    """
    Finds the most recently active event within the spatial and temporal
    threshold of a new fire detection. Returns None if no match exists,
    meaning this detection starts a new event.
    """
    query = text("""
        SELECT id, first_seen, last_seen, observation_count
        FROM fire_events
        WHERE ST_DWithin(
                geometry::geography,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :threshold
              )
          AND last_seen >= :min_time
        ORDER BY last_seen DESC
        LIMIT 1
    """)
    min_time = acquired_at - timedelta(hours=TEMPORAL_THRESHOLD_HOURS)

    return db.execute(query, {
        "lon": lon,
        "lat": lat,
        "threshold": SPATIAL_THRESHOLD_METERS,
        "min_time": min_time,
    }).fetchone()