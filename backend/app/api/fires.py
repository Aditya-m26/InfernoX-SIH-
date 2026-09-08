from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.database.repository import get_fires, get_fire_by_id
from app.schemas.fire import FireDetectionOut
from app.database import repository

router = APIRouter()


@router.get("/fires", response_model=list[FireDetectionOut])
def list_fires(
    page: int = Query(1, ge=1),
    limit: int = Query(100, ge=1, le=1000),
    hours: Optional[int] = Query(None, ge=1),
    days: Optional[int] = Query(None, ge=1),
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    min_confidence: Optional[int] = None,
    min_lat: Optional[float] = Query(None, ge=-90, le=90),
    max_lat: Optional[float] = Query(None, ge=-90, le=90),
    min_lon: Optional[float] = Query(None, ge=-180, le=180),
    max_lon: Optional[float] = Query(None, ge=-180, le=180),
    db: Session = Depends(get_db),
):
    return get_fires(
        db,
        page=page,
        limit=limit,
        hours=hours,
        days=days,
        start_date=start_date,
        end_date=end_date,
        min_confidence=min_confidence,
        min_lat=min_lat,
        max_lat=max_lat,
        min_lon=min_lon,
        max_lon=max_lon,
    )


@router.get("/fires/{fire_id}", response_model=FireDetectionOut)
def get_fire(fire_id: int, db: Session = Depends(get_db)):
    fire = get_fire_by_id(db, fire_id)
    if fire is None:
        raise HTTPException(status_code=404, detail="Fire detection not found")
    return fire

@router.get("/fires/{fire_id}/detail")
def get_fire_detail(fire_id: int, db: Session = Depends(get_db)):
    result = repository.get_fire_detail(db, fire_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Fire not found")

    fire = result["fire"]
    classification = result["classification"]
    features = result["features"]
    label = result["label"]

    return {
        "fire_id": fire.id,
        "latitude": fire.latitude,
        "longitude": fire.longitude,
        "brightness": fire.brightness,
        "frp": fire.frp,
        "acquired_at": fire.acquired_at,
        "day_night": fire.day_night,
        "firms_confidence": fire.confidence,
        "classification": {
            "predicted_class": classification.classification if classification else None,
            "model_confidence": classification.confidence if classification else None,
            "model_version": classification.model_version if classification else None,
        } if classification else None,
        "ground_truth_label": {
            "label": label.label,
            "confidence": label.confidence,
            "source": label.label_source,
        } if label else None,
        "context": {
            "land_cover": features.land_cover if features else None,
            "nearest_facility_name": features.nearest_facility_name if features else None,
            "nearest_facility_type": features.nearest_facility_type if features else None,
            "distance_to_facility_m": features.distance_to_facility_m if features else None,
        } if features else None,
        "event_id": result["event_id"],
    }

@router.get("/events/{event_id}/trail")
def get_event_trail(event_id: int, db: Session = Depends(get_db)):
    result = repository.get_event_trail(db, event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event not found")

    event = result["event"]
    fires = result["fires"]

    return {
        "event_id": event.id,
        "first_seen": event.first_seen,
        "last_seen": event.last_seen,
        "observation_count": event.observation_count,
        "distinct_pass_count": event.distinct_pass_count,
        "trail": [
            {
                "fire_id": f.id,
                "latitude": f.latitude,
                "longitude": f.longitude,
                "acquired_at": f.acquired_at,
                "brightness": f.brightness,
                "frp": f.frp,
            }
            for f in fires
        ],
    }