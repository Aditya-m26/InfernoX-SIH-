import pandas as pd
import joblib
from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import classification_report

DATA_DIR = Path(__file__).resolve().parent.parent / "data_cache" / "splits"
MODEL_DIR = Path(__file__).resolve().parent.parent / "app" / "ml_models"
MODEL_PATH = MODEL_DIR / "fire_classifier.joblib"

FEATURE_COLUMNS = ["latitude", "longitude", "brightness", "frp"]
CATEGORICAL_COLUMNS = ["day_night", "firms_confidence"]

def prepare_features(df, encoders=None, fit=False):
    df = df.copy()
    df["distance_to_facility_m"] = df["distance_to_facility_m"].fillna(-1)
    if encoders is None:
        encoders = {}
    for col in CATEGORICAL_COLUMNS:
        df[col] = df[col].fillna("unknown").astype(str)
        if fit:
            enc = LabelEncoder()
            df[col + "_enc"] = enc.fit_transform(df[col])
            encoders[col] = enc
        else:
            enc = encoders[col]
            df[col + "_enc"] = df[col].apply(
                lambda x: enc.transform([x])[0] if x in enc.classes_ else -1
            )
    feature_cols = FEATURE_COLUMNS + [c + "_enc" for c in CATEGORICAL_COLUMNS]
    X = df[feature_cols].fillna(0)
    return X, encoders


def run():
    train_df = pd.read_csv(DATA_DIR / "train.csv")
    val_df = pd.read_csv(DATA_DIR / "val.csv")
    test_df = pd.read_csv(DATA_DIR / "test.csv")

    X_train, encoders = prepare_features(train_df, fit=True)
    y_train = train_df["label"]

    clf = RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42)
    clf.fit(X_train, y_train)

    for name, df in [("val", val_df), ("test", test_df)]:
        if len(df) == 0:
            continue
        X, _ = prepare_features(df, encoders=encoders, fit=False)
        y_true = df["label"]
        y_pred = clf.predict(X)
        print(f"--- {name} ---")
        print(classification_report(y_true, y_pred, zero_division=0))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": clf, "encoders": encoders,
         "feature_columns": FEATURE_COLUMNS, "categorical_columns": CATEGORICAL_COLUMNS},
        MODEL_PATH,
    )
    print(f"Model saved to {MODEL_PATH}")


if __name__ == "__main__":
    run()