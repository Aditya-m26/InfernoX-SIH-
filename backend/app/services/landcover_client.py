import os
import rasterio

# Force rasterio to use its own bundled PROJ database, avoiding a conflict
# with an older proj.db installed alongside PostgreSQL/PostGIS on Windows.
os.environ["PROJ_LIB"] = os.path.join(os.path.dirname(rasterio.__file__), "proj_data")

import logging
from rasterio.errors import RasterioIOError

logger = logging.getLogger(__name__)

WORLDCOVER_BASE_URL = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map"
)

# Official ESA WorldCover class codes -> human-readable labels
LANDCOVER_CLASSES = {
    10: "tree_cover",
    20: "shrubland",
    30: "grassland",
    40: "cropland",
    50: "built_up",
    60: "bare_sparse_vegetation",
    70: "snow_ice",
    80: "permanent_water",
    90: "herbaceous_wetland",
    95: "mangroves",
    100: "moss_lichen",
}

# Cache of open rasterio datasets, keyed by tile name, so we don't
# reopen the same remote file for every single point lookup.
_open_datasets = {}


def _tile_name_for(lat: float, lon: float) -> str:
    """
    Computes the ESA WorldCover 3x3 degree tile name for a given point.
    Tiles are named by their bottom-left (SW) corner, e.g. N15E072.
    """
    tile_lat = int(lat // 3) * 3
    tile_lon = int(lon // 3) * 3

    lat_prefix = "N" if tile_lat >= 0 else "S"
    lon_prefix = "E" if tile_lon >= 0 else "W"

    return f"{lat_prefix}{abs(tile_lat):02d}{lon_prefix}{abs(tile_lon):03d}"


def _get_dataset(tile_name: str):
    """Opens (or reuses a cached) remote COG dataset for a given tile."""
    if tile_name in _open_datasets:
        return _open_datasets[tile_name]

    url = f"/vsicurl/{WORLDCOVER_BASE_URL}/ESA_WorldCover_10m_2021_v200_{tile_name}_Map.tif"
    logger.info(f"[LANDCOVER] Opening remote tile: {tile_name}")

    dataset = rasterio.open(url)
    _open_datasets[tile_name] = dataset
    return dataset


def get_landcover_class(lat: float, lon: float) -> str | None:
    """
    Looks up the land cover class for a single lat/lon point.
    Returns a human-readable class name, or None if the lookup fails
    (e.g. tile doesn't exist, network issue).
    """
    tile_name = _tile_name_for(lat, lon)

    try:
        dataset = _get_dataset(tile_name)
        # .sample() takes an iterable of (x, y) i.e. (lon, lat) points
        value = list(dataset.sample([(lon, lat)]))[0][0]
        return LANDCOVER_CLASSES.get(int(value), "unknown")
    except (RasterioIOError, IndexError) as e:
        logger.warning(f"[LANDCOVER] Lookup failed for ({lat}, {lon}) tile {tile_name}: {e}")
        return None