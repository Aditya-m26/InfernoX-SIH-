import joblib
import pandas as pd
from pathlib import Path
from app.database.connection import SessionLocal
from app.database import repository

MODEL_PATH = Path(__file__).resolve().parent.parent / "app" / "ml_models" / "fire_classifier.joblib"
MODEL_VERSION = "rf_v1_baseline"


def run():
    bundle = joblib.load(MODEL_PATH)
    clf = bundle["model"]
    encoders = bundle["encoders"]

    db = SessionLocal()
    try:
        rows = repository.get_all_fires_for_prediction(db)
        df = pd.DataFrame(
            rows,
            columns=["fire_id", "latitude", "longitude", "brightness", "frp", "day_night", "firms_confidence"],
        )

        for col in ["day_night", "firms_confidence"]:
            df[col] = df[col].fillna("unknown").astype(str)
            enc = encoders[col]
            df[col + "_enc"] = df[col].apply(
                lambda x: enc.transform([x])[0] if x in enc.classes_ else -1
            )

        feature_cols = ["latitude", "longitude", "brightness", "frp", "day_night_enc", "firms_confidence_enc"]
        X = df[feature_cols].fillna(0)

        predictions = clf.predict(X)
        probabilities = clf.predict_proba(X).max(axis=1)

        for fire_id, pred, conf in zip(df["fire_id"], predictions, probabilities):
            repository.upsert_fire_classification(db, int(fire_id), pred, float(conf), MODEL_VERSION)

        db.commit()
        print(f"Classified {len(df)} fires. Sample: {predictions[:5]}")
    finally:
        db.close()


if __name__ == "__main__":
    run()