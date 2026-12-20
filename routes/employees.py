"""Employee CRUD, calculation validation, and individual performance analysis routes."""

import json
import sqlite3
from typing import Any, Dict, Tuple

from flask import (
    Blueprint,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from database.db import (
    calculate_attendance_pct,
    calculate_productivity_pct,
    create_employee_record,
    get_all_employees,
    get_db,
    get_employee_by_id,
    log_activity,
    save_prediction_record,
    update_employee_record,
)
from ml.predict import predict_performance
from routes.security import admin_required, login_required


employees_bp = Blueprint("employees", __name__)


def _parse_employee_form(data: Dict[str, Any]) -> Tuple[Dict[str, Any], list]:
    """Validate and parse employee creation/update payload."""
    errors = []
    employee_code = str(data.get("employee_code") or "").strip().upper()
    name = str(data.get("name") or "").strip()
    department = str(data.get("department") or "").strip()
    job_role = str(data.get("job_role") or "").strip()
    evaluator_notes = str(data.get("evaluator_notes") or "").strip()
    allow_extra_tasks = str(data.get("allow_extra_tasks") or "").lower() in ("1", "true", "on", "yes")

    if not employee_code or len(employee_code) < 2:
        errors.append("Employee ID is required (minimum 2 characters).")
    if not name or len(name) < 2:
        errors.append("Employee Name is required.")
    if not department:
        errors.append("Department is required.")
    if not job_role:
        errors.append("Job Role is required.")

    try:
        experience_years = float(data.get("experience_years"))
        if not (0.0 <= experience_years <= 60.0):
            errors.append("Experience in Years must be between 0 and 60.")
    except (TypeError, ValueError):
        experience_years = 0.0
        errors.append("Experience in Years must be a valid number.")

    try:
        working_days = int(data.get("working_days"))
        days_present = int(data.get("days_present"))
        calculate_attendance_pct(days_present, working_days)
    except (TypeError, ValueError) as exc:
        working_days, days_present = 0, 0
        errors.append(str(exc) if "days" in str(exc).lower() else "Working days and days present must be valid integers.")

    try:
        assigned_tasks = int(data.get("assigned_tasks"))
        completed_tasks = int(data.get("completed_tasks"))
        calculate_productivity_pct(completed_tasks, assigned_tasks, allow_extra=allow_extra_tasks)
    except (TypeError, ValueError) as exc:
        assigned_tasks, completed_tasks = 0, 0
        errors.append(str(exc) if "tasks" in str(exc).lower() else "Assigned tasks and completed tasks must be valid integers.")

    try:
        evaluation_score = float(data.get("evaluation_score"))
        if not (0.0 <= evaluation_score <= 100.0):
            errors.append("Evaluation Score must be between 0 and 100.")
    except (TypeError, ValueError):
        evaluation_score = 0.0
        errors.append("Evaluation Score must be a valid number.")

    parsed = {
        "employee_code": employee_code,
        "name": name,
        "department": department,
        "job_role": job_role,
        "experience_years": experience_years,
        "working_days": working_days,
        "days_present": days_present,
        "assigned_tasks": assigned_tasks,
        "completed_tasks": completed_tasks,
        "allow_extra_tasks": allow_extra_tasks,
        "evaluation_score": evaluation_score,
        "evaluator_notes": evaluator_notes,
    }
    return parsed, errors


@employees_bp.route("/employees")
@login_required
def list_employees():
    """Render searchable, filterable, sortable employee directory."""
    db = get_db()
    search = request.args.get("search", "").strip()
    department = request.args.get("department", "").strip()
    sort_by = request.args.get("sort_by", "created_at")
    sort_order = request.args.get("sort_order", "desc")

    employees = get_all_employees(
        db, search=search, department=department, sort_by=sort_by, sort_order=sort_order
    )
    departments = [
        r["department"]
        for r in db.execute("SELECT DISTINCT department FROM employees ORDER BY department").fetchall()
    ]
    return render_template(
        "employees.html",
        employees=employees,
        departments=departments or current_app.config["DEPARTMENTS"],
        search=search,
        selected_department=department,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@employees_bp.route("/employees/add", methods=["GET", "POST"])
@admin_required
def add_employee():
    """Register a new employee with automatic attendance & productivity calculations."""
    departments = current_app.config["DEPARTMENTS"]
    if request.method == "POST":
        parsed, errors = _parse_employee_form(request.form)
        run_prediction = request.form.get("run_prediction") == "on"

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("add_employee.html", departments=departments, form_data=request.form, mode="add"), 400

        db = get_db()
        try:
            emp_id = create_employee_record(
                conn=db,
                actor=session.get("username", "admin"),
                **parsed,
            )
            if run_prediction:
                att_pct = calculate_attendance_pct(parsed["days_present"], parsed["working_days"])
                prod_pct = calculate_productivity_pct(
                    parsed["completed_tasks"], parsed["assigned_tasks"], parsed["allow_extra_tasks"]
                )
                pred = predict_performance(
                    att_pct,
                    prod_pct,
                    parsed["experience_years"],
                    parsed["evaluation_score"],
                    model_path=current_app.config["SELECTED_MODEL_PATH"],
                )
                save_prediction_record(
                    conn=db,
                    employee_id=emp_id,
                    employee_code=parsed["employee_code"],
                    employee_name=parsed["name"],
                    department=parsed["department"],
                    attendance_pct=att_pct,
                    productivity_pct=prod_pct,
                    experience_years=parsed["experience_years"],
                    evaluation_score=parsed["evaluation_score"],
                    predicted_category=pred["predicted_category"],
                    max_probability=pred["max_probability"],
                    probabilities=pred["probabilities"],
                    model_name=pred["model_name"],
                    model_version=pred["model_version"],
                    actor=session.get("username", "admin"),
                )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash(f"Employee ID '{parsed['employee_code']}' already exists. Duplicate IDs are not allowed.", "danger")
            return render_template("add_employee.html", departments=departments, form_data=request.form, mode="add"), 409

        flash(f"Employee {parsed['name']} ({parsed['employee_code']}) registered successfully.", "success")
        return redirect(url_for("employees.employee_details", emp_id=emp_id))

    return render_template("add_employee.html", departments=departments, form_data={}, mode="add")


@employees_bp.route("/employees/<int:emp_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_employee(emp_id: int):
    """Edit an existing employee profile and update attendance/productivity/evaluation metrics."""
    db = get_db()
    emp = get_employee_by_id(db, emp_id)
    if emp is None:
        flash("Employee record not found.", "warning")
        return redirect(url_for("employees.list_employees"))

    departments = current_app.config["DEPARTMENTS"]
    if request.method == "POST":
        parsed, errors = _parse_employee_form(request.form)
        run_prediction = request.form.get("run_prediction") == "on"
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "add_employee.html",
                departments=departments,
                form_data=request.form,
                employee=emp,
                mode="edit",
            ), 400

        try:
            update_employee_record(
                conn=db,
                emp_id=emp_id,
                actor=session.get("username", "admin"),
                **parsed,
            )
            if run_prediction:
                att_pct = calculate_attendance_pct(parsed["days_present"], parsed["working_days"])
                prod_pct = calculate_productivity_pct(
                    parsed["completed_tasks"], parsed["assigned_tasks"], parsed["allow_extra_tasks"]
                )
                pred = predict_performance(
                    att_pct,
                    prod_pct,
                    parsed["experience_years"],
                    parsed["evaluation_score"],
                    model_path=current_app.config["SELECTED_MODEL_PATH"],
                )
                save_prediction_record(
                    conn=db,
                    employee_id=emp_id,
                    employee_code=parsed["employee_code"],
                    employee_name=parsed["name"],
                    department=parsed["department"],
                    attendance_pct=att_pct,
                    productivity_pct=prod_pct,
                    experience_years=parsed["experience_years"],
                    evaluation_score=parsed["evaluation_score"],
                    predicted_category=pred["predicted_category"],
                    max_probability=pred["max_probability"],
                    probabilities=pred["probabilities"],
                    model_name=pred["model_name"],
                    model_version=pred["model_version"],
                    actor=session.get("username", "admin"),
                )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash(f"Employee ID '{parsed['employee_code']}' belongs to another employee.", "danger")
            return render_template(
                "add_employee.html",
                departments=departments,
                form_data=request.form,
                employee=emp,
                mode="edit",
            ), 409

        flash("Employee metrics updated successfully.", "success")
        return redirect(url_for("employees.employee_details", emp_id=emp_id))

    return render_template(
        "add_employee.html",
        departments=departments,
        form_data=emp,
        employee=emp,
        mode="edit",
    )


@employees_bp.route("/employees/<int:emp_id>/delete", methods=["POST"])
@admin_required
def delete_employee(emp_id: int):
    """Delete an employee record (prediction history stays preserved with NULL employee_id)."""
    db = get_db()
    emp = get_employee_by_id(db, emp_id)
    if emp is None:
        flash("Employee not found.", "warning")
        return redirect(url_for("employees.list_employees"))

    db.execute("DELETE FROM employees WHERE id = ?", (emp_id,))
    log_activity(
        db,
        session.get("username", "admin"),
        "Employee Deleted",
        f"Removed employee {emp['name']} ({emp['employee_code']}); prediction audit records retained.",
    )
    db.commit()
    flash(f"Employee {emp['name']} ({emp['employee_code']}) deleted.", "info")
    return redirect(url_for("employees.list_employees"))


@employees_bp.route("/employees/<int:emp_id>")
@login_required
def employee_details(emp_id: int):
    """Individual employee performance analysis page with role-matched comparisons."""
    db = get_db()
    emp = get_employee_by_id(db, emp_id)
    if emp is None:
        flash("Employee not found.", "warning")
        return redirect(url_for("employees.list_employees"))

    pred_rows = db.execute(
        """
        SELECT * FROM predictions
        WHERE employee_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (emp_id,),
    ).fetchall()
    prediction_history = []
    for r in pred_rows:
        item = dict(r)
        item["probabilities"] = json.loads(item["probabilities_json"])
        prediction_history.append(item)

    # Role-matched peer comparison (same job role first, fallback to same department)
    all_emps = get_all_employees(db, department=emp["department"], sort_by="name", sort_order="asc")
    same_role_peers = [e for e in all_emps if e["job_role"].lower() == emp["job_role"].lower()]
    comparison_scope = "Same Job Role"
    if len(same_role_peers) < 2:
        same_role_peers = all_emps
        comparison_scope = f"Same Department ({emp['department']})"

    peer_avg = {
        "attendance_pct": round(sum(e["attendance_pct"] for e in same_role_peers) / max(len(same_role_peers), 1), 2),
        "productivity_pct": round(sum(e["productivity_pct"] for e in same_role_peers) / max(len(same_role_peers), 1), 2),
        "evaluation_score": round(sum(e["evaluation_score"] for e in same_role_peers) / max(len(same_role_peers), 1), 2),
    }

    return render_template(
        "employee_details.html",
        employee=emp,
        prediction_history=prediction_history,
        peers=same_role_peers,
        peer_avg=peer_avg,
        comparison_scope=comparison_scope,
    )


@employees_bp.route("/performance-analysis")
@login_required
def performance_analysis_hub():
    """Performance Analysis hub allowing selection of an employee or role-grouped comparison."""
    db = get_db()
    employees = get_all_employees(db, sort_by="name", sort_order="asc")
    selected_id = request.args.get("employee_id", type=int)
    if selected_id:
        return redirect(url_for("employees.employee_details", emp_id=selected_id))
    if employees:
        return redirect(url_for("employees.employee_details", emp_id=employees[0]["id"]))
    flash("Add an employee first to view individual performance analysis.", "info")
    return redirect(url_for("employees.add_employee"))


@employees_bp.route("/api/employees", methods=["GET", "POST"])
@login_required
def api_employees():
    """JSON API for listing or creating employees."""
    db = get_db()
    if request.method == "GET":
        search = request.args.get("search", "")
        department = request.args.get("department", "")
        sort_by = request.args.get("sort_by", "created_at")
        sort_order = request.args.get("sort_order", "desc")
        return jsonify(
            {
                "employees": get_all_employees(
                    db, search=search, department=department, sort_by=sort_by, sort_order=sort_order
                )
            }
        )

    payload = request.get_json(silent=True) or {}
    parsed, errors = _parse_employee_form(payload)
    if errors:
        return jsonify({"errors": errors}), 400

    try:
        emp_id = create_employee_record(conn=db, actor=session.get("username", "admin"), **parsed)
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": f"Duplicate Employee ID '{parsed['employee_code']}'."}), 409

    return jsonify({"employee": get_employee_by_id(db, emp_id)}), 201


@employees_bp.route("/api/employees/<int:emp_id>", methods=["GET", "DELETE"])
@login_required
def api_employee_item(emp_id: int):
    """JSON API for fetching or deleting a specific employee."""
    db = get_db()
    emp = get_employee_by_id(db, emp_id)
    if emp is None:
        return jsonify({"error": "Employee not found."}), 404

    if request.method == "DELETE":
        db.execute("DELETE FROM employees WHERE id = ?", (emp_id,))
        log_activity(db, session.get("username", "admin"), "Employee Deleted", f"API removed {emp['employee_code']}")
        db.commit()
        return jsonify({"deleted": True, "id": emp_id})

    return jsonify({"employee": emp})
