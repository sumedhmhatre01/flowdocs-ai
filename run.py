"""
FlowDocs AI - Application Entry Point

Manages development server startup,
workspace recovery, automatic cleanup
and graceful application shutdown.
"""

from werkzeug.serving import (
    is_running_from_reloader,
)

from app import create_app

from app.services.cleanup_service import (
    WorkspaceCleanupService,
)

from app.services.workspace_service import (
    WorkspaceService,
    WorkspaceError,
)

app = create_app()


# ==========================================
# Serving Process Detection
# ==========================================


def is_serving_process() -> bool:

    if app.testing:

        return False

    if app.debug:

        return is_running_from_reloader()

    return True


# ==========================================
# Automatic Cleanup Configuration
# ==========================================


def should_start_cleanup_service() -> bool:

    return is_serving_process() and app.config["WORKSPACE_CLEANUP_ENABLED"]


# ==========================================
# Startup Workspace Recovery
# ==========================================


def recover_startup_workspaces() -> None:

    workspace_service: WorkspaceService = app.extensions["workspace_service"]

    app.logger.info("Starting orphaned workspace recovery.")

    try:

        removed_count = workspace_service.recover_orphaned_workspaces()

        app.logger.info(
            "Startup workspace recovery completed. " "Removed: %d.",
            removed_count,
        )

    except WorkspaceError:

        app.logger.warning("Startup workspace recovery unavailable.")


# ==========================================
# Application Shutdown
# ==========================================


def shutdown_application_services() -> None:

    cleanup_service: WorkspaceCleanupService = app.extensions["cleanup_service"]

    workspace_service: WorkspaceService = app.extensions["workspace_service"]

    app.logger.info("FlowDocs AI application shutdown initiated.")

    workspace_service.begin_shutdown()

    try:

        if cleanup_service.is_running():

            app.logger.info("Stopping background workspace cleanup.")

            stopped = cleanup_service.stop()

            if stopped:

                app.logger.info(
                    "Background workspace cleanup " "shutdown completed successfully."
                )

            else:

                app.logger.warning(
                    "Background worker shutdown " "could not be confirmed."
                )

    except Exception as exc:

        app.logger.error(
            "Background worker shutdown failed. " "Error type: %s",
            type(exc).__name__,
        )

    if cleanup_service.is_running():

        app.logger.warning(
            "Workspace shutdown cleanup skipped " "because the worker is still running."
        )

        return

    try:

        result = workspace_service.cleanup_shutdown_workspaces()

        if result["failed"] == 0 and result["remaining"] == 0:

            app.logger.info(
                "All registered temporary workspaces " "were cleaned up successfully."
            )

        else:

            app.logger.warning(
                "Shutdown cleanup completed. "
                "Skipped: %d, Failed: %d, Remaining: %d.",
                result["skipped"],
                result["failed"],
                result["remaining"],
            )

    except Exception as exc:

        app.logger.error(
            "Shutdown workspace cleanup failed. " "Error type: %s",
            type(exc).__name__,
        )

    app.logger.info("FlowDocs AI application shutdown completed.")


# ==========================================
# Development Server
# ==========================================


def run_development_server() -> None:

    cleanup_service: WorkspaceCleanupService = app.extensions["cleanup_service"]

    serving_process = is_serving_process()

    try:

        if serving_process:

            recover_startup_workspaces()

        if should_start_cleanup_service():

            app.logger.info("Initializing automatic workspace cleanup.")

            if cleanup_service.start():

                app.logger.info(
                    "Background workspace cleanup " "initialized successfully."
                )

        app.run(
            host="127.0.0.1",
            port=5000,
            debug=app.debug,
            use_reloader=app.debug,
        )

    finally:

        if serving_process:

            shutdown_application_services()


# ==========================================
# Application Entry Point
# ==========================================


if __name__ == "__main__":

    run_development_server()
