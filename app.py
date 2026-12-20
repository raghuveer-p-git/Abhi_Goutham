"""Flask application factory and entry point for Employee Performance Classification System."""

from pathlib import Path
from typing import Optional

from flask import Flask, jsonify, render_template, request

from config import Config
from database.db import close_db, init_db, seed_initial_employees_if_empty
from ml.predict import predict_performance
from ml.train_model import train_and_select_models
from routes.analytics import analytics_bp
from routes.auth import auth_bp
from routes.employees import employees_bp
from routes.predictions import predictions_bp
from routes.security import generate_csrf_token, validate_csrf_request


def create_app(config_class=Config, seed_demo: bool = True) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Ensure database schema exists
    db_path = Path(app.config["DATABASE_PATH"])
    schema_path = Path(app.config["SCHEMA_PATH"])
    init_db(db_path, schema_path)

    # Ensure trained ML artifacts exist
    selected_model_path = Path(app.config["SELECTED_MODEL_PATH"])
    metrics_path = Path(app.config["METRICS_PATH"])
    if not selected_model_path.exists() or not metrics_path.exists():
        train_and_select_models(
            data_path=Path(app.config["DATA_PATH"]),
            models_dir=Path(app.config["MODELS_DIR"]),
            selected_model_path=selected_model_path,
            rf_model_path=Path(app.config["RF_MODEL_PATH"]),
            metrics_path=metrics_path,
            db_path=db_path,
        )

    if seed_demo:
        seed_initial_employees_if_empty(
            db_path,
            predictor_fn=lambda att, prod, exp, ev: predict_performance(
                att, prod, exp, ev, model_path=selected_model_path
            ),
        )

    app.teardown_appcontext(close_db)

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": generate_csrf_token,
            "app_name": app.config["APP_NAME"],
        }

    @app.before_request
    def csrf_protect():
        validate_csrf_request()

    app.register_blueprint(auth_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(predictions_bp)

    def _error_response(code: int, title: str, message: str):
        if request.path.startswith("/api/"):
            return jsonify({"error": message, "status": code}), code
        return render_template("error.html", code=code, title=title, message=message), code

    @app.errorhandler(400)
    def bad_request(e):
        return _error_response(400, "Bad Request", getattr(e, "description", "Invalid request payload."))

    @app.errorhandler(403)
    def forbidden(e):
        return _error_response(403, "Access Forbidden", getattr(e, "description", "You do not have permission for this action."))

    @app.errorhandler(404)
    def not_found(e):
        return _error_response(404, "Page Not Found", "The requested resource could not be found.")

    @app.errorhandler(500)
    def server_error(e):
        return _error_response(500, "Internal Server Error", "An unexpected server error occurred.")

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=False)
