"""Database schema, constraints, calculations, and immutable history tests."""

import sqlite3
import pytest

from config import Config
from database.db import (
    calculate_attendance_pct,
    calculate_productivity_pct,
    create_employee_record,
    db_connection,
    get_all_employees,
    init_db,
    save_prediction_record,
)


def test_schema_and_default_admin(tmp_path):
    db_path = tmp_path / "test_epcs.db"
    init_db(db_path, Config.SCHEMA_PATH)

    with db_connection(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        expected = {
            "admin",
            "employees",
            "attendance",
            "productivity",
            "evaluations",
            "predictions",
            "model_metrics",
        }
        assert expected.issubset(tables)

        admin = conn.execute("SELECT * FROM admin WHERE username = 'admin'").fetchone()
        assert admin is not None
        assert admin["password_hash"] != "Admin@123"
        assert len(admin["password_hash"]) > 20


def test_attendance_and_productivity_formulas():
    assert calculate_attendance_pct(90, 100) == 90.0
    assert calculate_productivity_pct(40, 50) == 80.0
    assert calculate_productivity_pct(55, 50, allow_extra=True) == 100.0

    with pytest.raises(ValueError):
        calculate_attendance_pct(105, 100)

    with pytest.raises(ValueError):
        calculate_productivity_pct(55, 50, allow_extra=False)


def test_duplicate_employee_id_and_immutable_predictions(tmp_path):
    db_path = tmp_path / "test_epcs.db"
    init_db(db_path, Config.SCHEMA_PATH)

    with db_connection(db_path) as conn:
        emp_id = create_employee_record(
            conn=conn,
            employee_code="EMP-9001",
            name="Test Worker",
            department="Engineering",
            job_role="Software Engineer",
            experience_years=4.0,
            working_days=100,
            days_present=90,
            assigned_tasks=50,
            completed_tasks=40,
            allow_extra_tasks=False,
            evaluation_score=85.0,
        )
        assert emp_id > 0

        with pytest.raises(sqlite3.IntegrityError):
            create_employee_record(
                conn=conn,
                employee_code="EMP-9001",
                name="Duplicate Worker",
                department="Engineering",
                job_role="QA",
                experience_years=2.0,
                working_days=100,
                days_present=85,
                assigned_tasks=40,
                completed_tasks=35,
                allow_extra_tasks=False,
                evaluation_score=80.0,
            )

        probs = {"Excellent": 0.6, "Good": 0.3, "Average": 0.08, "Needs Improvement": 0.02}
        id1 = save_prediction_record(
            conn, emp_id, "EMP-9001", "Test Worker", "Engineering",
            90.0, 80.0, 4.0, 85.0, "Excellent", 0.6, probs, "Random Forest Classifier", "1.0.0"
        )
        id2 = save_prediction_record(
            conn, emp_id, "EMP-9001", "Test Worker", "Engineering",
            72.0, 65.0, 4.0, 68.0, "Average", 0.55, probs, "Random Forest Classifier", "1.0.0"
        )
        assert id1 != id2
        count = conn.execute("SELECT COUNT(*) FROM predictions WHERE employee_id = ?", (emp_id,)).fetchone()[0]
        assert count == 2

        emps = get_all_employees(conn, search="EMP-9001")
        assert len(emps) == 1
        assert emps[0]["attendance_pct"] == 90.0
        assert emps[0]["productivity_pct"] == 80.0
