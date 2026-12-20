"""ML preprocessing, training, evaluation, fairness, and prediction tests."""

import pytest

from config import Config
from ml.predict import predict_performance
from ml.preprocessing import generate_synthetic_dataset, validate_ml_inputs
from ml.train_model import train_and_select_models


def test_validate_ml_inputs():
    cleaned = validate_ml_inputs("92.5", 84, 5, 88)
    assert cleaned["attendance_pct"] == 92.5
    assert cleaned["experience_years"] == 5.0

    with pytest.raises(ValueError):
        validate_ml_inputs(105, 80, 5, 80)

    with pytest.raises(ValueError):
        validate_ml_inputs(90, 80, 65, 80)

    with pytest.raises(ValueError):
        validate_ml_inputs(90, -2, 5, 80)


def test_train_evaluate_and_predict_pipeline(tmp_path):
    data_path = tmp_path / "synthetic.csv"
    models_dir = tmp_path / "models"
    selected_path = models_dir / "selected_model.pkl"
    rf_path = models_dir / "random_forest.pkl"
    metrics_path = models_dir / "model_metrics.json"

    generate_synthetic_dataset(data_path, n_samples=400, random_state=42)
    summary = train_and_select_models(
        data_path=data_path,
        models_dir=models_dir,
        selected_model_path=selected_path,
        rf_model_path=rf_path,
        metrics_path=metrics_path,
        db_path=None,
    )

    assert selected_path.exists()
    assert rf_path.exists()
    assert metrics_path.exists()
    assert summary["selected_model"] in {
        "Random Forest Classifier",
        "Decision Tree Classifier",
        "Logistic Regression",
    }
    assert len(summary["models"]) == 3
    assert summary["dataset_metadata"]["is_synthetic"] is True

    # High performer prediction
    res_high = predict_performance(95, 93, 3, 92, model_path=selected_path)
    assert res_high["predicted_category"] in Config.PERFORMANCE_CATEGORIES
    assert abs(sum(res_high["probabilities"].values()) - 1.0) < 0.02
    assert res_high["predicted_category"] == "Excellent"

    # Low performer prediction
    res_low = predict_performance(55, 50, 12, 52, model_path=selected_path)
    assert res_low["predicted_category"] in {"Needs Improvement", "Average"}

    # Experience neutrality check: holding att/prod/eval fixed should not inflate category just for experience
    res_jr = predict_performance(84, 80, 1, 80, model_path=selected_path)
    res_sr = predict_performance(84, 80, 22, 80, model_path=selected_path)
    assert res_jr["predicted_category"] == res_sr["predicted_category"]
