"""Dashboard, analytics, exportable reports (PDF/CSV/Excel), and ML model evaluation routes."""

import csv
import io
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

from config import Config
from database.db import get_all_employees, get_db, log_activity
from ml.evaluate_model import load_saved_metrics
from ml.train_model import train_and_select_models
from routes.security import admin_required, login_required


analytics_bp = Blueprint("analytics", __name__)


def _build_dashboard_payload(
    db,
    search: str = "",
    department: str = "",
    date_from: str = "",
    date_to: str = "",
) -> Dict[str, Any]:
    """Compute real database KPIs, 6 chart datasets, recent activity, and recent predictions."""
    employees = get_all_employees(db, search=search, department=department, sort_by="created_at", sort_order="desc")

    pred_query = "SELECT * FROM predictions WHERE 1=1"
    pred_params: List[Any] = []
    if department:
        pred_query += " AND department = ?"
        pred_params.append(department)
    if search:
        like = f"%{search.strip()}%"
        pred_query += " AND (employee_name LIKE ? OR employee_code LIKE ?)"
        pred_params.extend([like, like])
    if date_from:
        pred_query += " AND date(created_at) >= date(?)"
        pred_params.append(date_from)
    if date_to:
        pred_query += " AND date(created_at) <= date(?)"
        pred_params.append(date_to)
    pred_query += " ORDER BY created_at DESC, id DESC"
    predictions = [dict(r) for r in db.execute(pred_query, pred_params).fetchall()]

    # Category counts based on each filtered employee's latest classification
    categories = Config.PERFORMANCE_CATEGORIES
    cat_counts = {c: 0 for c in categories}
    for emp in employees:
        cat = emp.get("latest_category")
        if cat in cat_counts:
            cat_counts[cat] += 1

    total_employees = len(employees)
    total_predictions = len(predictions)
    avg_attendance = round(
        sum(e["attendance_pct"] for e in employees) / total_employees, 1
    ) if total_employees else 0.0
    avg_productivity = round(
        sum(e["productivity_pct"] for e in employees) / total_employees, 1
    ) if total_employees else 0.0

    # Department aggregations
    dept_stats: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "count": 0,
            "att_sum": 0.0,
            "prod_sum": 0.0,
            "eval_sum": 0.0,
            "Excellent": 0,
            "Good": 0,
            "Average": 0,
            "Needs Improvement": 0,
        }
    )
    for emp in employees:
        d = emp["department"]
        dept_stats[d]["count"] += 1
        dept_stats[d]["att_sum"] += emp["attendance_pct"]
        dept_stats[d]["prod_sum"] += emp["productivity_pct"]
        dept_stats[d]["eval_sum"] += emp["evaluation_score"]
        if emp.get("latest_category") in categories:
            dept_stats[d][emp["latest_category"]] += 1

    dept_labels = sorted(dept_stats.keys())
    dept_avg_att = [
        round(dept_stats[d]["att_sum"] / dept_stats[d]["count"], 1) for d in dept_labels
    ]
    dept_avg_prod = [
        round(dept_stats[d]["prod_sum"] / dept_stats[d]["count"], 1) for d in dept_labels
    ]
    dept_avg_eval = [
        round(dept_stats[d]["eval_sum"] / dept_stats[d]["count"], 1) for d in dept_labels
    ]

    # Performance trend line grouped by date (chronological)
    trend_buckets: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"eval_sum": 0.0, "prod_sum": 0.0, "att_sum": 0.0, "count": 0}
    )
    for p in reversed(predictions):
        day = str(p["created_at"])[:10]
        trend_buckets[day]["eval_sum"] += p["evaluation_score"]
        trend_buckets[day]["prod_sum"] += p["productivity_pct"]
        trend_buckets[day]["att_sum"] += p["attendance_pct"]
        trend_buckets[day]["count"] += 1

    trend_labels = sorted(trend_buckets.keys())
    trend_eval = [
        round(trend_buckets[d]["eval_sum"] / trend_buckets[d]["count"], 1) for d in trend_labels
    ]
    trend_prod = [
        round(trend_buckets[d]["prod_sum"] / trend_buckets[d]["count"], 1) for d in trend_labels
    ]
    trend_att = [
        round(trend_buckets[d]["att_sum"] / trend_buckets[d]["count"], 1) for d in trend_labels
    ]

    # Prediction category history distribution (across all matching predictions)
    pred_cat_counts = {c: 0 for c in categories}
    for p in predictions:
        if p["predicted_category"] in pred_cat_counts:
            pred_cat_counts[p["predicted_category"]] += 1

    # Top/sample employee bars for attendance & productivity comparison
    top_emps = employees[:8]
    emp_names = [f"{e['name'].split()[0]} ({e['employee_code']})" for e in top_emps]
    emp_att_vals = [e["attendance_pct"] for e in top_emps]
    emp_prod_vals = [e["productivity_pct"] for e in top_emps]
    emp_eval_vals = [e["evaluation_score"] for e in top_emps]

    activities = [
        dict(r)
        for r in db.execute(
            "SELECT * FROM activity_logs ORDER BY created_at DESC, id DESC LIMIT 8"
        ).fetchall()
    ]

    recent_classified = []
    for p in predictions[:8]:
        item = dict(p)
        item["probabilities"] = json.loads(item["probabilities_json"])
        recent_classified.append(item)

    return {
        "kpis": {
            "total_employees": total_employees,
            "excellent_performers": cat_counts["Excellent"],
            "good_performers": cat_counts["Good"],
            "average_performers": cat_counts["Average"],
            "needs_improvement": cat_counts["Needs Improvement"],
            "total_predictions": total_predictions,
            "avg_attendance": avg_attendance,
            "avg_productivity": avg_productivity,
        },
        "charts": {
            "performance_distribution": {
                "labels": categories,
                "values": [cat_counts[c] for c in categories],
            },
            "attendance_overview": {
                "labels": dept_labels if dept_labels else ["No Data"],
                "values": dept_avg_att if dept_avg_att else [0],
                "employee_labels": emp_names,
                "employee_values": emp_att_vals,
            },
            "productivity_comparison": {
                "labels": emp_names if emp_names else ["No Data"],
                "productivity": emp_prod_vals if emp_prod_vals else [0],
                "evaluation": emp_eval_vals if emp_eval_vals else [0],
            },
            "department_performance": {
                "labels": dept_labels,
                "excellent": [dept_stats[d]["Excellent"] for d in dept_labels],
                "good": [dept_stats[d]["Good"] for d in dept_labels],
                "average": [dept_stats[d]["Average"] for d in dept_labels],
                "needs_improvement": [dept_stats[d]["Needs Improvement"] for d in dept_labels],
                "avg_eval": dept_avg_eval,
                "avg_prod": dept_avg_prod,
            },
            "performance_trend": {
                "labels": trend_labels,
                "evaluation": trend_eval,
                "productivity": trend_prod,
                "attendance": trend_att,
            },
            "category_distribution": {
                "labels": categories,
                "values": [pred_cat_counts[c] for c in categories],
            },
        },
        "recent_activity": activities,
        "recently_classified": recent_classified,
        "employees": employees,
    }


