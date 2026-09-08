from datetime import datetime, timezone
from app.database.connection import SessionLocal
from app.database import repository, models
from app.services import wildfire_label_engine


def run():
    db = SessionLocal()
    try:
        already_labeled = repository.get_already_labeled_fire_ids(db)
        candidates = repository.get_wildfire_candidates(db)

        created = skipped_labeled = skipped_criteria = 0
        for feat in candidates:
            if feat.fire_id in already_labeled:
                skipped_labeled += 1
                continue

            if not wildfire_label_engine.is_wildfire(
                feat.land_cover, feat.distance_to_facility_m
            ):
                skipped_criteria += 1
                continue

            db.add(models.FireLabel(
                fire_id=feat.fire_id,
                label="wildfire",
                label_source="heuristic_tree_cover_isolation",
                confidence="low",
                match_distance_m=feat.distance_to_facility_m,
                created_at=datetime.now(timezone.utc),
            ))
            created += 1

        db.commit()
        print(f"Created: {created}, skipped (labeled): {skipped_labeled}, "
              f"skipped (criteria): {skipped_criteria}")
    finally:
        db.close()


if __name__ == "__main__":
    run()
    