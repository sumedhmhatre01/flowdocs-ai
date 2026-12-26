"""
FlowDocs AI - Integration Analysis Routes

Provides session-based access to structured
SAP CPI integration analysis for the dashboard.
"""

from flask import (
    Blueprint,
    current_app,
    jsonify,
    session,
)

from werkzeug.exceptions import HTTPException

from app.services.analysis_storage_service import (
    AnalysisStorageService,
    AnalysisStorageError,
)

from app.services.dashboard_service import (
    DashboardService,
)

from app.services.parsing_service import (
    ParsingService,
)

from app.services.workspace_service import (
    WorkspaceError,
)

# ==========================================
# Blueprint Configuration
# ==========================================


analysis_bp = Blueprint(
    "analysis",
    __name__,
    url_prefix="/api/analysis",
)


# ==========================================
# Session Configuration
# ==========================================


WORKSPACE_SESSION_KEY = "workspace_id"


# ==========================================
# Application Service Access
# ==========================================


def get_analysis_storage_service() -> AnalysisStorageService:
    """Return the registered analysis storage service."""

    return current_app.extensions["analysis_storage_service"]


def get_dashboard_service() -> DashboardService:
    """Return the registered dashboard service."""

    return current_app.extensions["dashboard_service"]


def get_parsing_service() -> ParsingService:
    """Return the registered parsing service."""

    return current_app.extensions["parsing_service"]


# ==========================================
# JSON Response Helpers
# ==========================================


def success_response(
    message: str,
    data=None,
    status_code: int = 200,
):
    """Return a standardized successful response."""

    return (
        jsonify(
            {
                "success": True,
                "message": message,
                "data": data,
            }
        ),
        status_code,
    )


def error_response(
    code: str,
    message: str,
    status_code: int,
):
    """Return a standardized error response."""

    return (
        jsonify(
            {
                "success": False,
                "error": {
                    "code": code,
                    "message": message,
                },
            }
        ),
        status_code,
    )


# ==========================================
# Analysis Retrieval Exception
# ==========================================


