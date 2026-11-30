"""
CivicResolve ML evaluation script
Run: python test_model.py

This performs a valid holdout test: it trains on 80% and evaluates on
the untouched 20%. It does NOT evaluate the final all-data model against
rows it has already seen.
"""
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from train_model import build_pipeline, LABEL_ORDER

BASE_DIR = Path(__file__).resolve().parent
DATA_PATH = BASE_DIR / "municipal_training_set_1100.csv"

def main():
    df = pd.read_csv(DATA_PATH).dropna(
        subset=["issue_type", "issue_description", "priority_level"]
    ).copy()
    df["priority_level"] = df["priority_level"].astype(str).str.strip().str.lower()
    df = df[df["priority_level"].isin(LABEL_ORDER)].copy()
    X = (df["issue_type"].astype(str).str.strip() + " " +
         df["issue_description"].astype(str).str.strip()).str.strip()
    y = df["priority_level"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    model = build_pipeline()
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)

    print(f"Test records: {len(y_test)}")
    print(f"Accuracy: {accuracy_score(y_test, predictions) * 100:.2f}%")
    print("\nPrecision / Recall / F1:")
    print(classification_report(
        y_test, predictions, labels=LABEL_ORDER, zero_division=0
    ))
    print("Confusion matrix; rows=actual, columns=predicted:")
    print(confusion_matrix(y_test, predictions, labels=LABEL_ORDER))

if __name__ == "__main__":
    main()
