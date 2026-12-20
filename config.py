"""Application configuration for Employee Performance Classification System."""

import os
from datetime import timedelta
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


class Config:
    """Base configuration."""

    APP_NAME = "Employee Performance Classification System"
    SECRET_KEY = os.environ.get("EPCS_SECRET_KEY") or "epcs-dev-secret-change-in-production-9f4c2a"
    DATABASE_PATH = Path(os.environ.get("EPCS_DB_PATH") or (BASE_DIR / "database" / "epcs.db"))
    SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
    DATA_PATH = Path(os.environ.get("EPCS_DATA_PATH") or (BASE_DIR / "data" / "employee_dataset.csv"))
    MODELS_DIR = Path(os.environ.get("EPCS_MODELS_DIR") or (BASE_DIR / "models"))
    SELECTED_MODEL_PATH = MODELS_DIR / "selected_model.pkl"
    RF_MODEL_PATH = MODELS_DIR / "random_forest.pkl"
    METRICS_PATH = MODELS_DIR / "model_metrics.json"

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("EPCS_SECURE_COOKIES", "0") == "1"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB upload cap

    PERFORMANCE_CATEGORIES = [
        "Excellent",
        "Good",
        "Average",
        "Needs Improvement",
    ]
    FEATURE_COLUMNS = [
        "attendance_pct",
        "productivity_pct",
        "experience_years",
        "evaluation_score",
    ]
    DEPARTMENTS = [
        "Engineering",
        "Product",
        "Analytics",
        "Sales",
        "Operations",
        "Human Resources",
        "Finance",
        "Customer Success",
    ]


class TestConfig(Config):
    """Testing configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = True
