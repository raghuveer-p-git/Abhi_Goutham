# Employee Performance Classification System (EPCS)

A full-stack Machine Learning web application built with **Flask**, **Scikit-learn**, **SQLite**, **Bootstrap 5**, and **Chart.js** to manage employee metrics and classify performance across four categories (**Excellent**, **Good**, **Average**, **Needs Improvement**).

## Key Features

- **Vertical-Scrolling Glassmorphism Dashboard**: 8 real-time database KPIs, 6 interactive Chart.js visualizations, live search/department/date filters, recent activity trail, and dark/light theme switcher.
- **Interactive Mouse Water Ripple Effect**: Canvas-driven subtle liquid waves and click splash ripples (`static/js/ripple.js`) that never block UI controls and respect touch devices and `prefers-reduced-motion`.
- **Employee Registration & Automatic Calculations**:
  - Attendance Percentage = `(Days Present / Total Working Days) × 100`
  - Productivity Percentage = `(Completed Tasks / Assigned Tasks) × 100` (with optional extra-work validation)
  - Role-matched individual performance analysis to avoid misleading cross-role comparisons.
- **Scikit-learn ML Pipeline**:
  - Uses 4 job-relevant input features: `attendance_pct`, `productivity_pct`, `experience_years`, `evaluation_score`.
  - Trains and compares **Random Forest Classifier**, **Decision Tree Classifier**, and **Logistic Regression** using Stratified 80/20 split and 5-fold cross-validation (`f1_macro`) for model selection.
  - Evaluates Accuracy, Precision, Recall, F1-score, Confusion Matrix, Feature Importance, and Experience-Subgroup error checks.
- **Immutable Prediction Audit History & Exports**: Every prediction is persisted in SQLite (`predictions` table) with timestamps and class probabilities. Export real DB reports as **PDF**, **Excel (.xlsx)**, or **CSV**.
- **Security**: Hashed administrator passwords (`werkzeug.security`), CSRF protection on forms and JSON endpoints, parameterized SQL queries, session cookie hardening, and input validation.

## Quick Start

```powershell
cd employee_performance_classification
.\.venv\Scripts\activate
python -m ml.train_model
python app.py
```

Open `http://127.0.0.1:5000` in your browser.
Default administrator credentials: `admin` / `Admin@123`.

## Running Tests

```powershell
cd employee_performance_classification
.\.venv\Scripts\pytest.exe -v
```

## Model & Data Limitations

- Initial training uses a generated **synthetic demonstration dataset** (`data/employee_dataset.csv`). Reported metrics demonstrate pipeline behavior and do not represent real-world HR predictive validity.
- Class probabilities represent relative model scoring across the four tiers and are not calibrated guarantees of correctness.
- Experience in years is not treated as an automatic proxy for higher performance.
- Predictions are decision-support insights and must never be used to make automated employment decisions.
