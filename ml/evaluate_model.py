"""Model evaluation, feature importance, and subgroup error analysis."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from config import Config


CATEGORIES = Config.PERFORMANCE_CATEGORIES
FEATURE_COLUMNS = Config.FEATURE_COLUMNS


def extract_feature_importance(pipeline) -> Dict[str, float]:
    """Extract normalized feature importances from tree or linear classifiers."""
    clf = pipeline.named_steps.get("classifier", pipeline)
    if hasattr(clf, "feature_importances_"):
        raw = np.asarray(clf.feature_importances_, dtype=float)
    elif hasattr(clf, "coef_"):
        # Mean absolute coefficient magnitude across classes (features are scaled in pipeline)
        raw = np.mean(np.abs(clf.coef_), axis=0)
    else:
        raw = np.ones(len(FEATURE_COLUMNS), dtype=float)

    total = float(np.sum(raw))
    if total <= 0:
        norm = [round(1.0 / len(FEATURE_COLUMNS), 4)] * len(FEATURE_COLUMNS)
    else:
        norm = [round(float(v / total), 4) for v in raw]

    return dict(zip(FEATURE_COLUMNS, norm))


def evaluate_subgroup_errors(
    X_test: pd.DataFrame,
    y_test: pd.Series,
    y_pred: np.ndarray,
) -> List[Dict[str, Any]]:
    """
    Evaluate test accuracy and error rate across experience subgroups
    to check for unintended bias or disparate error rates.
    """
    bins = [
        ("Early Career (0-2 yrs)", (X_test["experience_years"] >= 0) & (X_test["experience_years"] < 2)),
        ("Mid Career (2-7 yrs)", (X_test["experience_years"] >= 2) & (X_test["experience_years"] < 7)),
        ("Experienced (7+ yrs)", X_test["experience_years"] >= 7),
    ]
    results = []
    y_true_arr = np.asarray(y_test)
    for label, mask in bins:
        idx = np.asarray(mask, dtype=bool)
        count = int(np.sum(idx))
        if count == 0:
            results.append(
                {
                    "subgroup": label,
                    "sample_count": 0,
                    "accuracy": None,
                    "error_rate": None,
                }
            )
            continue
        acc = float(accuracy_score(y_true_arr[idx], y_pred[idx]))
        results.append(
            {
                "subgroup": label,
                "sample_count": count,
                "accuracy": round(acc, 4),
                "error_rate": round(1.0 - acc, 4),
            }
        )
    return results


def compute_model_evaluation(
    model_name: str,
    model_version: str,
    pipeline,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    cv_scores: np.ndarray,
    dataset_metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """Compute held-out test metrics, confusion matrix, report, and subgroup checks."""
    y_pred = pipeline.predict(X_test)
    train_acc = float(accuracy_score(y_train, pipeline.predict(X_train)))
    test_acc = float(accuracy_score(y_test, y_pred))
    prec_macro = float(precision_score(y_test, y_pred, average="macro", zero_division=0))
    rec_macro = float(recall_score(y_test, y_pred, average="macro", zero_division=0))
    f1_macro = float(f1_score(y_test, y_pred, average="macro", zero_division=0))

    cm = confusion_matrix(y_test, y_pred, labels=CATEGORIES).tolist()
    report = classification_report(
        y_test, y_pred, labels=CATEGORIES, output_dict=True, zero_division=0
    )
    feat_imp = extract_feature_importance(pipeline)
    subgroups = evaluate_subgroup_errors(X_test, y_test, y_pred)

    return {
        "model_name": model_name,
        "model_version": model_version,
        "train_size": int(len(X_train)),
        "test_size": int(len(X_test)),
        "train_accuracy": round(train_acc, 4),
        "accuracy": round(test_acc, 4),
        "precision_macro": round(prec_macro, 4),
        "recall_macro": round(rec_macro, 4),
        "f1_macro": round(f1_macro, 4),
        "cv_mean": round(float(np.mean(cv_scores)), 4),
        "cv_std": round(float(np.std(cv_scores)), 4),
        "confusion_matrix": cm,
        "categories": CATEGORIES,
        "classification_report": report,
        "feature_importance": feat_imp,
        "subgroup_bias": subgroups,
        "dataset_source": dataset_metadata["dataset_source"],
        "is_synthetic": dataset_metadata["is_synthetic"],
        "evaluated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def load_saved_metrics(metrics_path: Path) -> Dict[str, Any]:
    """Load persisted model comparison and evaluation metrics JSON."""
    metrics_path = Path(metrics_path)
    if not metrics_path.exists():
        return {}
    return json.loads(metrics_path.read_text(encoding="utf-8"))
