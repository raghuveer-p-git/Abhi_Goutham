"""SQLite database helpers and data access layer for EPCS."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask import current_app, g
from werkzeug.security import generate_password_hash


def calculate_attendance_pct(days_present: int, working_days: int) -> float:
    """Calculate attendance percentage from days present and working days."""
    if working_days <= 0:
        raise ValueError("Working days must be greater than 0.")
    if days_present < 0:
        raise ValueError("Days present cannot be negative.")
    if days_present > working_days:
        raise ValueError("Days present cannot exceed total working days.")
    return round((days_present / working_days) * 100.0, 2)


def calculate_productivity_pct(
    completed_tasks: int,
    assigned_tasks: int,
    allow_extra: bool = False,
) -> float:
    """Calculate productivity percentage from completed and assigned tasks."""
    if assigned_tasks <= 0:
        raise ValueError("Assigned tasks must be greater than 0.")
    if completed_tasks < 0:
        raise ValueError("Completed tasks cannot be negative.")
    if completed_tasks > assigned_tasks and not allow_extra:
        raise ValueError(
            "Completed tasks cannot exceed assigned tasks unless additional work is enabled."
        )
    pct = (completed_tasks / assigned_tasks) * 100.0
    return round(min(pct, 100.0), 2)


def _configure_connection(conn: sqlite3.Connection) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return a request-scoped database connection inside Flask app context."""
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        g.db = _configure_connection(conn)
    return g.db


