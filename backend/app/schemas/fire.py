from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class FireDetectionBase(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    acquired_at: datetime
    satellite: Optional[str] = None
    instrument: Optional[str] = None
    confidence: Optional[int] = None
    brightness: Optional[float] = None
    frp: Optional[float] = None
    day_night: Optional[str] = None
    source: str = "FIRMS"


class FireDetectionCreate(FireDetectionBase):
    """Used internally when inserting a new detection."""
    pass


class FireDetectionOut(FireDetectionBase):
    id: int

    class Config:
        from_attributes = True  # lets Pydantic read directly from SQLAlchemy objects