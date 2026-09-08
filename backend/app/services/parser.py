import csv
import io
import logging
from datetime import datetime
from typing import List

from app.schemas.fire import FireDetectionCreate

logger = logging.getLogger(__name__)


def parse_firms_csv(csv_text: str, source: str = "FIRMS") -> List[FireDetectionCreate]:
    """
    Converts raw FIRMS CSV text into a list of validated FireDetectionCreate objects.
    Invalid rows are skipped and logged, not raised.
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    results = []
    skipped = 0

    for row in reader:
        try:
            parsed = _parse_row(row, source)
            results.append(parsed)
        except (ValueError, KeyError) as e:
            skipped += 1
            logger.warning(f"[PARSER] Skipping invalid row: {e}")

    logger.info(f"[PARSER] Parsed {len(results)} valid rows, skipped {skipped} invalid rows")
    return results


def _parse_row(row: dict, source: str) -> FireDetectionCreate:
    # FIRMS CSV columns are typically: latitude, longitude, acq_date, acq_time,
    # satellite, instrument, confidence, bright_ti4 (or brightness), frp, daynight
    latitude = float(row["latitude"])
    longitude = float(row["longitude"])

    acq_date = row["acq_date"]        # e.g. "2026-09-04"
    acq_time = row["acq_time"].zfill(4)  # e.g. "0130" -> "01:30"
    acquired_at = datetime.strptime(
        f"{acq_date} {acq_time[:2]}:{acq_time[2:]}", "%Y-%m-%d %H:%M"
    )

    confidence_raw = row.get("confidence", "").strip()
    confidence = None
    if confidence_raw.isdigit():
        confidence = int(confidence_raw)
    elif confidence_raw in ("l", "n", "h"):
        # Some FIRMS sources use letter codes: low/nominal/high
        confidence = {"l": 30, "n": 60, "h": 90}[confidence_raw]

    brightness = None
    for key in ("brightness", "bright_ti4", "bright_ti5"):
        if row.get(key):
            brightness = float(row[key])
            break

    frp = float(row["frp"]) if row.get("frp") else None

    return FireDetectionCreate(
        latitude=latitude,
        longitude=longitude,
        acquired_at=acquired_at,
        satellite=row.get("satellite"),
        instrument=row.get("instrument"),
        confidence=confidence,
        brightness=brightness,
        frp=frp,
        day_night=row.get("daynight"),
        source=source,
    )