def close_db(e: Optional[BaseException] = None) -> None:
    """Close the request-scoped database connection if present."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def db_connection(db_path: Path):
    """Standalone connection context manager for scripts and tests."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    _configure_connection(conn)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path, schema_path: Path) -> None:
    """Create database tables from schema.sql and seed default admin if missing."""
    schema_sql = Path(schema_path).read_text(encoding="utf-8")
    with db_connection(db_path) as conn:
        conn.executescript(schema_sql)
        existing_admin = conn.execute(
            "SELECT id FROM admin WHERE username = ?", ("admin",)
        ).fetchone()
        if not existing_admin:
            conn.execute(
                """
                INSERT INTO admin (username, full_name, email, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    "admin",
                    "System Administrator",
                    "admin@epcs.local",
                    generate_password_hash("Admin@123"),
                    "admin",
                ),
            )


def log_activity(conn: sqlite3.Connection, actor: str, action: str, details: str) -> None:
    """Insert an audit activity record."""
    conn.execute(
        "INSERT INTO activity_logs (actor, action, details) VALUES (?, ?, ?)",
        (actor, action, details),
    )


def get_all_employees(
    conn: sqlite3.Connection,
    search: str = "",
    department: str = "",
    sort_by: str = "created_at",
    sort_order: str = "desc",
) -> List[Dict[str, Any]]:
    """Fetch employees joined with their latest attendance, productivity, evaluation, and prediction."""
    allowed_sorts = {
        "employee_code": "e.employee_code",
        "name": "e.name",
        "department": "e.department",
        "experience_years": "e.experience_years",
        "attendance_pct": "attendance_pct",
        "productivity_pct": "productivity_pct",
        "evaluation_score": "evaluation_score",
        "created_at": "e.created_at",
    }
    order_col = allowed_sorts.get(sort_by, "e.created_at")
    order_dir = "ASC" if str(sort_order).lower() == "asc" else "DESC"

    query = """
        SELECT
            e.id,
            e.employee_code,
            e.name,
            e.department,
            e.job_role,
            e.experience_years,
            e.created_at,
            e.updated_at,
            COALESCE((
                SELECT a.working_days FROM attendance a
                WHERE a.employee_id = e.id
                ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1
            ), 0) AS working_days,
            COALESCE((
                SELECT a.days_present FROM attendance a
                WHERE a.employee_id = e.id
                ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1
            ), 0) AS days_present,
            COALESCE((
                SELECT a.attendance_pct FROM attendance a
                WHERE a.employee_id = e.id
                ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1
            ), 0) AS attendance_pct,
            COALESCE((
                SELECT p.assigned_tasks FROM productivity p
                WHERE p.employee_id = e.id
                ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1
            ), 0) AS assigned_tasks,
            COALESCE((
                SELECT p.completed_tasks FROM productivity p
                WHERE p.employee_id = e.id
                ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1
            ), 0) AS completed_tasks,
            COALESCE((
                SELECT p.productivity_pct FROM productivity p
                WHERE p.employee_id = e.id
                ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1
            ), 0) AS productivity_pct,
            COALESCE((
                SELECT ev.evaluation_score FROM evaluations ev
                WHERE ev.employee_id = e.id
                ORDER BY ev.evaluation_date DESC, ev.id DESC LIMIT 1
            ), 0) AS evaluation_score,
            (
                SELECT pr.predicted_category FROM predictions pr
                WHERE pr.employee_id = e.id
                ORDER BY pr.created_at DESC, pr.id DESC LIMIT 1
            ) AS latest_category,
            (
                SELECT pr.max_probability FROM predictions pr
                WHERE pr.employee_id = e.id
                ORDER BY pr.created_at DESC, pr.id DESC LIMIT 1
            ) AS latest_probability,
            (
                SELECT pr.created_at FROM predictions pr
                WHERE pr.employee_id = e.id
                ORDER BY pr.created_at DESC, pr.id DESC LIMIT 1
            ) AS last_predicted_at
        FROM employees e
        WHERE 1=1
    """
    params: List[Any] = []
    if search:
        like = f"%{search.strip()}%"
        query += " AND (e.name LIKE ? OR e.employee_code LIKE ? OR e.job_role LIKE ?)"
        params.extend([like, like, like])
    if department:
        query += " AND e.department = ?"
        params.append(department)

    query += f" ORDER BY {order_col} {order_dir}, e.id DESC"
    rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_employee_by_id(conn: sqlite3.Connection, emp_id: int) -> Optional[Dict[str, Any]]:
    """Fetch a single employee with latest metrics by database ID."""
    rows = conn.execute(
        """
        SELECT
            e.*,
            (SELECT a.working_days FROM attendance a WHERE a.employee_id = e.id ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1) AS working_days,
            (SELECT a.days_present FROM attendance a WHERE a.employee_id = e.id ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1) AS days_present,
            (SELECT a.attendance_pct FROM attendance a WHERE a.employee_id = e.id ORDER BY a.recorded_at DESC, a.id DESC LIMIT 1) AS attendance_pct,
            (SELECT p.assigned_tasks FROM productivity p WHERE p.employee_id = e.id ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1) AS assigned_tasks,
            (SELECT p.completed_tasks FROM productivity p WHERE p.employee_id = e.id ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1) AS completed_tasks,
            (SELECT p.allow_extra_tasks FROM productivity p WHERE p.employee_id = e.id ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1) AS allow_extra_tasks,
            (SELECT p.productivity_pct FROM productivity p WHERE p.employee_id = e.id ORDER BY p.recorded_at DESC, p.id DESC LIMIT 1) AS productivity_pct,
            (SELECT ev.evaluation_score FROM evaluations ev WHERE ev.employee_id = e.id ORDER BY ev.evaluation_date DESC, ev.id DESC LIMIT 1) AS evaluation_score,
            (SELECT ev.evaluator_notes FROM evaluations ev WHERE ev.employee_id = e.id ORDER BY ev.evaluation_date DESC, ev.id DESC LIMIT 1) AS evaluator_notes,
            (SELECT pr.predicted_category FROM predictions pr WHERE pr.employee_id = e.id ORDER BY pr.created_at DESC, pr.id DESC LIMIT 1) AS latest_category,
            (SELECT pr.max_probability FROM predictions pr WHERE pr.employee_id = e.id ORDER BY pr.created_at DESC, pr.id DESC LIMIT 1) AS latest_probability
        FROM employees e
        WHERE e.id = ?
        """,
        (emp_id,),
    ).fetchone()
    return dict(rows) if rows else None


def create_employee_record(
    conn: sqlite3.Connection,
    employee_code: str,
    name: str,
    department: str,
    job_role: str,
    experience_years: float,
    working_days: int,
    days_present: int,
    assigned_tasks: int,
    completed_tasks: int,
    allow_extra_tasks: bool,
    evaluation_score: float,
    evaluator_notes: str = "",
    actor: str = "admin",
) -> int:
    """Create employee and linked attendance, productivity, and evaluation records."""
    attendance_pct = calculate_attendance_pct(days_present, working_days)
    productivity_pct = calculate_productivity_pct(
        completed_tasks, assigned_tasks, allow_extra=allow_extra_tasks
    )

    cur = conn.execute(
        """
        INSERT INTO employees (employee_code, name, department, job_role, experience_years)
        VALUES (?, ?, ?, ?, ?)
        """,
        (employee_code.strip().upper(), name.strip(), department.strip(), job_role.strip(), round(experience_years, 2)),
    )
    emp_id = int(cur.lastrowid)

    conn.execute(
        """
        INSERT INTO attendance (employee_id, working_days, days_present, attendance_pct)
        VALUES (?, ?, ?, ?)
        """,
        (emp_id, working_days, days_present, attendance_pct),
    )
    conn.execute(
        """
        INSERT INTO productivity (employee_id, assigned_tasks, completed_tasks, allow_extra_tasks, productivity_pct)
        VALUES (?, ?, ?, ?, ?)
        """,
        (emp_id, assigned_tasks, completed_tasks, 1 if allow_extra_tasks else 0, productivity_pct),
    )
    conn.execute(
        """
        INSERT INTO evaluations (employee_id, evaluation_score, evaluator_notes)
        VALUES (?, ?, ?)
        """,
        (emp_id, round(evaluation_score, 2), evaluator_notes.strip()),
    )
    log_activity(
        conn,
        actor,
        "Employee Added",
        f"Registered {name.strip()} ({employee_code.strip().upper()}) in {department.strip()}",
    )
    return emp_id


def update_employee_record(
    conn: sqlite3.Connection,
    emp_id: int,
    employee_code: str,
    name: str,
    department: str,
    job_role: str,
    experience_years: float,
    working_days: int,
    days_present: int,
    assigned_tasks: int,
    completed_tasks: int,
    allow_extra_tasks: bool,
    evaluation_score: float,
    evaluator_notes: str = "",
    actor: str = "admin",
) -> None:
    """Update employee profile and insert updated attendance, productivity, and evaluation snapshots."""
    attendance_pct = calculate_attendance_pct(days_present, working_days)
    productivity_pct = calculate_productivity_pct(
        completed_tasks, assigned_tasks, allow_extra=allow_extra_tasks
    )

    conn.execute(
        """
        UPDATE employees
        SET employee_code = ?, name = ?, department = ?, job_role = ?, experience_years = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (employee_code.strip().upper(), name.strip(), department.strip(), job_role.strip(), round(experience_years, 2), emp_id),
    )
    conn.execute(
        """
        INSERT INTO attendance (employee_id, working_days, days_present, attendance_pct)
        VALUES (?, ?, ?, ?)
        """,
        (emp_id, working_days, days_present, attendance_pct),
    )
    conn.execute(
        """
        INSERT INTO productivity (employee_id, assigned_tasks, completed_tasks, allow_extra_tasks, productivity_pct)
        VALUES (?, ?, ?, ?, ?)
        """,
        (emp_id, assigned_tasks, completed_tasks, 1 if allow_extra_tasks else 0, productivity_pct),
    )
    conn.execute(
        """
        INSERT INTO evaluations (employee_id, evaluation_score, evaluator_notes)
        VALUES (?, ?, ?)
        """,
        (emp_id, round(evaluation_score, 2), evaluator_notes.strip()),
    )
    log_activity(
        conn,
        actor,
        "Employee Updated",
        f"Updated metrics for {name.strip()} ({employee_code.strip().upper()})",
    )


