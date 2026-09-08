
HIGH_CONFIDENCE_M = 500
MEDIUM_CONFIDENCE_M = 2000

QUALIFYING_FACILITY_TYPES = {
    "power_plant", "mining", "works", "industrial_zone",
}


def classify_confidence(distance_m: float) -> str | None:
    """Distance -> 'high' / 'medium' / None (too far to label)."""
    if distance_m <= HIGH_CONFIDENCE_M:
        return "high"
    if distance_m <= MEDIUM_CONFIDENCE_M:
        return "medium"
    return None