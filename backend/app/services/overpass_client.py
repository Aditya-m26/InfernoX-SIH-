import requests
import logging
import time
import json
from pathlib import Path

logger = logging.getLogger(__name__)

# Ordered by reliability observed so far — overpass-api.de has been
# actively rate-limiting/blocking recently, so it goes last.
OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]

HEADERS = {
    "User-Agent": "SIH-FireDetection-MVP2/1.0 (student hackathon project; contact: your_email@example.com)",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://overpass-api.de/",
}

# Maharashtra bounding box: (min_lat, min_lon, max_lat, max_lon)
MAHARASHTRA_BBOX = (15, 72, 21, 81)

CACHE_FILE = Path(__file__).parent.parent.parent / "data_cache" / "maharashtra_facilities_raw.json"

QUERY_TEMPLATE = """
[out:json][timeout:90];
(
  node["power"="plant"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["power"="plant"]({min_lat},{min_lon},{max_lat},{max_lon});
  node["landuse"="industrial"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["landuse"="industrial"]({min_lat},{min_lon},{max_lat},{max_lon});
  node["man_made"="works"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["man_made"="works"]({min_lat},{min_lon},{max_lat},{max_lon});
  node["landuse"="quarry"]({min_lat},{min_lon},{max_lat},{max_lon});
  way["landuse"="quarry"]({min_lat},{min_lon},{max_lat},{max_lon});
);
out center;
"""


def fetch_overpass_cell(min_lat, min_lon, max_lat, max_lon, max_retries=10, retry_delay=15):
    """
    Fetch OSM data for one bounding box.
    Cycles through all endpoints, retrying the whole set up to max_retries times
    with a delay between full passes, since public Overpass servers are often
    temporarily overloaded rather than permanently down.
    """
    query = QUERY_TEMPLATE.format(
        min_lat=min_lat, min_lon=min_lon, max_lat=max_lat, max_lon=max_lon
    )

    attempt = 0
    while attempt < max_retries:
        for endpoint in OVERPASS_ENDPOINTS:
            attempt += 1
            if attempt > max_retries:
                break
            try:
                logger.info(f"[OVERPASS] Attempt {attempt}/{max_retries}: trying {endpoint}")
                response = requests.post(
                    endpoint, data={"data": query}, headers=HEADERS, timeout=100
                )
                response.raise_for_status()
                data = response.json()

                # Overpass sometimes returns HTTP 200 but an error message in the body
                if "elements" not in data:
                    raise ValueError(f"Unexpected response shape: {str(data)[:200]}")

                logger.info(f"[OVERPASS] Success on attempt {attempt}")
                return data

            except (requests.RequestException, ValueError) as e:
                logger.warning(f"[OVERPASS] Attempt {attempt} failed on {endpoint}: {e}")
                time.sleep(retry_delay)

    raise RuntimeError(f"[OVERPASS] All {max_retries} attempts across all endpoints failed.")


def fetch_maharashtra_facilities(use_cache: bool = True):
    """Fetches OSM industrial facility data for Maharashtra, with local caching."""
    if use_cache and CACHE_FILE.exists():
        logger.info(f"[OVERPASS] Loading from cache: {CACHE_FILE}")
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    min_lat, min_lon, max_lat, max_lon = MAHARASHTRA_BBOX
    logger.info("[OVERPASS] Fetching Maharashtra facilities")

    data = fetch_overpass_cell(min_lat, min_lon, max_lat, max_lon)
    elements = data.get("elements", [])

    logger.info(f"[OVERPASS] Fetched {len(elements)} elements")

    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(elements, f)
    logger.info(f"[OVERPASS] Cached to {CACHE_FILE}")

    return elements