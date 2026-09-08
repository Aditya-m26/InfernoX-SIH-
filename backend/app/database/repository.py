from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from datetime import datetime, timedelta

from app.database.models import (
    FireDetection, FireEvent, FireEventMember,
    IndustrialFacility, MLFeatures, KnownFlareSite,
)
from app.schemas.fire import FireDetectionCreate
from app.database import models
from app.services import facility_label_engine
from app.services import agri_label_engine
from app.services import wildfire_label_engine


def insert_fire(db: Session, fire: FireDetectionCreate) -> FireDetection | None:
    """
    Insert a single fire detection.
    Returns the created record, or None if it was a duplicate (skipped).
    """
    point = from_shape(Point(fire.longitude, fire.latitude), srid=4326)

    db_fire = FireDetection(
        latitude=fire.latitude,
        longitude=fire.longitude,
        geometry=point,
        acquired_at=fire.acquired_at,
        satellite=fire.satellite,
        instrument=fire.instrument,
        confidence=fire.confidence,
        brightness=fire.brightness,
        frp=fire.frp,
        day_night=fire.day_night,
        source=fire.source,
    )

    db.add(db_fire)
    try:
        db.commit()
        db.refresh(db_fire)
        return db_fire
    except IntegrityError:
        # This fires when the natural-key UniqueConstraint is violated —
        # i.e. we've already stored this exact detection. Skip it.
        db.rollback()
        return None


def get_fire_by_id(db: Session, fire_id: int) -> FireDetection | None:
    return db.query(FireDetection).filter(FireDetection.id == fire_id).first()


def get_fires(
    db: Session,
    page: int = 1,
    limit: int = 100,
    hours: int = None,
    days: int = None,
    start_date=None,
    end_date=None,
    min_confidence: int = None,
    min_lat: float = None,
    max_lat: float = None,
    min_lon: float = None,
    max_lon: float = None,
):
    query = db.query(FireDetection)

    if hours is not None:
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        query = query.filter(FireDetection.acquired_at >= cutoff)
    elif days is not None:
        cutoff = datetime.utcnow() - timedelta(days=days)
        query = query.filter(FireDetection.acquired_at >= cutoff)

    if start_date:
        query = query.filter(FireDetection.acquired_at >= start_date)
    if end_date:
        query = query.filter(FireDetection.acquired_at <= end_date)
    if min_confidence is not None:
        query = query.filter(FireDetection.confidence >= min_confidence)
    if min_lat is not None:
        query = query.filter(FireDetection.latitude >= min_lat)
    if max_lat is not None:
        query = query.filter(FireDetection.latitude <= max_lat)
    if min_lon is not None:
        query = query.filter(FireDetection.longitude >= min_lon)
    if max_lon is not None:
        query = query.filter(FireDetection.longitude <= max_lon)

    query = query.order_by(FireDetection.acquired_at.desc())

    offset = (page - 1) * limit
    return query.offset(offset).limit(limit).all()



def insert_facility(db: Session, facility: dict) -> IndustrialFacility | None:
    """
    Insert a single industrial facility.
    Returns the created record, or None if it was a duplicate (skipped).
    """
    point = from_shape(Point(facility["longitude"], facility["latitude"]), srid=4326)

    db_facility = IndustrialFacility(
        osm_id=facility["osm_id"],
        osm_type=facility["osm_type"],
        name=facility["name"],
        facility_type=facility["facility_type"],
        latitude=facility["latitude"],
        longitude=facility["longitude"],
        geometry=point,
    )

    db.add(db_facility)
    try:
        db.commit()
        db.refresh(db_facility)
        return db_facility
    except IntegrityError:
        db.rollback()
        return None

def upsert_ml_features(db: Session, features: dict) -> MLFeatures:
    """
    Inserts or updates the ml_features row for a given fire_id.
    """
    existing = db.query(MLFeatures).filter(MLFeatures.fire_id == features["fire_id"]).first()

    if existing:
        for key, value in features.items():
            setattr(existing, key, value)
        db.commit()
        db.refresh(existing)
        return existing

    new_row = MLFeatures(**features)
    db.add(new_row)
    db.commit()
    db.refresh(new_row)
    return new_row