def save_prediction_record(
    conn: sqlite3.Connection,
    employee_id: Optional[int],
    employee_code: Optional[str],
    employee_name: Optional[str],
    department: Optional[str],
    attendance_pct: float,
    productivity_pct: float,
    experience_years: float,
    evaluation_score: float,
    predicted_category: str,
    max_probability: float,
    probabilities: Dict[str, float],
    model_name: str,
    model_version: str,
    created_at: Optional[str] = None,
    actor: str = "admin",
) -> int:
    """Append a prediction record to the predictions table without overwriting history."""
    timestamp = created_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        """
        INSERT INTO predictions (
            employee_id, employee_code, employee_name, department,
            attendance_pct, productivity_pct, experience_years, evaluation_score,
            predicted_category, max_probability, probabilities_json,
            model_name, model_version, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            employee_id,
            employee_code,
            employee_name,
            department,
            round(attendance_pct, 2),
            round(productivity_pct, 2),
            round(experience_years, 2),
            round(evaluation_score, 2),
            predicted_category,
            round(max_probability, 4),
            json.dumps(probabilities),
            model_name,
            model_version,
            timestamp,
        ),
    )
    target_label = f"{employee_name} ({employee_code})" if employee_name and employee_code else "Ad-hoc Assessment"
    log_activity(
        conn,
        actor,
        "Prediction Generated",
        f"{target_label} classified as {predicted_category} ({max_probability * 100:.1f}% max class probability)",
    )
    return int(cur.lastrowid)


def seed_initial_employees_if_empty(db_path: Path, predictor_fn=None) -> None:
    """Populate initial realistic demonstration employee records if the database has zero employees."""
    with db_connection(db_path) as conn:
        count = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        if count > 0:
            return

        sample_employees = [
            ("EMP-1001", "Aarav Sharma", "Engineering", "Senior Backend Engineer", 6.5, 220, 212, 60, 57, 92.0),
            ("EMP-1002", "Priya Nair", "Analytics", "Data Analyst", 3.0, 220, 206, 55, 51, 88.5),
            ("EMP-1003", "Rohan Verma", "Engineering", "Frontend Developer", 2.0, 220, 198, 50, 42, 79.0),
            ("EMP-1004", "Sneha Iyer", "Product", "Product Manager", 8.0, 220, 214, 48, 46, 91.0),
            ("EMP-1005", "Vikram Patel", "Sales", "Account Executive", 5.0, 220, 176, 65, 48, 72.0),
            ("EMP-1006", "Ananya Reddy", "Customer Success", "Support Specialist", 1.5, 220, 154, 70, 42, 58.0),
            ("EMP-1007", "Karthik Menon", "Operations", "Operations Lead", 11.0, 220, 194, 52, 41, 76.0),
            ("EMP-1008", "Meera Krishnan", "Human Resources", "HR Generalist", 4.5, 220, 204, 45, 41, 84.0),
            ("EMP-1009", "Devansh Gupta", "Finance", "Financial Analyst", 7.0, 220, 148, 50, 29, 54.0),
            ("EMP-1010", "Neha Joshi", "Engineering", "QA Engineer", 3.5, 220, 209, 80, 75, 89.0),
            ("EMP-1011", "Siddharth Rao", "Sales", "Sales Representative", 1.0, 220, 165, 60, 39, 63.0),
            ("EMP-1012", "Divya Kapoor", "Analytics", "ML Engineer", 5.5, 220, 215, 55, 53, 94.5),
        ]

        now = datetime.now()
        for idx, emp in enumerate(sample_employees):
            code, name, dept, role, exp, w_days, p_days, a_tasks, c_tasks, eval_score = emp
            emp_id = create_employee_record(
                conn=conn,
                employee_code=code,
                name=name,
                department=dept,
                job_role=role,
                experience_years=exp,
                working_days=w_days,
                days_present=p_days,
                assigned_tasks=a_tasks,
                completed_tasks=c_tasks,
                allow_extra_tasks=False,
                evaluation_score=eval_score,
                evaluator_notes="Initial demonstration baseline record.",
                actor="system",
            )
            if predictor_fn is not None:
                att_pct = calculate_attendance_pct(p_days, w_days)
                prod_pct = calculate_productivity_pct(c_tasks, a_tasks)
                pred = predictor_fn(att_pct, prod_pct, exp, eval_score)
                pred_date = (now - timedelta(days=(len(sample_employees) - idx) * 4)).strftime("%Y-%m-%d %H:%M:%S")
                save_prediction_record(
                    conn=conn,
                    employee_id=emp_id,
                    employee_code=code,
                    employee_name=name,
                    department=dept,
                    attendance_pct=att_pct,
                    productivity_pct=prod_pct,
                    experience_years=exp,
                    evaluation_score=eval_score,
                    predicted_category=pred["predicted_category"],
                    max_probability=pred["max_probability"],
                    probabilities=pred["probabilities"],
                    model_name=pred["model_name"],
                    model_version=pred["model_version"],
                    created_at=pred_date,
                    actor="system",
                )