@analytics_bp.route("/")
@login_required
def dashboard():
    """Render the vertical-scrolling Admin Analytics Dashboard."""
    db = get_db()
    search = request.args.get("search", "").strip()
    department = request.args.get("department", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    payload = _build_dashboard_payload(
        db, search=search, department=department, date_from=date_from, date_to=date_to
    )
    departments = [
        r["department"]
        for r in db.execute("SELECT DISTINCT department FROM employees ORDER BY department").fetchall()
    ]
    return render_template(
        "dashboard.html",
        dashboard=payload,
        departments=departments,
        filters={
            "search": search,
            "department": department,
            "date_from": date_from,
            "date_to": date_to,
        },
    )


@analytics_bp.route("/api/dashboard")
@login_required
def api_dashboard():
    """Return real-time filtered dashboard KPIs and charts as JSON."""
    db = get_db()
    payload = _build_dashboard_payload(
        db,
        search=request.args.get("search", ""),
        department=request.args.get("department", ""),
        date_from=request.args.get("date_from", ""),
        date_to=request.args.get("date_to", ""),
    )
    return jsonify(payload)


def _compute_analytics_summary(db) -> Dict[str, Any]:
    """Compute monthly overview, department stats, and prediction summary for Analytics & Reports."""
    base = _build_dashboard_payload(db)
    employees = base["employees"]

    # Department summary table
    dept_map: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {
            "department": "",
            "headcount": 0,
            "avg_attendance": 0.0,
            "avg_productivity": 0.0,
            "avg_evaluation": 0.0,
            "avg_experience": 0.0,
            "excellent": 0,
            "good": 0,
            "average": 0,
            "needs_improvement": 0,
        }
    )
    for e in employees:
        d = e["department"]
        row = dept_map[d]
        row["department"] = d
        row["headcount"] += 1
        row["avg_attendance"] += e["attendance_pct"]
        row["avg_productivity"] += e["productivity_pct"]
        row["avg_evaluation"] += e["evaluation_score"]
        row["avg_experience"] += e["experience_years"]
        cat = e.get("latest_category")
        if cat == "Excellent":
            row["excellent"] += 1
        elif cat == "Good":
            row["good"] += 1
        elif cat == "Average":
            row["average"] += 1
        elif cat == "Needs Improvement":
            row["needs_improvement"] += 1

    dept_rows = []
    for d in sorted(dept_map.keys()):
        r = dept_map[d]
        n = r["headcount"]
        r["avg_attendance"] = round(r["avg_attendance"] / n, 1)
        r["avg_productivity"] = round(r["avg_productivity"] / n, 1)
        r["avg_evaluation"] = round(r["avg_evaluation"] / n, 1)
        r["avg_experience"] = round(r["avg_experience"] / n, 1)
        dept_rows.append(r)

    # Monthly prediction summary
    monthly_rows = [
        dict(r)
        for r in db.execute(
            """
            SELECT
                strftime('%Y-%m', created_at) AS month,
                COUNT(*) AS total_predictions,
                ROUND(AVG(attendance_pct), 1) AS avg_attendance,
                ROUND(AVG(productivity_pct), 1) AS avg_productivity,
                ROUND(AVG(evaluation_score), 1) AS avg_evaluation,
                SUM(CASE WHEN predicted_category = 'Excellent' THEN 1 ELSE 0 END) AS excellent_count,
                SUM(CASE WHEN predicted_category = 'Good' THEN 1 ELSE 0 END) AS good_count,
                SUM(CASE WHEN predicted_category = 'Average' THEN 1 ELSE 0 END) AS average_count,
                SUM(CASE WHEN predicted_category = 'Needs Improvement' THEN 1 ELSE 0 END) AS needs_improvement_count
            FROM predictions
            GROUP BY strftime('%Y-%m', created_at)
            ORDER BY month DESC
            """
        ).fetchall()
    ]

    return {
        "base": base,
        "dept_rows": dept_rows,
        "monthly_rows": monthly_rows,
    }


