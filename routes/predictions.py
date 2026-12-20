"""ML prediction interface and immutable prediction history routes."""

import json
from typing import Any, Dict, List

from flask import (
    Blueprint,
    current_app,
    jsonify,
    render_template,
    request,
    session,
)

from database.db import (
    get_all_employees,
    get_db,
    get_employee_by_id,
    save_prediction_record,
)
from ml.evaluate_model import load_saved_metrics
from ml.predict import predict_performance
from routes.security import login_required


predictions_bp = Blueprint("predictions", __name__)


@predictions_bp.route("/predictions")
@login_required
def predictions_page():
    """Render the interactive ML prediction page."""
    db = get_db()
    employees = get_all_employees(db, sort_by="name", sort_order="asc")
    selected_emp_id = request.args.get("employee_id", type=int)
    selected_emp = get_employee_by_id(db, selected_emp_id) if selected_emp_id else None
    metrics = load_saved_metrics(current_app.config["METRICS_PATH"])

    return render_template(
        "predictions.html",
        employees=employees,
        selected_employee=selected_emp,
        model_info={
            "selected_model": metrics.get("selected_model", "Random Forest Classifier"),
            "model_version": metrics.get("model_version", "1.0.0"),
            "dataset_source": metrics.get("dataset_metadata", {}).get(
                "dataset_source", "Synthetic Demonstration Dataset"
            ),
            "is_synthetic": metrics.get("dataset_metadata", {}).get("is_synthetic", True),
        },
    )


@predictions_bp.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    """Run ML classification on 4 input features and append result to prediction history."""
    data = request.get_json(silent=True) or {}

    try:
        result = predict_performance(
            attendance_pct=data.get("attendance_pct"),
            productivity_pct=data.get("productivity_pct"),
            experience_years=data.get("experience_years"),
            evaluation_score=data.get("evaluation_score"),
            model_path=current_app.config["SELECTED_MODEL_PATH"],
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 503

    db = get_db()
    emp_id = data.get("employee_id")
    emp_record = None
    if emp_id not in (None, "", 0, "0"):
        try:
            emp_record = get_employee_by_id(db, int(emp_id))
        except (TypeError, ValueError):
            emp_record = None

    prediction_id = save_prediction_record(
        conn=db,
        employee_id=emp_record["id"] if emp_record else None,
        employee_code=emp_record["employee_code"] if emp_record else None,
        employee_name=emp_record["name"] if emp_record else (data.get("ad_hoc_label") or "Ad-hoc Assessment"),
        department=emp_record["department"] if emp_record else (data.get("department") or "Unassigned"),
        attendance_pct=result["inputs"]["attendance_pct"],
        productivity_pct=result["inputs"]["productivity_pct"],
        experience_years=result["inputs"]["experience_years"],
        evaluation_score=result["inputs"]["evaluation_score"],
        predicted_category=result["predicted_category"],
        max_probability=result["max_probability"],
        probabilities=result["probabilities"],
        model_name=result["model_name"],
        model_version=result["model_version"],
        created_at=result["predicted_at"],
        actor=session.get("username", "admin"),
    )
    db.commit()

    result["prediction_id"] = prediction_id
    if emp_record:
        result["employee"] = {
            "id": emp_record["id"],
            "employee_code": emp_record["employee_code"],
            "name": emp_record["name"],
            "department": emp_record["department"],
        }
    return jsonify(result), 200


def _query_predictions(
    db,
    search: str = "",
    category: str = "",
    department: str = "",
    date_from: str = "",
    date_to: str = "",
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM predictions WHERE 1=1"
    params: List[Any] = []
    if search:
        like = f"%{search.strip()}%"
        query += " AND (employee_name LIKE ? OR employee_code LIKE ?)"
        params.extend([like, like])
    if category:
        query += " AND predicted_category = ?"
        params.append(category)
    if department:
        query += " AND department = ?"
        params.append(department)
    if date_from:
        query += " AND date(created_at) >= date(?)"
        params.append(date_from)
    if date_to:
        query += " AND date(created_at) <= date(?)"
        params.append(date_to)

    query += " ORDER BY created_at DESC, id DESC"
    rows = db.execute(query, params).fetchall()
    items = []
    for r in rows:
        item = dict(r)
        item["probabilities"] = json.loads(item["probabilities_json"])
        items.append(item)
    return items


@predictions_bp.route("/history")
@login_required
def prediction_history():
    """View searchable and filterable prediction audit history."""
    db = get_db()
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()
    department = request.args.get("department", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    records = _query_predictions(
        db,
        search=search,
        category=category,
        department=department,
        date_from=date_from,
        date_to=date_to,
    )
    departments = [
        r["department"]
        for r in db.execute(
            "SELECT DISTINCT department FROM predictions WHERE department IS NOT NULL ORDER BY department"
        ).fetchall()
    ]
    return render_template(
        "history.html",
        records=records,
        categories=current_app.config["PERFORMANCE_CATEGORIES"],
        departments=departments,
        filters={
            "search": search,
            "category": category,
            "department": department,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@predictions_bp.route("/api/predictions")
@login_required
def api_predictions():
    """Return filtered prediction history as JSON."""
    db = get_db()
    records = _query_predictions(
        db,
        search=request.args.get("search", ""),
        category=request.args.get("category", ""),
        department=request.args.get("department", ""),
        date_from=request.args.get("date_from", ""),
        date_to=request.args.get("date_to", ""),
    )
    return jsonify({"predictions": records})
