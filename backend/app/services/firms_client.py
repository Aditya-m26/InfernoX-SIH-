import os
import requests
import logging

logger = logging.getLogger(__name__)

FIRMS_BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"

# Rough bounding box: min_lon, min_lat, max_lon, max_lat (covers India)
DEFAULT_AREA = "68,6,98,38"
DEFAULT_SOURCE = "VIIRS_SNPP_NRT"
DEFAULT_DAY_RANGE = 1


def fetch_firms_csv(
    source: str = DEFAULT_SOURCE,
    area: str = DEFAULT_AREA,
    day_range: int = DEFAULT_DAY_RANGE,
) -> str:
    """
    Fetches raw CSV text from NASA FIRMS.
    Raises requests.RequestException if the request fails.
    """
    map_key = os.getenv("FIRMS_MAP_KEY")
    if not map_key:
        raise RuntimeError("FIRMS_MAP_KEY is not set in environment variables.")

    url = f"{FIRMS_BASE_URL}/{map_key}/{source}/{area}/{day_range}"

    logger.info(f"[FIRMS] Fetching data from {source}, area={area}, days={day_range}")
    response = requests.get(url, timeout=30)
    response.raise_for_status()

    logger.info(f"[FIRMS] Fetch successful, {len(response.text.splitlines())} lines received")
    return response.text