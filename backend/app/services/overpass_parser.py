import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


def _get_coords(element: dict) -> Optional[tuple]:
    """Nodes have lat/lon directly; ways have it under 'center'."""
    if "lat" in element and "lon" in element:
        return element["lat"], element["lon"]
    center = element.get("center")
    if center:
        return center.get("lat"), center.get("lon")
    return None


def _classify_facility(tags: dict) -> str:
    """Turns OSM tags into one simple facility_type label."""
    if tags.get("power") == "plant":
        return "power_plant"
    if tags.get("landuse") == "quarry":
        return "mining"
    if tags.get("man_made") == "works":
        return "works"
    if tags.get("landuse") == "industrial":
        return "industrial_zone"
    return "other"


def parse_overpass_elements(elements: List[dict]) -> List[dict]:
    """
    Converts raw Overpass elements into a clean list of dicts ready for DB insertion.
    Skips elements with missing coordinates or no usable tags.
    """
    results = []
    skipped = 0

    for element in elements:
        coords = _get_coords(element)
        tags = element.get("tags", {})

        if coords is None or coords[0] is None or coords[1] is None:
            skipped += 1
            continue

        lat, lon = coords
        facility_type = _classify_facility(tags)
        name = tags.get("name")  # may be None — many facilities are unnamed in OSM

        results.append({
            "osm_id": element["id"],
            "osm_type": element["type"],
            "name": name,
            "facility_type": facility_type,
            "latitude": lat,
            "longitude": lon,
        })

    logger.info(f"[OVERPASS PARSER] Parsed {len(results)} facilities, skipped {skipped}")
    return results