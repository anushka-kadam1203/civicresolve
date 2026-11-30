"""
CivicResolve ML training script
Run: python train_model.py

Inputs:
  municipal_training_set_1100.csv
Uses:
  issue_type + issue_description -> priority_level

Outputs:
  priority_model.joblib
  evaluation_report.json
  (optional) confusion_matrix.png is not generated; metrics are in JSON.
"""
from pathlib import Path
import json
import pandas as pd
import joblib
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "municipal_training_set_1100.csv"
MODEL_PATH = BASE_DIR / "priority_model.joblib"
REPORT_PATH = BASE_DIR / "evaluation_report.json"
LABEL_ORDER = ["low", "medium", "high", "critical"]

def build_pipeline():
    """Create one pipeline: text -> TF-IDF numbers -> Random Forest."""
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=12000,
            min_df=2,
            sublinear_tf=True
        )),
        ("classifier", RandomForestClassifier(
            n_estimators=400,
            random_state=42,
            class_weight="balanced",
            n_jobs=-1
        ))
    ])

def main():
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATA_PATH}\n"
            "Put municipal_training_set_1100.csv beside train_model.py."
        )

    df = pd.read_csv(DATA_PATH)
    required = {"issue_type", "issue_description", "priority_level"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing)}")

    # Remove rows without the three fields needed for this model.
    df = df.dropna(subset=["issue_type", "issue_description", "priority_level"]).copy()
    df["issue_type"] = df["issue_type"].astype(str).str.strip()
    df["issue_description"] = df["issue_description"].astype(str).str.strip()
    df["priority_level"] = df["priority_level"].astype(str).str.strip().str.lower()
    df = df[df["priority_level"].isin(LABEL_ORDER)].copy()

    # Model input: complaint type + complaint description.
    X = (df["issue_type"] + " " + df["issue_description"]).str.strip()
    y = df["priority_level"]

    print("Rows used:", len(df))
    print("\nClass distribution:")
    print(y.value_counts().reindex(LABEL_ORDER, fill_value=0))

    # Hold out 20% to estimate performance on unseen examples.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    evaluation_model = build_pipeline()
    evaluation_model.fit(X_train, y_train)
    predictions = evaluation_model.predict(X_test)

    accuracy = accuracy_score(y_test, predictions)
    report = classification_report(
        y_test, predictions, labels=LABEL_ORDER,
        output_dict=True, zero_division=0
    )
    matrix = confusion_matrix(y_test, predictions, labels=LABEL_ORDER)

    print(f"\nHoldout accuracy: {accuracy * 100:.2f}%")
    print("\nClassification report:")
    print(classification_report(
        y_test, predictions, labels=LABEL_ORDER, zero_division=0
    ))
    print("Confusion matrix (rows=actual, columns=predicted; order:",
          LABEL_ORDER, "):")
    print(matrix)

    # Save evaluation details before training the deployable model on all rows.
    evaluation = {
        "dataset_file": DATA_PATH.name,
        "rows_used": int(len(df)),
        "input_columns": ["issue_type", "issue_description"],
        "target_column": "priority_level",
        "split": {"train": int(len(X_train)), "test": int(len(X_test)),
                  "test_size": 0.20, "random_state": 42, "stratified": True},
        "class_distribution": {
            str(k): int(v) for k, v in y.value_counts().items()
        },
        "accuracy": float(accuracy),
        "accuracy_percent": round(float(accuracy * 100), 2),
        "class_order": LABEL_ORDER,
        "confusion_matrix": matrix.tolist(),
        "classification_report": report,
        "tfidf": {
            "ngram_range": [1, 2], "max_features": 12000,
            "min_df": 2, "sublinear_tf": True
        },
        "random_forest": {
            "n_estimators": 400, "random_state": 42,
            "class_weight": "balanced", "n_jobs": -1
        },
        "note": "Metrics are from a stratified 80/20 holdout. The deployable model below is then refit on all rows."
    }
    REPORT_PATH.write_text(json.dumps(evaluation, indent=2), encoding="utf-8")

    # Train final deployable pipeline on all labelled records.
    final_model = build_pipeline()
    final_model.fit(X, y)
    joblib.dump(final_model, MODEL_PATH)

    print("\nSaved final model:", MODEL_PATH)
    print("Saved evaluation report:", REPORT_PATH)
    print("Training complete.")

if __name__ == "__main__":
    main()
