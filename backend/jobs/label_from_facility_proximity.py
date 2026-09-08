from datetime import datetime, timezone
from app.database.connection import SessionLocal
from app.database import repository, models
from app.services import facility_label_engine


def run():
    db = SessionLocal()
    try:
        already_labeled = repository.get_already_labeled_fire_ids(db)
        candidates = repository.get_facility_proximity_candidates(db)

        created = skipped_labeled = skipped_distance = 0
        for feat in candidates:
            if feat.fire_id in already_labeled:
                skipped_labeled += 1
                continue
            confidence = facility_label_engine.classify_confidence(
                feat.distance_to_facility_m
            )
            if confidence is None:
                skipped_distance += 1
                continue
            db.add(models.FireLabel(
                fire_id=feat.fire_id,
                label="industrial_fire",
                label_source="osm_facility_proximity",
                confidence=confidence,
                match_distance_m=feat.distance_to_facility_m,
                created_at=datetime.now(timezone.utc),
            ))
            created += 1

        db.commit()
        print(f"Created: {created}, skipped (labeled): {skipped_labeled}, "
              f"skipped (too far): {skipped_distance}")
    finally:
        db.close()


if __name__ == "__main__":
    run()