def create_fire_event(db: Session, latitude: float, longitude: float, acquired_at) -> FireEvent:
    point = from_shape(Point(longitude, latitude), srid=4326)
    event = FireEvent(
        first_seen=acquired_at,
        last_seen=acquired_at,
        observation_count=1,
        latitude=latitude,
        longitude=longitude,
        geometry=point,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def event_has_pass(db: Session, event_id: int, acquired_at) -> bool:
    """Checks whether this event already has a member detection from this exact timestamp."""
    query = text("""
        SELECT 1 FROM fire_event_members m
        JOIN fire_detections f ON m.fire_id = f.id
        WHERE m.event_id = :event_id AND f.acquired_at = :acquired_at
        LIMIT 1
    """)
    return db.execute(query, {"event_id": event_id, "acquired_at": acquired_at}).fetchone() is not None


def extend_fire_event(db: Session, event_id: int, acquired_at, is_new_pass: bool) -> None:
    event = db.query(FireEvent).filter(FireEvent.id == event_id).first()
    if event:
        event.last_seen = max(event.last_seen, acquired_at)
        event.observation_count += 1
        if is_new_pass:
            event.distinct_pass_count += 1
        db.commit()


def add_event_member(db: Session, event_id: int, fire_id: int) -> None:
    member = FireEventMember(event_id=event_id, fire_id=fire_id)
    db.add(member)
    db.commit()


def get_unassigned_fires(db: Session):
    """Fires that haven't yet been assigned to any event, oldest first."""
    query = text("""
        SELECT f.id, f.latitude, f.longitude, f.acquired_at
        FROM fire_detections f
        LEFT JOIN fire_event_members m ON f.id = m.fire_id
        WHERE m.fire_id IS NULL
        ORDER BY f.acquired_at ASC
    """)
    return db.execute(query).fetchall()



def insert_flare_site(db: Session, site: dict) -> KnownFlareSite | None:
    point = from_shape(Point(site["longitude"], site["latitude"]), srid=4326)

    db_site = KnownFlareSite(
        catalog_id=site["catalog_id"],
        country_iso=site["country_iso"],
        latitude=site["latitude"],
        longitude=site["longitude"],
        geometry=point,
        avg_temp_k=site["avg_temp_k"],
        flare_type=site["flare_type"],
        survey_year=site["survey_year"],
    )
    db.add(db_site)
    try:
        db.commit()
        db.refresh(db_site)
        return db_site
    except IntegrityError:
        db.rollback()
        return None

def get_facility_proximity_candidates(db):
    """ml_features rows with a qualifying nearby facility type."""
    return (
        db.query(models.MLFeatures)
        .filter(models.MLFeatures.distance_to_facility_m.isnot(None))
        .filter(models.MLFeatures.nearest_facility_type.in_(
            facility_label_engine.QUALIFYING_FACILITY_TYPES
        ))
        .all()
    )


def get_already_labeled_fire_ids(db):
    """Fire IDs that already have ANY fire_labels row."""

    return {row.fire_id for row in db.query(models.FireLabel.fire_id).all()}

def get_agricultural_burning_candidates(db):
    return (
        db.query(models.MLFeatures, models.FireDetection.acquired_at)
        .join(models.FireDetection, models.FireDetection.id == models.MLFeatures.fire_id)
        .filter(models.MLFeatures.land_cover == "cropland")
        .all()
    )

def get_wildfire_candidates(db):
    return (
        db.query(models.MLFeatures)
        .filter(models.MLFeatures.land_cover == "tree_cover")
        .all()
    )

def get_labeled_training_rows(db):
    return (
        db.query(
            models.FireLabel.fire_id,
            models.FireLabel.label,
            models.FireLabel.confidence,
            models.FireLabel.label_source,
            models.FireLabel.match_distance_m,
            models.FireDetection.latitude,
            models.FireDetection.longitude,
            models.FireDetection.brightness,
            models.FireDetection.frp,
            models.FireDetection.confidence.label("firms_confidence"),
            models.FireDetection.day_night,
            models.FireDetection.acquired_at,
            models.MLFeatures.distance_to_facility_m,
            models.MLFeatures.nearest_facility_type,
            models.MLFeatures.land_cover,
            models.FireEventMember.event_id,
        )
        .join(models.FireDetection, models.FireDetection.id == models.FireLabel.fire_id)
        .join(models.MLFeatures, models.MLFeatures.fire_id == models.FireLabel.fire_id)
        .outerjoin(models.FireEventMember, models.FireEventMember.fire_id == models.FireLabel.fire_id)
        .all()
    )

def get_all_fires_for_prediction(db):
    return (
        db.query(
            models.FireDetection.id.label("fire_id"),
            models.FireDetection.latitude,
            models.FireDetection.longitude,
            models.FireDetection.brightness,
            models.FireDetection.frp,
            models.FireDetection.day_night,
            models.FireDetection.confidence.label("firms_confidence"),
        )
        .all()
    )


def upsert_fire_classification(db, fire_id, classification, confidence, model_version):
    existing = (
        db.query(models.FireClassification)
        .filter(models.FireClassification.fire_id == fire_id)
        .first()
    )
    if existing:
        existing.classification = classification
        existing.confidence = confidence
        existing.model_version = model_version
        existing.predicted_at = datetime.utcnow()
    else:
        db.add(models.FireClassification(
            fire_id=fire_id,
            classification=classification,
            confidence=confidence,
            model_version=model_version,
            predicted_at=datetime.utcnow(),
        ))

def get_fire_detail(db, fire_id):
    fire = db.query(models.FireDetection).filter(models.FireDetection.id == fire_id).first()
    if not fire:
        return None

    classification = (
        db.query(models.FireClassification)
        .filter(models.FireClassification.fire_id == fire_id)
        .first()
    )
    features = (
        db.query(models.MLFeatures)
        .filter(models.MLFeatures.fire_id == fire_id)
        .first()
    )
    label = (
        db.query(models.FireLabel)
        .filter(models.FireLabel.fire_id == fire_id)
        .first()
    )
    event_member = (
        db.query(models.FireEventMember)
        .filter(models.FireEventMember.fire_id == fire_id)
        .first()
    )

    return {
        "fire": fire,
        "classification": classification,
        "features": features,
        "label": label,
        "event_id": event_member.event_id if event_member else None,
    }

def get_event_trail(db, event_id):
    event = db.query(models.FireEvent).filter(models.FireEvent.id == event_id).first()
    if not event:
        return None

    fire_ids = [
        row.fire_id for row in
        db.query(models.FireEventMember.fire_id)
        .filter(models.FireEventMember.event_id == event_id)
        .all()
    ]
    fires = (
        db.query(models.FireDetection)
        .filter(models.FireDetection.id.in_(fire_ids))
        .order_by(models.FireDetection.acquired_at)
        .all()
    )
    return {"event": event, "fires": fires}