import logging
from app.services.overpass_client import fetch_maharashtra_facilities

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

elements = fetch_maharashtra_facilities()
print(f"\nTotal: {len(elements)} facilities")
print("Sample element:", elements[0] if elements else "none")