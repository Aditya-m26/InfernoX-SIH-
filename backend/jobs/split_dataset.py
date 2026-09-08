import pandas as pd
from pathlib import Path
from sklearn.model_selection import GroupShuffleSplit

INPUT_PATH = Path(__file__).resolve().parent.parent / "data_cache" / "training_dataset.csv"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data_cache" / "splits"

TEST_SIZE = 0.15
VAL_SIZE = 0.15
RANDOM_STATE = 42


def run():
    df = pd.read_csv(INPUT_PATH)

    # Group key: event_id if the fire belongs to one, else its own fire_id
    # (so an un-clustered fire acts as its own singleton group). This is
    # what prevents the same event's fires from leaking across splits.
    df["group_key"] = df["event_id"].fillna(df["fire_id"])

    gss1 = GroupShuffleSplit(n_splits=1, test_size=TEST_SIZE, random_state=RANDOM_STATE)
    trainval_idx, test_idx = next(gss1.split(df, groups=df["group_key"]))
    trainval_df = df.iloc[trainval_idx]
    test_df = df.iloc[test_idx]

    val_fraction_of_trainval = VAL_SIZE / (1 - TEST_SIZE)
    gss2 = GroupShuffleSplit(n_splits=1, test_size=val_fraction_of_trainval, random_state=RANDOM_STATE)
    train_idx, val_idx = next(gss2.split(trainval_df, groups=trainval_df["group_key"]))
    train_df = trainval_df.iloc[train_idx]
    val_df = trainval_df.iloc[val_idx]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    train_df.to_csv(OUTPUT_DIR / "train.csv", index=False)
    val_df.to_csv(OUTPUT_DIR / "val.csv", index=False)
    test_df.to_csv(OUTPUT_DIR / "test.csv", index=False)

    for name, split_df in [("train", train_df), ("val", val_df), ("test", test_df)]:
        print(f"{name}: {len(split_df)} rows, labels: {split_df['label'].value_counts().to_dict()}")


if __name__ == "__main__":
    run()