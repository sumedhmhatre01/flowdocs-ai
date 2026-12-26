"""
FlowDocs AI - Application Blueprint Registration

Registers application pages, upload management,
integration analysis and documentation routes.
"""

from flask import Flask

from app.routes.main import main_bp

from app.routes.upload import upload_bp

from app.routes.analysis import analysis_bp

from app.routes.documentation import documentation_bp

# ==========================================
# Register Application Blueprints
# ==========================================


def register_blueprints(app: Flask) -> None:
    """Register all application blueprints."""

    # ======================================
    # Main Application Routes
    # ======================================

    app.register_blueprint(main_bp)

    # ======================================
    # Upload Management Routes
    # ======================================

    app.register_blueprint(upload_bp)

    # ======================================
    # Integration Analysis Routes
    # ======================================

    app.register_blueprint(analysis_bp)

    # ======================================
    # Documentation Generation Routes
    # ======================================

    app.register_blueprint(documentation_bp)

    # ======================================
    # Blueprint Registration Complete
    # ======================================

    app.logger.info("All application blueprints registered successfully.")
