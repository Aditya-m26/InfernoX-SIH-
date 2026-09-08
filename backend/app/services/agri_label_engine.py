AGRI_BURNING_MONTHS = {10, 11, 12, 1, 2, 3}  # Oct-March, Maharashtra sugarcane season assumption
ISOLATION_THRESHOLD_M = 2000  # beyond this = "isolated from industry"


def is_agricultural_burning(land_cover: str, distance_to_facility_m, month: int) -> bool:
    if land_cover != "cropland":
        return False
    if distance_to_facility_m is not None and distance_to_facility_m <= ISOLATION_THRESHOLD_M:
        return False
    if month not in AGRI_BURNING_MONTHS:
        return False
    return True