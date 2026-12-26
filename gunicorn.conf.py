"""
FlowDocs AI - Gunicorn Production Configuration

Configures the production WSGI server,
workspace recovery, background cleanup
and graceful worker shutdown.
"""

import os
import sys

# ==========================================
# Server Binding
# ==========================================


bind = f"0.0.0.0:{os.getenv('PORT', '10000')}"


# ==========================================
# Worker Configuration
# ==========================================


workers = 1

worker_class = "gthread"

threads = 2


# ==========================================
# Request and Shutdown Configuration
# ==========================================


timeout = 180

graceful_timeout = 30

keepalive = 5


# ==========================================
# Worker Lifecycle Configuration
# ==========================================


max_requests = 0

max_requests_jitter = 0

preload_app = False

reload = False

daemon = False


# ==========================================
# Logging Configuration
# ==========================================


accesslog = "-"

errorlog = "-"

loglevel = "info"

capture_output = True


# ==========================================
# Production Worker Initialization
# ==========================================


def post_worker_init(worker):
    """
    Initialize application services after Gunicorn
    loads the Flask application inside its worker.
    """

    from run import (
        app,
        recover_startup_workspaces,
    )

    # ======================================
    # Validate Production Environment
    # ======================================

    if app.config["APP_ENV"] != "production":

        raise RuntimeError("Gunicorn requires APP_ENV=production.")

    worker.flowdocs_lifecycle_initialized = True

    app.logger.info("FlowDocs AI production worker initialization started.")

    # ======================================
    # Recover Orphaned Workspaces
    # ======================================

    recover_startup_workspaces()

    # ======================================
    # Initialize Background Cleanup
    # ======================================

    cleanup_service = app.extensions["cleanup_service"]

    if app.config["WORKSPACE_CLEANUP_ENABLED"]:

        started = cleanup_service.start()

        if not started and not cleanup_service.is_running():

            raise RuntimeError("Unable to initialize workspace " "cleanup service.")

        app.logger.info("Production workspace cleanup " "initialized successfully.")

    # ======================================
    # Production Initialization Complete
    # ======================================

    app.logger.info("FlowDocs AI production worker " "initialized successfully.")


# ==========================================
# Production Worker Shutdown
# ==========================================


def worker_exit(server, worker):
    """
    Stop application services and clean registered
    temporary workspaces during worker shutdown.
    """

    if not getattr(
        worker,
        "flowdocs_lifecycle_initialized",
        False,
    ):

        return

    application_module = sys.modules.get("run")

    if application_module is None:

        return

    try:

        application_module.shutdown_application_services()

    except Exception as exc:

        server.log.error(
            "FlowDocs AI production shutdown failed. " "Error type: %s.",
            type(exc).__name__,
        )

    finally:

        worker.flowdocs_lifecycle_initialized = False
