"""End-to-end Flask application, security, CSRF, CRUD, ML API, and report export tests."""

import re
import pytest

from app import create_app
from config import TestConfig
from ml.train_model import train_and_select_models


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "app_test.db"
    models_dir = tmp_path / "models"
    data_path = tmp_path / "employee_dataset.csv"
    selected_path = models_dir / "selected_model.pkl"
    rf_path = models_dir / "random_forest.pkl"
    metrics_path = models_dir / "model_metrics.json"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = db_path
        DATA_PATH = data_path
        MODELS_DIR = models_dir
        SELECTED_MODEL_PATH = selected_path
        RF_MODEL_PATH = rf_path
        METRICS_PATH = metrics_path

    train_and_select_models(
        data_path=data_path,
        models_dir=models_dir,
        selected_model_path=selected_path,
        rf_model_path=rf_path,
        metrics_path=metrics_path,
        db_path=None,
    )

    app = create_app(config_class=LocalTestConfig, seed_demo=True)
    with app.test_client() as c:
        yield c


def _extract_csrf(html_bytes: bytes) -> str:
    html = html_bytes.decode("utf-8")
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    if not match:
        match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
    assert match, "CSRF token not found in response HTML"
    return match.group(1)


def _login_admin(client):
    login_page = client.get("/login")
    token = _extract_csrf(login_page.data)
    res = client.post(
        "/login",
        data={"username": "admin", "password": "Admin@123", "csrf_token": token},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Employee Performance Dashboard" in res.data
    return _extract_csrf(res.data)


def test_auth_protection_and_csrf_enforcement(client):
    # Unauthenticated redirect for HTML and 401 for API
    assert client.get("/").status_code == 302
    assert client.get("/api/dashboard").status_code == 401

    # Missing CSRF token rejected with 403
    res_no_csrf = client.post("/login", data={"username": "admin", "password": "Admin@123"})
    assert res_no_csrf.status_code == 403

    # Wrong password rejected
    login_page = client.get("/login")
    token = _extract_csrf(login_page.data)
    res_bad = client.post(
        "/login",
        data={"username": "admin", "password": "WrongPassword", "csrf_token": token},
    )
    assert res_bad.status_code == 401


def test_full_employee_ml_and_export_workflow(client):
    csrf = _login_admin(client)

    # All main pages load cleanly
    for route in [
        "/",
        "/employees",
        "/employees/add",
        "/performance-analysis",
        "/predictions",
        "/analytics",
        "/reports",
        "/history",
        "/model-evaluation",
        "/settings",
    ]:
        resp = client.get(route, follow_redirects=True)
        assert resp.status_code == 200, f"Route {route} failed with {resp.status_code}"

    # Register new employee + automatic ML classification
    add_page = client.get("/employees/add")
    csrf = _extract_csrf(add_page.data)
    create_res = client.post(
        "/employees/add",
        data={
            "csrf_token": csrf,
            "employee_code": "EMP-7777",
            "name": "Kavya Menon",
            "department": "Engineering",
            "job_role": "Backend Developer",
            "experience_years": "4.5",
            "working_days": "100",
            "days_present": "94",
            "assigned_tasks": "50",
            "completed_tasks": "47",
            "evaluation_score": "91",
            "evaluator_notes": "Consistently reliable delivery.",
            "run_prediction": "on",
        },
        follow_redirects=True,
    )
    assert create_res.status_code == 200
    assert b"Kavya Menon" in create_res.data
    assert b"94.0%" in create_res.data

    # Run ML prediction API
    pred_res = client.post(
        "/api/predict",
        json={
            "attendance_pct": 92,
            "productivity_pct": 90,
            "experience_years": 3,
            "evaluation_score": 91,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert pred_res.status_code == 200
    payload = pred_res.get_json()
    assert payload["predicted_category"] == "Excellent"
    assert len(payload["probabilities"]) == 4

    # Export CSV, Excel, PDF
    csv_res = client.get("/reports/export/csv")
    assert csv_res.status_code == 200
    assert b"EMP-7777" in csv_res.data

    xlsx_res = client.get("/reports/export/xlsx")
    assert xlsx_res.status_code == 200
    assert xlsx_res.data[:2] == b"PK"

    pdf_res = client.get("/reports/export/pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.data[:4] == b"%PDF"

    # Logout
    out_res = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=True)
    assert out_res.status_code == 200
    assert b"EPCS Admin Console" in out_res.data