@analytics_bp.route("/analytics")
@login_required
def analytics_page():
    """Render comprehensive analytics & department statistics page."""
    db = get_db()
    summary = _compute_analytics_summary(db)
    return render_template("analytics.html", summary=summary)


@analytics_bp.route("/reports")
@login_required
def reports_page():
    """Render exportable reports page (PDF, CSV, Excel)."""
    db = get_db()
    summary = _compute_analytics_summary(db)
    return render_template("reports.html", summary=summary)


@analytics_bp.route("/reports/export/<fmt>")
@login_required
def export_report(fmt: str):
    """Export real employee & performance classification records as CSV, Excel, or PDF."""
    db = get_db()
    employees = get_all_employees(db, sort_by="employee_code", sort_order="asc")
    fmt = fmt.lower()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    headers = [
        "Employee ID",
        "Name",
        "Department",
        "Job Role",
        "Experience (Yrs)",
        "Attendance (%)",
        "Productivity (%)",
        "Evaluation Score",
        "Latest Category",
        "Max Probability (%)",
    ]
    rows = [
        [
            e["employee_code"],
            e["name"],
            e["department"],
            e["job_role"],
            e["experience_years"],
            e["attendance_pct"],
            e["productivity_pct"],
            e["evaluation_score"],
            e.get("latest_category") or "Not Classified",
            round((e.get("latest_probability") or 0) * 100, 1) if e.get("latest_probability") else "-",
        ]
        for e in employees
    ]

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(rows)
        log_activity(db, session.get("username", "admin"), "Report Exported", "Exported CSV performance report")
        db.commit()
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename=epcs_report_{timestamp}.csv"},
        )

    if fmt in ("xlsx", "excel"):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Employee Performance"
        ws.append(headers)
        header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
        for row in rows:
            ws.append(row)
        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 34)

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        log_activity(db, session.get("username", "admin"), "Report Exported", "Exported Excel performance report")
        db.commit()
        return send_file(
            buf,
            as_attachment=True,
            download_name=f"epcs_report_{timestamp}.xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    if fmt == "pdf":
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=24, rightMargin=24, topMargin=32, bottomMargin=28)
        styles = getSampleStyleSheet()
        elements = [
            Paragraph("Employee Performance Classification System - Analytics Report", styles["Title"]),
            Paragraph(
                f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Total Employees: {len(employees)}",
                styles["Normal"],
            ),
            Spacer(1, 12),
        ]

        pdf_headers = ["ID", "Name", "Department", "Exp", "Att%", "Prod%", "Eval", "Category"]
        pdf_data = [pdf_headers] + [
            [
                e["employee_code"],
                e["name"][:20],
                e["department"][:16],
                f"{e['experience_years']}",
                f"{e['attendance_pct']}%",
                f"{e['productivity_pct']}%",
                f"{e['evaluation_score']}",
                e.get("latest_category") or "Pending",
            ]
            for e in employees
        ]
        table = Table(pdf_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        elements.append(table)
        doc.build(elements)
        buf.seek(0)
        log_activity(db, session.get("username", "admin"), "Report Exported", "Exported PDF performance report")
        db.commit()
        return send_file(
            buf,
            as_attachment=True,
            download_name=f"epcs_report_{timestamp}.pdf",
            mimetype="application/pdf",
        )

    flash("Unsupported export format. Choose CSV, Excel, or PDF.", "danger")
    return redirect(url_for("analytics.reports_page"))


@analytics_bp.route("/model-evaluation")
@login_required
def model_evaluation():
    """Display evaluated ML model metrics, confusion matrices, feature importances, and limitations."""
    metrics = load_saved_metrics(current_app.config["METRICS_PATH"])
    return render_template("model_evaluation.html", metrics=metrics)


@analytics_bp.route("/model-evaluation/retrain", methods=["POST"])
@admin_required
def retrain_models():
    """Retrain all 3 models on the active dataset or an uploaded custom labeled CSV."""
    dataset_path = Path(current_app.config["DATA_PATH"])
    uploaded = request.files.get("dataset_file")

    if uploaded and uploaded.filename:
        filename = secure_filename(uploaded.filename)
        if not filename.lower().endswith(".csv"):
            flash("Uploaded dataset must be a .csv file.", "danger")
            return redirect(url_for("analytics.model_evaluation"))
        custom_path = dataset_path.parent / f"uploaded_{filename}"
        custom_path.parent.mkdir(parents=True, exist_ok=True)
        uploaded.save(custom_path)
        target_path = custom_path
    else:
        target_path = dataset_path

    try:
        result = train_and_select_models(
            data_path=target_path,
            models_dir=current_app.config["MODELS_DIR"],
            selected_model_path=current_app.config["SELECTED_MODEL_PATH"],
            rf_model_path=current_app.config["RF_MODEL_PATH"],
            metrics_path=current_app.config["METRICS_PATH"],
            db_path=current_app.config["DATABASE_PATH"],
        )
    except Exception as exc:
        flash(f"Model training failed: {exc}", "danger")
        return redirect(url_for("analytics.model_evaluation"))

    db = get_db()
    log_activity(
        db,
        session.get("username", "admin"),
        "ML Pipeline Retrained",
        f"Selected {result['selected_model']} on {result['dataset_metadata']['dataset_source']}",
    )
    db.commit()
    flash(
        f"Models retrained successfully. Selected model (by CV Macro F1): {result['selected_model']}.",
        "success",
    )
    return redirect(url_for("analytics.model_evaluation"))
