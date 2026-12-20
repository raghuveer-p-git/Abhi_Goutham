"""Data generation, validation, and preprocessing for EPCS ML pipeline."""

from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from config import Config


FEATURE_COLUMNS = Config.FEATURE_COLUMNS
CATEGORIES = Config.PERFORMANCE_CATEGORIES


def validate_ml_inputs(
    attendance_pct: Any,
    productivity_pct: Any,
    experience_years: Any,
    evaluation_score: Any,
) -> Dict[str, float]:
    """Validate and coerce the four required ML input features."""
    try:
        att = float(attendance_pct)
        prod = float(productivity_pct)
        exp = float(experience_years)
        ev = float(evaluation_score)
    except (TypeError, ValueError) as exc:
        raise ValueError("All four input features must be valid numeric values.") from exc

    for name, val in [
        ("Attendance Percentage", att),
        ("Productivity Percentage", prod),
        ("Experience in Years", exp),
        ("Evaluation Score", ev),
    ]:
        if np.isnan(val) or np.isinf(val):
            raise ValueError(f"{name} must be a finite number.")

    if not (0.0 <= att <= 100.0):
        raise ValueError("Attendance Percentage must be between 0 and 100.")
    if not (0.0 <= prod <= 100.0):
        raise ValueError("Productivity Percentage must be between 0 and 100.")
    if not (0.0 <= exp <= 60.0):
        raise ValueError("Experience in Years must be between 0 and 60.")
    if not (0.0 <= ev <= 100.0):
        raise ValueError("Evaluation Score must be between 0 and 100.")

    return {
        "attendance_pct": round(att, 2),
        "productivity_pct": round(prod, 2),
        "experience_years": round(exp, 2),
        "evaluation_score": round(ev, 2),
    }


def generate_synthetic_dataset(
    output_path: Path,
    n_samples: int = 1200,
    random_state: int = 42,
) -> pd.DataFrame:
    """
    Generate a synthetic demonstration dataset for initial ML training.

    Transparency & Design Rules:
    - Clearly marked as synthetic demonstration data (NOT real-world HR records).
    - Uses only the 4 job-relevant input features: attendance_pct, productivity_pct,
      experience_years, evaluation_score.
    - Explicitly avoids rewarding higher experience with higher performance:
      experience_years is sampled independently and does not inflate the target label.
    - Labels are derived from a documented weighted rubric with realistic boundary noise
      to reflect real-world ambiguity near category thresholds.
    """
    rng = np.random.default_rng(random_state)

    # Create balanced mixtures across performance tiers so all 4 classes are well represented
    tier_sizes = [n_samples // 4] * 4
    tier_sizes[0] += n_samples - sum(tier_sizes)

    rows = []
    # Tier profiles: (attendance_mean, prod_mean, eval_mean, spread)
    profiles = [
        (94.0, 92.0, 91.0, 4.5),   # High performers
        (85.0, 82.0, 80.0, 5.5),   # Solid performers
        (74.0, 70.0, 69.0, 6.5),   # Moderate performers
        (60.0, 56.0, 55.0, 8.0),   # Struggling performers
    ]

    for count, (att_m, prod_m, ev_m, std) in zip(tier_sizes, profiles):
        att = np.clip(rng.normal(att_m, std, count), 30.0, 100.0)
        prod = np.clip(rng.normal(prod_m, std, count), 25.0, 100.0)
        ev = np.clip(rng.normal(ev_m, std, count), 25.0, 100.0)
        # Experience sampled independently across 0..25 years (with occasional >25 up to 40)
        # so senior vs junior employees can appear in any performance tier.
        exp = np.clip(rng.gamma(shape=2.2, scale=2.8, size=count), 0.0, 45.0)

        for a, p, x, e in zip(att, prod, exp, ev):
            # Transparent rubric composite (experience has zero bonus weight)
            noise = rng.normal(0.0, 2.8)
            composite = 0.25 * a + 0.35 * p + 0.40 * e + noise
            if composite >= 87.0 and a >= 80.0 and p >= 78.0 and e >= 78.0:
                label = "Excellent"
            elif composite >= 74.0 and a >= 68.0 and e >= 65.0:
                label = "Good"
            elif composite >= 60.0:
                label = "Average"
            else:
                label = "Needs Improvement"

            rows.append(
                {
                    "attendance_pct": round(float(a), 2),
                    "productivity_pct": round(float(p), 2),
                    "experience_years": round(float(x), 2),
                    "evaluation_score": round(float(e), 2),
                    "performance_category": label,
                    "data_origin": "synthetic_demonstration",
                }
            )

    df = pd.DataFrame(rows).sample(frac=1.0, random_state=random_state).reset_index(drop=True)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return df


def load_and_preprocess_dataset(
    csv_path: Path,
) -> Tuple[pd.DataFrame, pd.Series, Dict[str, Any]]:
    """Load an employee dataset CSV, validate schema, handle missing values, and return X, y, metadata."""
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {csv_path}")

    df = pd.read_csv(csv_path)
    required = set(FEATURE_COLUMNS + ["performance_category"])
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise ValueError(f"Dataset is missing required columns: {sorted(missing_cols)}")

    df = df.copy()
    missing_counts = {col: int(df[col].isna().sum()) for col in FEATURE_COLUMNS}

    # Drop rows with missing target labels
    df = df.dropna(subset=["performance_category"])
    df["performance_category"] = df["performance_category"].astype(str).str.strip()
    valid_mask = df["performance_category"].isin(CATEGORIES)
    invalid_label_count = int((~valid_mask).sum())
    df = df[valid_mask].reset_index(drop=True)

    if len(df) < 40:
        raise ValueError("Dataset must contain at least 40 valid labeled rows for training and evaluation.")

    for col in FEATURE_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if df[col].isna().all():
            raise ValueError(f"Column '{col}' contains no valid numeric data.")
        df[col] = df[col].fillna(df[col].median())

    df["attendance_pct"] = df["attendance_pct"].clip(0.0, 100.0)
    df["productivity_pct"] = df["productivity_pct"].clip(0.0, 100.0)
    df["experience_years"] = df["experience_years"].clip(0.0, 60.0)
    df["evaluation_score"] = df["evaluation_score"].clip(0.0, 100.0)

    origins = (
        df["data_origin"].dropna().unique().tolist()
        if "data_origin" in df.columns
        else ["user_provided_csv"]
    )
    is_synthetic = origins == ["synthetic_demonstration"]

    metadata = {
        "row_count": int(len(df)),
        "missing_values_imputed": missing_counts,
        "invalid_labels_dropped": invalid_label_count,
        "class_distribution": {
            cat: int((df["performance_category"] == cat).sum()) for cat in CATEGORIES
        },
        "dataset_source": (
            "Synthetic Demonstration Dataset (data/employee_dataset.csv)"
            if is_synthetic
            else f"Custom Labeled Dataset ({csv_path.name})"
        ),
        "is_synthetic": is_synthetic,
    }

    X = df[FEATURE_COLUMNS].copy()
    y = df["performance_category"].copy()
    return X, y, metadata
