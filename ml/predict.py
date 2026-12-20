"""Inference module for loading saved Joblib ML models and predicting employee performance."""

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import joblib
import pandas as pd

from config import Config
from ml.preprocessing import validate_ml_inputs


@lru_cache(maxsize=4)
def _load_bundle_cached(model_path_str: str, mtime: float) -> Dict[str, Any]:
    return joblib.load(model_path_str)


def load_model_bundle(model_path: Path = Config.SELECTED_MODEL_PATH) -> Dict[str, Any]:
    """Load the persisted Joblib model bundle, reloading automatically if file changed."""
    model_path = Path(model_path)
    if not model_path.exists():
        raise FileNotFoundError(
            f"Trained model artifact not found at {model_path}. Run training first."
        )
    mtime = model_path.stat().st_mtime
    return _load_bundle_cached(str(model_path.resolve()), mtime)


def predict_performance(
    attendance_pct: Any,
    productivity_pct: Any,
    experience_years: Any,
    evaluation_score: Any,
    model_path: Path = Config.SELECTED_MODEL_PATH,
) -> Dict[str, Any]:
    """Validate inputs, run the trained ML model, and return category + class probabilities."""
    cleaned = validate_ml_inputs(
        attendance_pct=attendance_pct,
        productivity_pct=productivity_pct,
        experience_years=experience_years,
        evaluation_score=evaluation_score,
    )
    bundle = load_model_bundle(model_path)
    pipeline = bundle["pipeline"]
    feature_cols = bundle.get("feature_columns", Config.FEATURE_COLUMNS)

    X_df = pd.DataFrame(
        [[cleaned[col] for col in feature_cols]],
        columns=feature_cols,
    )

    predicted_category = str(pipeline.predict(X_df)[0])
    proba_arr = pipeline.predict_proba(X_df)[0]
    classes = [str(c) for c in pipeline.classes_]
    raw_map = dict(zip(classes, [float(p) for p in proba_arr]))

    ordered_probs = {
        cat: round(raw_map.get(cat, 0.0), 4)
        for cat in Config.PERFORMANCE_CATEGORIES
    }
    max_probability = round(ordered_probs.get(predicted_category, max(ordered_probs.values())), 4)

    return {
        "predicted_category": predicted_category,
        "max_probability": max_probability,
        "probabilities": ordered_probs,
        "inputs": cleaned,
        "model_name": bundle.get("model_name", "Random Forest Classifier"),
        "model_version": bundle.get("model_version", "1.0.0"),
        "dataset_source": bundle.get("dataset_source", "Synthetic Demonstration Dataset"),
        "is_synthetic": bool(bundle.get("is_synthetic", True)),
        "predicted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "probability_disclaimer": (
            "Class probabilities indicate relative model scoring across the four categories "
            "and are not calibrated guarantees of correctness. Do not make automated employment decisions."
        ),
    }
