CivicResolve priority model

Files:
- priority_model.joblib: trained scikit-learn pipeline
- evaluation_report.json: held-out test metrics and dataset details

Training data: municipal_training_set_1100.csv (provided by user in archive.zip)
Target: priority_level (low/medium/high/critical)
Features: issue_type + issue_description only.

Important limitations:
- Dataset locations are primarily US cities, not Pune. Do not use its location fields as Pune-specific evidence.
- Model test accuracy on a stratified 20% holdout: 66.36%.
- Low-priority performance is weak (precision 34.2%, recall 31.7%). Human review is recommended, especially for Critical cases.
- Dataset's source and labeling methodology were not independently verified. Check the Kaggle dataset license/terms before redistribution or deployment.
- This model is not yet integrated into the user's CivicResolve Flask app. Integration requires the current project ZIP/source files and matching feature schema.
