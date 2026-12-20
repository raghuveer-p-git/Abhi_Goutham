"""ML model training, cross-validation selection, and persistence."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import joblib
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier

from config import Config
from database.db import db_connection, init_db
from ml.evaluate_model import compute_model_evaluation
from ml.preprocessing import generate_synthetic_dataset, load_and_preprocess_dataset


MODEL_VERSION = "1.0.0"


def build_candidate_pipelines(random_state: int = 42) -> Dict[str, Pipeline]:
    """Create the three candidate classification pipelines with preprocessing."""
    return {
        "Random Forest Classifier": Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "classifier",
                    RandomForestClassifier(
                        n_estimators=180,
                        max_depth=8,
                        min_samples_leaf=3,
                        random_state=random_state,
                    ),
                ),
            ]
        ),
        "Decision Tree Classifier": Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "classifier",
                    DecisionTreeClassifier(
                        max_depth=7,
                        min_samples_leaf=5,
                        random_state=random_state,
                    ),
                ),
            ]
        ),
        "Logistic Regression": Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                (
                    "classifier",
                    LogisticRegression(
                        max_iter=1000,
                        random_state=random_state,
                    ),
                ),
            ]
        ),
    }


def train_and_select_models(
    data_path: Path = Config.DATA_PATH,
    models_dir: Path = Config.MODELS_DIR,
    selected_model_path: Path = Config.SELECTED_MODEL_PATH,
    rf_model_path: Path = Config.RF_MODEL_PATH,
    metrics_path: Path = Config.METRICS_PATH,
    db_path: Optional[Path] = None,
    random_state: int = 42,
) -> Dict[str, Any]:
    """
    Train Random Forest, Decision Tree, and Logistic Regression classifiers,
    compare via 5-fold Stratified CV on the training split, select the best
    validation performer, evaluate on held-out test split, and persist artifacts.
    """
    data_path = Path(data_path)
    models_dir = Path(models_dir)
    models_dir.mkdir(parents=True, exist_ok=True)

    if not data_path.exists():
        generate_synthetic_dataset(data_path, n_samples=1200, random_state=random_state)

    X, y, dataset_metadata = load_and_preprocess_dataset(data_path)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, stratify=y, random_state=random_state
    )

    min_class_count = int(y_train.value_counts().min())
    n_splits = max(2, min(5, min_class_count))
    cv = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)

    candidates = build_candidate_pipelines(random_state=random_state)
    evaluations: Dict[str, Dict[str, Any]] = {}
    trained_pipelines: Dict[str, Pipeline] = {}

    for name, pipeline in candidates.items():
        cv_scores = cross_val_score(pipeline, X_train, y_train, cv=cv, scoring="f1_macro")
        pipeline.fit(X_train, y_train)
        trained_pipelines[name] = pipeline
        evaluations[name] = compute_model_evaluation(
            model_name=name,
            model_version=MODEL_VERSION,
            pipeline=pipeline,
            X_train=X_train,
            y_train=y_train,
            X_test=X_test,
            y_test=y_test,
            cv_scores=cv_scores,
            dataset_metadata=dataset_metadata,
        )

    # Select model by highest cross-validation macro F1 (never by training accuracy)
    selected_name = max(
        evaluations.keys(),
        key=lambda m: (evaluations[m]["cv_mean"], evaluations[m]["f1_macro"]),
    )

    for name in evaluations:
        evaluations[name]["is_selected"] = name == selected_name

    # Persist Random Forest model artifact explicitly and selected model artifact
    trained_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rf_bundle = {
        "pipeline": trained_pipelines["Random Forest Classifier"],
        "model_name": "Random Forest Classifier",
        "model_version": MODEL_VERSION,
        "feature_columns": Config.FEATURE_COLUMNS,
        "categories": Config.PERFORMANCE_CATEGORIES,
        "dataset_source": dataset_metadata["dataset_source"],
        "is_synthetic": dataset_metadata["is_synthetic"],
        "trained_at": trained_at,
    }
    joblib.dump(rf_bundle, rf_model_path)

    selected_bundle = {
        "pipeline": trained_pipelines[selected_name],
        "model_name": selected_name,
        "model_version": MODEL_VERSION,
        "feature_columns": Config.FEATURE_COLUMNS,
        "categories": Config.PERFORMANCE_CATEGORIES,
        "dataset_source": dataset_metadata["dataset_source"],
        "is_synthetic": dataset_metadata["is_synthetic"],
        "trained_at": trained_at,
    }
    joblib.dump(selected_bundle, selected_model_path)

    payload = {
        "selected_model": selected_name,
        "selection_criterion": f"{n_splits}-Fold Stratified Cross-Validation Macro F1 on Training Split",
        "model_version": MODEL_VERSION,
        "trained_at": trained_at,
        "dataset_metadata": dataset_metadata,
        "limitations": [
            (
                "Initial training uses a synthetic demonstration dataset; reported metrics "
                "demonstrate pipeline operation and do not represent real-world HR predictive validity."
                if dataset_metadata["is_synthetic"]
                else "Custom uploaded dataset metrics depend on label consistency and sample representativeness."
            ),
            "Predicted class probabilities reflect relative model scores, not calibrated correctness guarantees.",
            "Experience in years is not treated as an automatic proxy for higher performance.",
            "Model predictions must assist human review and never drive automated employment decisions.",
        ],
        "models": evaluations,
    }

    Path(metrics_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if db_path is not None:
        _persist_metrics_to_db(db_path, evaluations, payload["selection_criterion"])

    return payload


def _persist_metrics_to_db(
    db_path: Path,
    evaluations: Dict[str, Dict[str, Any]],
    selection_note: str,
) -> None:
    """Save evaluated model comparison records into the SQLite model_metrics table."""
    init_db(db_path, Config.SCHEMA_PATH)
    with db_connection(db_path) as conn:
        conn.execute("UPDATE model_metrics SET is_selected = 0")
        for name, m in evaluations.items():
            conn.execute(
                """
                INSERT INTO model_metrics (
                    model_name, model_version, is_selected, dataset_source,
                    train_size, test_size, accuracy, precision_macro,
                    recall_macro, f1_macro, cv_mean, cv_std,
                    confusion_matrix_json, classification_report_json,
                    feature_importance_json, subgroup_bias_json, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    m["model_version"],
                    1 if m["is_selected"] else 0,
                    m["dataset_source"],
                    m["train_size"],
                    m["test_size"],
                    m["accuracy"],
                    m["precision_macro"],
                    m["recall_macro"],
                    m["f1_macro"],
                    m["cv_mean"],
                    m["cv_std"],
                    json.dumps(m["confusion_matrix"]),
                    json.dumps(m["classification_report"]),
                    json.dumps(m["feature_importance"]),
                    json.dumps(m["subgroup_bias"]),
                    selection_note,
                ),
            )


if __name__ == "__main__":
    result = train_and_select_models(db_path=Config.DATABASE_PATH)
    print(f"Selected Model: {result['selected_model']}")
    for model_name, metrics in result["models"].items():
        print(
            f" - {model_name}: CV F1={metrics['cv_mean']:.4f}, "
            f"Test Acc={metrics['accuracy']:.4f}, Test F1={metrics['f1_macro']:.4f}"
        )
