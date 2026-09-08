import csv
from pathlib import Path
from app.database.connection import SessionLocal
from app.database import repository

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "data_cache" / "training_dataset.csv"

COLUMNS = [
    "fire_id", "label", "confidence", "label_source", "match_distance_m",
    "latitude", "longitude", "brightness", "frp", "firms_confidence",
    "day_night", "acquired_at", "distance_to_facility_m",
    "nearest_facility_type", "land_cover", "event_id",
]


def run():
    db = SessionLocal()
    try:
        rows = repository.get_labeled_training_rows(db)

        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_PATH, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS)
            for row in rows:
                writer.writerow(row)

        label_counts = {}
        for row in rows:
            label_counts[row.label] = label_counts.get(row.label, 0) + 1

        print(f"Wrote {len(rows)} labeled rows to {OUTPUT_PATH}")
        print(f"Label breakdown: {label_counts}")
    finally:
        db.close()


if __name__ == "__main__":
    run()