class AnalysisAccessError(Exception):
    """Raised when session analysis is unavailable."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int,
    ) -> None:

        super().__init__(message)

        self.code = code

        self.message = message

        self.status_code = status_code


# ==========================================
# Retrieve Current Session Analysis
# ==========================================


def load_current_analysis():
    """
    Retrieve integration analysis associated
    exclusively with the current Flask session.
    """

    workspace_id = session.get(WORKSPACE_SESSION_KEY)

    if not isinstance(workspace_id, str) or not workspace_id:

        raise AnalysisAccessError(
            code="NO_ACTIVE_UPLOAD",
            message=(
                "Please upload an SAP CPI integration "
                "package before accessing the dashboard."
            ),
            status_code=404,
        )

    storage_service = get_analysis_storage_service()

    try:

        flows = storage_service.load_analysis(workspace_id)

    except WorkspaceError as exc:

        raise AnalysisAccessError(
            code="WORKSPACE_UNAVAILABLE",
            message=("Your temporary workspace has expired " "or is unavailable."),
            status_code=410,
        ) from exc

    except AnalysisStorageError as exc:

        current_app.logger.warning(
            "Analysis retrieval failed. Code: %s.",
            exc.code,
        )

        if exc.code == "WORKSPACE_UNAVAILABLE":

            raise AnalysisAccessError(
                code="WORKSPACE_UNAVAILABLE",
                message=(
                    "Your temporary workspace has expired "
                    "or is unavailable. Please upload "
                    "the integration again."
                ),
                status_code=410,
            ) from exc

        if exc.code == "ANALYSIS_NOT_FOUND":

            raise AnalysisAccessError(
                code="ANALYSIS_NOT_FOUND",
                message=(
                    "Integration analysis is unavailable. "
                    "Please upload the integration again."
                ),
                status_code=404,
            ) from exc

        raise AnalysisAccessError(
            code="ANALYSIS_READ_ERROR",
            message=("Unable to retrieve integration analysis."),
            status_code=500,
        ) from exc

    if not flows:

        raise AnalysisAccessError(
            code="EMPTY_ANALYSIS",
            message=("No integration flows are available " "for analysis."),
            status_code=404,
        )

    return flows


# ==========================================
# Integration Flow Lookup
# ==========================================


def find_integration_flow(
    flow_id: str,
):
    """
    Find an integration flow belonging to
    the current session's workspace.
    """

    flows = load_current_analysis()

    for flow in flows:

        if flow.flow_id == flow_id:

            return flow

    raise AnalysisAccessError(
        code="INTEGRATION_FLOW_NOT_FOUND",
        message=("The requested integration flow " "was not found."),
        status_code=404,
    )


# ==========================================
# Complete Dashboard Analysis
# ==========================================


@analysis_bp.get("")
def get_dashboard_analysis():
    """
    Return complete presentation-ready
    integration dashboard data.
    """

    flows = load_current_analysis()

    dashboard_service = get_dashboard_service()

    parsing_service = get_parsing_service()

    dashboard = dashboard_service.build_dashboard(flows)

    dashboard["summary"] = parsing_service.build_summary(flows)

    current_app.logger.info(
        "Dashboard analysis prepared. " "Integration flows: %d.",
        len(flows),
    )

    return success_response(
        message=("Integration analysis retrieved successfully."),
        data=dashboard,
    )


# ==========================================
# Overall Integration Statistics
# ==========================================


@analysis_bp.get("/summary")
def get_analysis_summary():
    """Return aggregate integration statistics."""

    flows = load_current_analysis()

    parsing_service = get_parsing_service()

    summary = parsing_service.build_summary(flows)

    return success_response(
        message=("Integration statistics retrieved successfully."),
        data=summary,
    )


# ==========================================
# Integration Flow List
# ==========================================


@analysis_bp.get("/flows")
def get_integration_flows():
    """
    Return a lightweight list of integration
    flows for dashboard navigation.
    """

    flows = load_current_analysis()

    integration_flows = []

    for flow in flows:

        integration_flows.append(
            {
                "flow_id": flow.flow_id,
                "name": flow.name,
                "file_name": flow.file_name,
                "version": flow.version,
                "process_count": len(flow.processes),
                "adapter_count": len(flow.adapters),
                "component_count": (
                    get_parsing_service().build_summary((flow,))["components"]
                ),
                "resource_count": len(flow.resources),
                "parameter_count": len(flow.parameters),
                "warning_count": len(flow.warnings),
                "has_warnings": bool(flow.warnings),
            }
        )

    return success_response(
        message=("Integration flow list retrieved successfully."),
        data={
            "total": len(integration_flows),
            "flows": integration_flows,
        },
    )


# ==========================================
# Individual Integration Flow
# ==========================================


@analysis_bp.get("/flows/<string:flow_id>")
def get_integration_flow(
    flow_id: str,
):
    """Return an individual integration flow."""

    flow = find_integration_flow(flow_id)

    dashboard_service = get_dashboard_service()

    dashboard = dashboard_service.build_dashboard((flow,))

    integration_flow = dashboard["integration_flows"][0]

    return success_response(
        message=("Integration flow retrieved successfully."),
        data=integration_flow,
    )


# ==========================================
# Execution Graph
# ==========================================


@analysis_bp.get("/flows/<string:flow_id>/graph")
def get_execution_graph(
    flow_id: str,
):
    """
    Return execution graph nodes and edges
    for integration visualization.
    """

    flow = find_integration_flow(flow_id)

    dashboard_service = get_dashboard_service()

    dashboard = dashboard_service.build_dashboard((flow,))

    integration_flow = dashboard["integration_flows"][0]

    return success_response(
        message=("Execution graph retrieved successfully."),
        data={
            "flow_id": flow.flow_id,
            "name": flow.name,
            "execution_graph": integration_flow["execution_graph"],
        },
    )


# ==========================================
# Integration Resources
# ==========================================


@analysis_bp.get("/flows/<string:flow_id>/resources")
def get_integration_resources(
    flow_id: str,
):
    """
    Return supporting resource metadata
    without exposing resource contents.
    """

    flow = find_integration_flow(flow_id)

    dashboard_service = get_dashboard_service()

    dashboard = dashboard_service.build_dashboard((flow,))

    integration_flow = dashboard["integration_flows"][0]

    resources = integration_flow["resources"]

    return success_response(
        message=("Integration resources retrieved successfully."),
        data={
            "flow_id": flow.flow_id,
            "total": len(resources),
            "resources": resources,
        },
    )


# ==========================================
# Externalized Parameters
# ==========================================


@analysis_bp.get("/flows/<string:flow_id>/parameters")
def get_externalized_parameters(
    flow_id: str,
):
    """
    Return externalized parameter metadata.

    Configured values and default values
    are intentionally excluded.
    """

    flow = find_integration_flow(flow_id)

    dashboard_service = get_dashboard_service()

    dashboard = dashboard_service.build_dashboard((flow,))

    integration_flow = dashboard["integration_flows"][0]

    parameters = integration_flow["parameters"]

    return success_response(
        message=("Externalized parameters retrieved successfully."),
        data={
            "flow_id": flow.flow_id,
            "total": len(parameters),
            "parameters": parameters,
        },
    )


# ==========================================
# Integration Analysis Warnings
# ==========================================


@analysis_bp.get("/flows/<string:flow_id>/warnings")
def get_analysis_warnings(
    flow_id: str,
):
    """Return structured analysis warning metadata."""

    flow = find_integration_flow(flow_id)

    dashboard_service = get_dashboard_service()

    dashboard = dashboard_service.build_dashboard((flow,))

    integration_flow = dashboard["integration_flows"][0]

    warnings = integration_flow["warnings"]

    return success_response(
        message=("Integration warnings retrieved successfully."),
        data={
            "flow_id": flow.flow_id,
            "total": len(warnings),
            "has_warnings": bool(warnings),
            "warnings": warnings,
        },
    )


# ==========================================
# Response Security
# ==========================================


@analysis_bp.after_request
def prevent_analysis_caching(response):
    """Prevent caching of integration analysis."""

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Pragma"] = "no-cache"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


# ==========================================
# Analysis Access Error Handler
# ==========================================


@analysis_bp.errorhandler(AnalysisAccessError)
def handle_analysis_access_error(
    error: AnalysisAccessError,
):
    """Handle unavailable integration analysis."""

    return error_response(
        code=error.code,
        message=error.message,
        status_code=error.status_code,
    )


# ==========================================
# Internal Server Error Handler
# ==========================================


@analysis_bp.errorhandler(500)
def handle_internal_analysis_error(error):
    """Handle internal dashboard processing errors."""

    current_app.logger.error("Internal dashboard analysis error.")

    return error_response(
        code="INTERNAL_ANALYSIS_ERROR",
        message=("Unable to retrieve integration analysis."),
        status_code=500,
    )


# ==========================================
# Unexpected Exception Handler
# ==========================================


@analysis_bp.errorhandler(Exception)
def handle_unexpected_analysis_error(error):
    """Prevent exposure of internal exception details."""

    if isinstance(error, HTTPException):

        return error

    current_app.logger.error(
        "Unexpected dashboard analysis error. " "Error type: %s.",
        type(error).__name__,
    )

    return handle_internal_analysis_error(error)
