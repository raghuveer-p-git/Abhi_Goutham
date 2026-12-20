PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS admin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'analyst')),
    theme_preference TEXT NOT NULL DEFAULT 'light' CHECK (theme_preference IN ('light', 'dark')),
    water_effect_enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_login TEXT
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    job_role TEXT NOT NULL,
    experience_years REAL NOT NULL CHECK (experience_years >= 0 AND experience_years <= 60),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    working_days INTEGER NOT NULL CHECK (working_days > 0),
    days_present INTEGER NOT NULL CHECK (days_present >= 0 AND days_present <= working_days),
    attendance_pct REAL NOT NULL CHECK (attendance_pct >= 0 AND attendance_pct <= 100),
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS productivity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    assigned_tasks INTEGER NOT NULL CHECK (assigned_tasks > 0),
    completed_tasks INTEGER NOT NULL CHECK (completed_tasks >= 0),
    allow_extra_tasks INTEGER NOT NULL DEFAULT 0,
    productivity_pct REAL NOT NULL CHECK (productivity_pct >= 0 AND productivity_pct <= 100),
    recorded_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL,
    evaluation_score REAL NOT NULL CHECK (evaluation_score >= 0 AND evaluation_score <= 100),
    evaluator_notes TEXT DEFAULT '',
    evaluation_date TEXT NOT NULL DEFAULT (date('now')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER,
    employee_code TEXT,
    employee_name TEXT,
    department TEXT,
    attendance_pct REAL NOT NULL CHECK (attendance_pct >= 0 AND attendance_pct <= 100),
    productivity_pct REAL NOT NULL CHECK (productivity_pct >= 0 AND productivity_pct <= 100),
    experience_years REAL NOT NULL CHECK (experience_years >= 0 AND experience_years <= 60),
    evaluation_score REAL NOT NULL CHECK (evaluation_score >= 0 AND evaluation_score <= 100),
    predicted_category TEXT NOT NULL CHECK (predicted_category IN ('Excellent', 'Good', 'Average', 'Needs Improvement')),
    max_probability REAL NOT NULL CHECK (max_probability >= 0 AND max_probability <= 1),
    probabilities_json TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (employee_id) REFERENCES employees(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS model_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    is_selected INTEGER NOT NULL DEFAULT 0,
    dataset_source TEXT NOT NULL,
    train_size INTEGER NOT NULL,
    test_size INTEGER NOT NULL,
    accuracy REAL NOT NULL,
    precision_macro REAL NOT NULL,
    recall_macro REAL NOT NULL,
    f1_macro REAL NOT NULL,
    cv_mean REAL NOT NULL,
    cv_std REAL NOT NULL,
    confusion_matrix_json TEXT NOT NULL,
    classification_report_json TEXT NOT NULL,
    feature_importance_json TEXT NOT NULL,
    subgroup_bias_json TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    evaluated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    details TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_employees_code ON employees(employee_code);
CREATE INDEX IF NOT EXISTS idx_employees_dept ON employees(department);
CREATE INDEX IF NOT EXISTS idx_attendance_emp ON attendance(employee_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_productivity_emp ON productivity(employee_id, recorded_at);
CREATE INDEX IF NOT EXISTS idx_evaluations_emp ON evaluations(employee_id, created_at);
CREATE INDEX IF NOT EXISTS idx_predictions_emp ON predictions(employee_id, created_at);
CREATE INDEX IF NOT EXISTS idx_predictions_cat ON predictions(predicted_category);
