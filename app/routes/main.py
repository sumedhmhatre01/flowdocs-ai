"""
FlowDocs AI - Main Application Routes
"""

from flask import (
    Blueprint,
    current_app,
    jsonify,
    make_response,
    render_template,
)

main_bp = Blueprint("main", __name__)


# ==========================================
# Homepage
# ==========================================


@main_bp.get("/")
def home():
    """Render the application homepage."""

    return render_template("index.html")


# ==========================================
# Integration Analysis Dashboard
# ==========================================


@main_bp.get("/dashboard")
def dashboard():
    """Render the SAP CPI integration analysis dashboard."""

    response = make_response(render_template("dashboard.html"))

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Pragma"] = "no-cache"

    return response


# ==========================================
# User Guide Page
# ==========================================


@main_bp.get("/guide")
def guide():
    """Render the FlowDocs AI user guide."""

    return render_template(
        "guide.html",
        max_upload_size=current_app.config["MAX_UPLOAD_SIZE_MB"],
        session_expiry=current_app.config["TEMP_SESSION_EXPIRY_MINUTES"],
    )


# ==========================================
# About Page
# ==========================================


@main_bp.get("/about")
def about():
    """Render the FlowDocs AI about page."""

    return render_template(
        "about.html",
        app_name=current_app.config["APP_NAME"],
        app_version=current_app.config["APP_VERSION"],
        max_upload_size=current_app.config["MAX_UPLOAD_SIZE_MB"],
        session_expiry=current_app.config["TEMP_SESSION_EXPIRY_MINUTES"],
    )


# ==========================================
# Privacy Page
# ==========================================


@main_bp.get("/privacy")
def privacy():
    """Render the FlowDocs AI privacy page."""

    return render_template(
        "privacy.html",
        app_name=current_app.config["APP_NAME"],
        max_upload_size=current_app.config["MAX_UPLOAD_SIZE_MB"],
        session_expiry=current_app.config["TEMP_SESSION_EXPIRY_MINUTES"],
        max_extracted_size=current_app.config["MAX_EXTRACTED_SIZE_MB"],
        max_archive_entries=current_app.config["MAX_ARCHIVE_ENTRIES"],
    )


# ==========================================
# Application Health Check
# ==========================================


@main_bp.get("/health")
def health():
    """Application health check."""

    return (
        jsonify(
            {
                "application": current_app.config["APP_NAME"],
                "version": current_app.config["APP_VERSION"],
                "status": "Running",
            }
        ),
        200,
    )
