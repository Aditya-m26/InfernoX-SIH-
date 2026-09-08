import logging
from app.services.landcover_client import get_landcover_class

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

test_points = {
    "Mumbai (should be built_up)": (19.0760, 72.8777),
    "Sahyadri forest area (should be tree_cover)": (17.9333, 73.5333),
    "Arabian Sea (should be permanent_water)": (18.5, 71.5),
}

for label, (lat, lon) in test_points.items():
    result = get_landcover_class(lat, lon)
    print(f"{label}: {result}")