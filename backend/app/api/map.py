from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.connection import get_db

router = APIRouter(prefix="/api", tags=["map"])


@router.get("/map-points")
def get_map_points(
    db: Session = Depends(get_db),
    limit: int = 10000,
):
    limit = min(max(limit, 1), 20000)

    query = text("""
        SELECT
            id,
            latitude,
            longitude,
            acquired_at,
            confidence,
            brightness,
            frp,
            day_night,
            satellite,
            instrument
        FROM fire_detections
        ORDER BY acquired_at DESC
        LIMIT :limit
    """)

    rows = db.execute(query, {"limit": limit}).mappings().all()

    return {
        "count": len(rows),
        "points": [dict(row) for row in rows]
    }