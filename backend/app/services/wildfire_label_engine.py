ISOLATION_THRESHOLD_M = 2000  # same isolation bar as agri heuristic


def is_wildfire(land_cover: str, distance_to_facility_m) -> bool:
    if land_cover != "tree_cover":
        return False
    if distance_to_facility_m is not None and distance_to_facility_m <= ISOLATION_THRESHOLD_M:
        return False
    return True