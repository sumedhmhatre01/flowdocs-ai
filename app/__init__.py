"""
FlowDocs AI - Flask Application Factory

Initializes application configuration,
security extensions, application services,
blueprints and error handlers.
"""

from datetime import datetime, timezone

from flask import Flask

from app.config import get_config
from app.extensions import csrf, limiter
from app.routes import register_blueprints
from app.routes.errors import register_error_handlers
from app.security.headers import register_security_headers

from app.services.workspace_service import WorkspaceService
from app.services.upload_service import UploadService
from app.services.parsing_service import ParsingService
from app.services.analysis_storage_service import AnalysisStorageService
from app.services.dashboard_service import DashboardService
from app.services.gemini_service import GeminiService
from app.services.documentation_storage_service import (
    DocumentationStorageService,
)
from app.services.cleanup_service import WorkspaceCleanupService

from app.utils.logger import configure_logging

# ==========================================
# Flask Application Factory
# ==========================================


def create_app() -> Flask:
    """Create and configure the Flask application."""

    app = Flask(__name__)

    # ======================================
    # Application Configuration
    # ======================================

    config = get_config()

    app.config.from_object(config)

    # ======================================
    # Application Logging
    # ======================================

    configure_logging(app)

    # ======================================
    # Security Extensions
    # ======================================

    csrf.init_app(app)

    limiter.init_app(app)

    # ======================================
    # Security Headers
    # ======================================

    register_security_headers(app)

    # ======================================
    # Application Services
    # ======================================

    register_services(app)

    # ======================================
    # Application Blueprints
    # ======================================

    register_blueprints(app)

    # ======================================
    # Application Error Handlers
    # ======================================

    register_error_handlers(app)

    # ======================================
    # Global Template Context
    # ======================================

    @app.context_processor
    def inject_current_year():
        """Provide the current UTC year to templates."""

        return {"current_year": datetime.now(timezone.utc).year}

    # ======================================
    # Application Initialization Complete
    # ======================================

    app.logger.info("FlowDocs AI application initialized successfully.")

    return app


# ==========================================
# Register Application Services
# ==========================================


def register_services(app: Flask) -> None:
    """
    Initialize and register application services.

    Services are shared through Flask extensions
    within the current application process.
    """

    # ======================================
    # Temporary Workspace Service
    # ======================================

    workspace_service = WorkspaceService(
        expiry_minutes=app.config["TEMP_SESSION_EXPIRY_MINUTES"],
        secret_key=app.config["SECRET_KEY"],
    )

    app.logger.info(
        "Workspace service initialized. " "Expiration: %d minutes.",
        workspace_service.expiry_minutes,
    )

    # ======================================
    # Secure Upload Service
    # ======================================

    upload_service = UploadService(
        config=app.config,
        workspace_service=workspace_service,
    )

    app.logger.info("Upload service initialized successfully.")

    # ======================================
    # Integration Parsing Service
    # ======================================

    parsing_service = ParsingService(
        workspace_service=workspace_service,
    )

    app.logger.info("Parsing service initialized successfully.")

    # ======================================
    # Analysis Storage Service
    # ======================================

    analysis_storage_service = AnalysisStorageService(
        workspace_service=workspace_service,
    )

    app.logger.info("Analysis storage service initialized successfully.")

    # ======================================
    # Dashboard Service
    # ======================================

    dashboard_service = DashboardService()

    app.logger.info("Dashboard service initialized successfully.")

    # ======================================
    # Gemini AI Service
    # ======================================

    gemini_service = GeminiService(
        config=app.config,
    )

    app.logger.info(
        "Gemini AI service initialized. Enabled: %s.",
        gemini_service.enabled,
    )

    # ======================================
    # Documentation Storage Service
    # ======================================

    documentation_storage_service = DocumentationStorageService(
        workspace_service=workspace_service,
    )

    app.logger.info("Documentation storage service " "initialized successfully.")

    # ======================================
    # Automatic Workspace Cleanup Service
    # ======================================

    cleanup_service = WorkspaceCleanupService(
        workspace_service=workspace_service,
        interval_seconds=app.config["WORKSPACE_CLEANUP_INTERVAL_SECONDS"],
        enabled=(app.config["WORKSPACE_CLEANUP_ENABLED"] and not app.testing),
    )

    app.logger.info(
        "Workspace cleanup service initialized. " "Enabled: %s, Interval: %d seconds.",
        cleanup_service.enabled,
        cleanup_service.interval_seconds,
    )

    # ======================================
    # Register Shared Service Instances
    # ======================================

    app.extensions["workspace_service"] = workspace_service

    app.extensions["upload_service"] = upload_service

    app.extensions["parsing_service"] = parsing_service

    app.extensions["analysis_storage_service"] = analysis_storage_service

    app.extensions["dashboard_service"] = dashboard_service

    app.extensions["gemini_service"] = gemini_service

    app.extensions["documentation_storage_service"] = documentation_storage_service

    app.extensions["cleanup_service"] = cleanup_service

    # ======================================
    # Service Registration Complete
    # ======================================

    app.logger.info("All FlowDocs AI application services " "registered successfully.")
