from geoalchemy2 import Geometry
from datetime import datetime
from sqlalchemy import Column, Integer, BigInteger, Float, String, DateTime, UniqueConstraint
from app.database.connection import Base


class FireDetection(Base):
    __tablename__ = "fire_detections"

    id = Column(Integer, primary_key=True, index=True)

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geometry = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)

    acquired_at = Column(DateTime, nullable=False)
    satellite = Column(String, nullable=True)
    instrument = Column(String, nullable=True)
    confidence = Column(Integer, nullable=True)
    brightness = Column(Float, nullable=True)
    frp = Column(Float, nullable=True)
    day_night = Column(String, nullable=True)

    source = Column(String, nullable=False, default="FIRMS")
    created_at = Column(DateTime, default=datetime.utcnow)

    # This is our de-duplication key — see step 4 in the plan.
    __table_args__ = (
        UniqueConstraint(
            "latitude", "longitude", "acquired_at", "satellite",
            name="uq_fire_detection_natural_key"
        ),
    )

class IndustrialFacility(Base):
    __tablename__ = "industrial_facilities"

    id = Column(Integer, primary_key=True, index=True)

    osm_id = Column(BigInteger, nullable=False)
    osm_type = Column(String, nullable=False)  # "node" or "way"

    name = Column(String, nullable=True)
    facility_type = Column(String, nullable=False)  # power_plant, mining, works, industrial_zone, other

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geometry = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)

    __table_args__ = (
        UniqueConstraint("osm_id", "osm_type", name="uq_facility_osm_id_type"),
    )

class MLFeatures(Base):
    __tablename__ = "ml_features"

    id = Column(Integer, primary_key=True, index=True)
    fire_id = Column(Integer, nullable=False, unique=True)  # one row per fire

    # Spatial features
    distance_to_facility_m = Column(Float, nullable=True)
    nearest_facility_type = Column(String, nullable=True)
    nearest_facility_name = Column(String, nullable=True)

    # Land cover features
    land_cover = Column(String, nullable=True)

    computed_at = Column(DateTime, default=datetime.utcnow)

class FireEvent(Base):
    __tablename__ = "fire_events"

    id = Column(Integer, primary_key=True, index=True)

    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    observation_count = Column(Integer, nullable=False, default=1)
    distinct_pass_count = Column(Integer, nullable=False, default=1)  # NEW

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geometry = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class FireEventMember(Base):
    """Links each fire detection to exactly one event."""
    __tablename__ = "fire_event_members"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, nullable=False)
    fire_id = Column(Integer, nullable=False, unique=True)

class KnownFlareSite(Base):
    __tablename__ = "known_flare_sites"

    id = Column(Integer, primary_key=True, index=True)

    catalog_id = Column(String, nullable=False, unique=True)  # VNF's own stable ID
    country_iso = Column(String, nullable=True)

    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    geometry = Column(Geometry(geometry_type="POINT", srid=4326), nullable=False)

    avg_temp_k = Column(Float, nullable=True)
    flare_type = Column(String, nullable=True)  # e.g. "upstream"
    survey_year = Column(Integer, nullable=False)

class FireLabel(Base):
    __tablename__ = "fire_labels"

    id = Column(Integer, primary_key=True, index=True)
    fire_id = Column(Integer, nullable=False, unique=True)

    label = Column(String, nullable=False)  # e.g. "persistent_thermal_source"
    label_source = Column(String, nullable=False)  # e.g. "viirs_nightfire_2019"
    confidence = Column(String, nullable=False)  # "high" / "medium" / "low" (qualitative, honest)
    match_distance_m = Column(Float, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

class FireClassification(Base):
    __tablename__ = "fire_classifications"

    id = Column(Integer, primary_key=True)
    fire_id = Column(Integer, unique=True, nullable=False)
    classification = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)  # model probability, 0-1
    model_version = Column(String, nullable=False)
    predicted_at = Column(DateTime, default=datetime.utcnow)