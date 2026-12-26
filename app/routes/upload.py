"""
FlowDocs AI - Upload Routes

Handles SAP CPI ZIP uploads, automatic integration
analysis, temporary analysis storage, upload status,
session association and workspace deletion.
"""

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request,
    session,
)

from flask_wtf.csrf import CSRFError

from werkzeug.exceptions import HTTPException

from app.extensions import limiter

from app.services.upload_service import (
    UploadService,
    UploadServiceError,
    UploadErrorCode,
)

from app.services.workspace_service import (
    WorkspaceService,
    WorkspaceError,
)

from app.services.parsing_service import (
    ParsingService,
    ParsingServiceError,
)

from app.services.analysis_storage_service import (
    AnalysisStorageService,
    AnalysisStorageError,
)

# ==========================================
# Blueprint Configuration
# ==========================================


upload_bp = Blueprint(
    "upload",
    __name__,
    url_prefix="/api",
)


# ==========================================
# Session Keys
# ==========================================


WORKSPACE_SESSION_KEY = "workspace_id"

UPLOAD_SUMMARY_SESSION_KEY = "upload_summary"


# ==========================================
# Application Service Access
# ==========================================


def get_upload_service() -> UploadService:
    """Return the registered upload service."""

    return current_app.extensions["upload_service"]


def get_workspace_service() -> WorkspaceService:
    """Return the registered workspace service."""

    return current_app.extensions["workspace_service"]


def get_parsing_service() -> ParsingService:
    """Return the registered integration parsing service."""

    return current_app.extensions["parsing_service"]


def get_analysis_storage_service() -> AnalysisStorageService:
    """Return the registered analysis storage service."""

    return current_app.extensions["analysis_storage_service"]


# ==========================================
# Rate Limit Configuration
# ==========================================


def get_upload_rate_limit() -> str:
    """Return the configured hourly upload limit."""

    limit = current_app.config["UPLOAD_REQUESTS_PER_HOUR"]

    return f"{limit} per hour"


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
# Session Management Helpers
# ==========================================


def clear_upload_session() -> None:
    """Remove upload-related session information."""

    session.pop(
        WORKSPACE_SESSION_KEY,
        None,
    )

    session.pop(
        UPLOAD_SUMMARY_SESSION_KEY,
        None,
    )


def cleanup_workspace(
    workspace_id: str,
) -> None:
    """
    Attempt temporary workspace cleanup
    without exposing internal details.
    """

    if not workspace_id:

        return

    try:

        get_workspace_service().delete_workspace(workspace_id)

    except WorkspaceError:

        current_app.logger.warning("Unable to clean up temporary workspace.")

    except Exception as exc:

        current_app.logger.error(
            "Unexpected workspace cleanup failure. " "Error type: %s.",
            type(exc).__name__,
        )


# ==========================================
# Upload Error Mapping
# ==========================================


def handle_upload_error(
    error: UploadServiceError,
):
    """Convert upload service errors into HTTP responses."""

    status_mapping = {
        UploadErrorCode.INVALID_FILE: 400,
        UploadErrorCode.INVALID_ARCHIVE: 400,
        UploadErrorCode.EXPORT_DETECTION_ERROR: 422,
        UploadErrorCode.ARTIFACT_VALIDATION_ERROR: 422,
        UploadErrorCode.EXTRACTION_ERROR: 422,
        UploadErrorCode.NESTED_EXTRACTION_ERROR: 422,
        UploadErrorCode.WORKSPACE_ERROR: 500,
        UploadErrorCode.STORAGE_ERROR: 500,
        UploadErrorCode.INTERNAL_ERROR: 500,
    }

    status_code = status_mapping.get(
        error.error_code,
        500,
    )

    current_app.logger.warning(
        "Upload processing failed. Code: %s.",
        error.error_code.value,
    )

    if status_code >= 500:

        return error_response(
            code=error.error_code.value,
            message=("Unable to complete upload processing."),
            status_code=status_code,
        )

    return error_response(
        code=error.error_code.value,
        message=error.message,
        status_code=status_code,
    )


# ==========================================
# Integration Parsing Error Mapping
# ==========================================


def handle_parsing_error(
    error: ParsingServiceError,
):
    """
    Convert integration parsing errors
    into standardized HTTP responses.
    """

    current_app.logger.warning(
        "Integration analysis failed. Code: %s.",
        error.code,
    )

    # ======================================
    # Workspace Availability Errors
    # ======================================

    workspace_error_codes = {
        "WORKSPACE_UNAVAILABLE",
        "WORKSPACE_EXPIRED",
    }

    if error.code in workspace_error_codes:

        return error_response(
            code="WORKSPACE_UNAVAILABLE",
            message=(
                "The temporary workspace is unavailable. "
                "Please upload the integration again."
            ),
            status_code=409,
        )

    # ======================================
    # Integration Parsing Errors
    # ======================================

    parsing_error_messages = {
        "BPMN_PARSING_ERROR": (
            "Unable to interpret the integration " "process definition."
        ),
        "COMPONENT_PARSING_ERROR": ("Unable to identify integration components."),
        "RESOURCE_PARSING_ERROR": ("Unable to analyze integration resources."),
        "GRAPH_BUILDING_ERROR": (
            "Unable to construct integration " "execution relationships."
        ),
        "NO_INTEGRATION_FLOWS": ("No supported integration flows were found."),
        "FLOW_LIMIT_EXCEEDED": (
            "The number of integration flows " "exceeds the supported limit."
        ),
        "ANALYSIS_LIMIT_EXCEEDED": (
            "The integration analysis exceeds " "the supported processing limits."
        ),
        "DUPLICATE_FLOW_ID": (
            "Duplicate integration flow identifiers " "were detected."
        ),
    }

    if error.code in parsing_error_messages:

        return error_response(
            code=error.code,
            message=parsing_error_messages[error.code],
            status_code=422,
        )

    # ======================================
    # Internal Parsing Errors
    # ======================================

    current_app.logger.error(
        "Internal integration parsing error. Code: %s.",
        error.code,
    )

    return error_response(
        code="INTERNAL_PARSING_ERROR",
        message=("Unable to complete integration analysis."),
        status_code=500,
    )


# ==========================================
# Analysis Storage Error Mapping
# ==========================================


def handle_analysis_storage_error(
    error: AnalysisStorageError,
):
    """
    Convert temporary analysis storage errors
    into standardized HTTP responses.
    """

    current_app.logger.error(
        "Integration analysis storage failed. " "Code: %s.",
        error.code,
    )

    # ======================================
    # Analysis Size Limits
    # ======================================

    if error.code in {
        "ANALYSIS_SIZE_LIMIT",
        "ANALYSIS_FLOW_LIMIT",
    }:

        return error_response(
            code=error.code,
            message=(
                "The generated integration analysis "
                "exceeds the supported storage limits."
            ),
            status_code=422,
        )

    # ======================================
    # Workspace Availability
    # ======================================

    if error.code == "WORKSPACE_UNAVAILABLE":

        return error_response(
            code="WORKSPACE_UNAVAILABLE",
            message=(
                "The temporary workspace is unavailable. "
                "Please upload the integration again."
            ),
            status_code=409,
        )

    # ======================================
    # Internal Storage Errors
    # ======================================

    return error_response(
        code="ANALYSIS_STORAGE_ERROR",
        message=("Unable to prepare the temporary " "integration analysis."),
        status_code=500,
    )


# ==========================================
# Upload SAP CPI ZIP
# ==========================================


@upload_bp.post("/upload")
@limiter.limit(get_upload_rate_limit)
def upload_file():
    """
    Upload, validate and analyze an SAP CPI export.

    Processing stages:

    1. Validate HTTP upload request.
    2. Validate and extract the ZIP archive.
    3. Parse integration artifacts.
    4. Build execution graphs.
    5. Store structured integration analysis.
    6. Prepare public analysis statistics.
    7. Associate the workspace with the session.
    8. Clean up the previous workspace.
    """

    # ======================================
    # Step 1 - Content Type Validation
    # ======================================

    if request.mimetype != "multipart/form-data":

        return error_response(
            code="INVALID_CONTENT_TYPE",
            message=("A multipart file upload is required."),
            status_code=415,
        )

    # ======================================
    # Step 2 - Uploaded File Validation
    # ======================================

    uploaded_files = list(request.files.items(multi=True))

    if not uploaded_files:

        return error_response(
            code="FILE_REQUIRED",
            message=("Please select an SAP CPI ZIP file."),
            status_code=400,
        )

    if len(uploaded_files) != 1:

        return error_response(
            code="MULTIPLE_FILES_NOT_ALLOWED",
            message=("Only one ZIP file can be uploaded " "at a time."),
            status_code=400,
        )

    field_name, uploaded_file = uploaded_files[0]

    if field_name != "file":

        return error_response(
            code="INVALID_FILE_FIELD",
            message=("The upload field must be named file."),
            status_code=400,
        )

    if not uploaded_file.filename:

        return error_response(
            code="FILE_REQUIRED",
            message=("Please select an SAP CPI ZIP file."),
            status_code=400,
        )

    # ======================================
    # Step 3 - Preserve Existing Upload
    # ======================================

    previous_workspace_id = session.get(WORKSPACE_SESSION_KEY)

    previous_summary = session.get(UPLOAD_SUMMARY_SESSION_KEY)

    upload_service = get_upload_service()

    # ======================================
    # Step 4 - Secure Upload and Validation
    # ======================================

    try:

        result = upload_service.process_upload(uploaded_file)

        current_app.logger.info("Upload validation completed successfully.")

    except UploadServiceError as error:

        return handle_upload_error(error)

    # ======================================
    # Step 5 - Automatic Integration Analysis
    # ======================================

    try:

        workspace_service = get_workspace_service()

        parsing_service = get_parsing_service()

        analysis_storage_service = get_analysis_storage_service()

        current_app.logger.info("Automatic integration analysis started.")

        # Keep the workspace protected during
        # parsing and analysis storage.

        with workspace_service.workspace_operation(result.workspace_id):

            # ==================================
            # Step 6 - Parse Integration Flows
            # ==================================

            parsed_flows = parsing_service.parse_upload(result)

            current_app.logger.info(
                "Integration parsing completed. " "Total integration flows: %d.",
                len(parsed_flows),
            )

            # ==================================
            # Step 7 - Generate Analysis Summary
            # ==================================

            analysis_summary = parsing_service.build_summary(parsed_flows)

            current_app.logger.info("Integration analysis summary generated.")

            # ==================================
            # Step 8 - Store Structured Analysis
            # ==================================

            analysis_storage_service.save_analysis(
                workspace_id=result.workspace_id,
                flows=parsed_flows,
            )

            current_app.logger.info(
                "Temporary integration analysis " "stored successfully."
            )

            # ==================================
            # Step 9 - Verify Analysis Availability
            # ==================================

            if not analysis_storage_service.has_analysis(result.workspace_id):

                raise AnalysisStorageError(
                    "Stored analysis is unavailable.",
                    code="ANALYSIS_NOT_FOUND",
                )

            # ==================================
            # Step 10 - Prepare Public Summary
            # ==================================

            upload_summary = result.to_public_summary()

            summary = dict(upload_summary)

            summary["analysis"] = analysis_summary

            summary["analysis_available"] = True

            # Only public metadata and statistics
            # are included in the HTTP response.
            #
            # Raw SAP properties, script contents,
            # parameter values and internal paths
            # are not added to this response.

            response = success_response(
                message=(
                    "SAP CPI integration package uploaded, "
                    "validated and analyzed successfully."
                ),
                data=summary,
                status_code=201,
            )

            # ==================================
            # Step 11 - Final Expiration Check
            # ==================================

            workspace_service.get_workspace(result.workspace_id)

        # ======================================
        # Step 12 - Associate New Upload Session
        # ======================================

        session[WORKSPACE_SESSION_KEY] = result.workspace_id

        session[UPLOAD_SUMMARY_SESSION_KEY] = summary

    # ======================================
    # Integration Parsing Failure
    # ======================================

    except ParsingServiceError as error:

        cleanup_workspace(result.workspace_id)

        return handle_parsing_error(error)

    # ======================================
    # Analysis Storage Failure
    # ======================================

    except AnalysisStorageError as error:

        cleanup_workspace(result.workspace_id)

        return handle_analysis_storage_error(error)

    # ======================================
    # Workspace Failure
    # ======================================

    except WorkspaceError:

        cleanup_workspace(result.workspace_id)

        current_app.logger.warning(
            "Temporary workspace became unavailable " "during integration analysis."
        )

        return error_response(
            code="WORKSPACE_UNAVAILABLE",
            message=(
                "The temporary workspace is unavailable. "
                "Please upload the integration again."
            ),
            status_code=409,
        )

    # ======================================
    # Unexpected Processing Failure
    # ======================================

    except Exception as exc:

        # Restore previous session association
        # if an unexpected failure occurs while
        # preparing the new session.

        if previous_workspace_id:

            session[WORKSPACE_SESSION_KEY] = previous_workspace_id

            if isinstance(previous_summary, dict):

                session[UPLOAD_SUMMARY_SESSION_KEY] = previous_summary

            else:

                session.pop(
                    UPLOAD_SUMMARY_SESSION_KEY,
                    None,
                )

        else:

            clear_upload_session()

        cleanup_workspace(result.workspace_id)

        current_app.logger.error(
            "Unexpected integration processing failure. " "Error type: %s.",
            type(exc).__name__,
        )

        return error_response(
            code="INTERNAL_ERROR",
            message=("Unable to complete integration processing."),
            status_code=500,
        )

    # ======================================
    # Step 13 - Previous Workspace Cleanup
    # ======================================

    # Delete the previous workspace only after
    # successful processing of the new upload.

    if previous_workspace_id and previous_workspace_id != result.workspace_id:

        cleanup_workspace(previous_workspace_id)

    # ======================================
    # Step 14 - Upload Processing Complete
    # ======================================

    current_app.logger.info(
        "Integration upload and analysis completed " "successfully."
    )

    current_app.logger.info("Upload associated with current session.")

    return response


# ==========================================
# Retrieve Current Upload Status
# ==========================================


@upload_bp.get("/upload/status")
def upload_status():
    """
    Return the current active upload summary
    and temporary analysis availability.
    """

    workspace_id = session.get(WORKSPACE_SESSION_KEY)

    summary = session.get(UPLOAD_SUMMARY_SESSION_KEY)

    # ======================================
    # Validate Session Association
    # ======================================

    if not workspace_id or not isinstance(summary, dict):

        clear_upload_session()

        return success_response(
            message="No active upload.",
            data={
                "has_upload": False,
            },
        )

    workspace_service = get_workspace_service()

    analysis_storage_service = get_analysis_storage_service()

    # ======================================
    # Validate Temporary Workspace
    # ======================================

    try:

        with workspace_service.workspace_operation(workspace_id):

            analysis_available = analysis_storage_service.has_analysis(workspace_id)

    except WorkspaceError:

        clear_upload_session()

        return success_response(
            message="Upload expired or is unavailable.",
            data={
                "has_upload": False,
            },
        )

    # ======================================
    # Prepare Current Upload Summary
    # ======================================

    current_summary = dict(summary)

    current_summary["analysis_available"] = analysis_available

    if not analysis_available:

        current_summary.pop(
            "analysis",
            None,
        )

    return success_response(
        message="Active upload found.",
        data={
            "has_upload": True,
            "summary": current_summary,
        },
    )


# ==========================================
# Delete Current Upload
# ==========================================


@upload_bp.delete("/upload")
def delete_upload():
    """
    Delete the current session's upload,
    extracted artifacts, temporary analysis
    and generated documentation.
    """

    workspace_id = session.get(WORKSPACE_SESSION_KEY)

    # ======================================
    # No Active Upload
    # ======================================

    if not workspace_id:

        clear_upload_session()

        return success_response(
            message="No active upload.",
            data={
                "has_upload": False,
            },
        )

    workspace_service = get_workspace_service()

    # ======================================
    # Delete Complete Temporary Workspace
    # ======================================

    try:

        workspace_service.delete_workspace(workspace_id)

    except WorkspaceError:

        current_app.logger.error("Unable to delete upload workspace.")

        return error_response(
            code="WORKSPACE_DELETE_ERROR",
            message=("Unable to remove the uploaded file."),
            status_code=500,
        )

    # ======================================
    # Clear Current Upload Session
    # ======================================

    clear_upload_session()

    current_app.logger.info(
        "Current upload workspace and temporary " "analysis removed."
    )

    return success_response(
        message="Uploaded file removed successfully.",
        data={
            "has_upload": False,
        },
    )


# ==========================================
# Upload Response Security
# ==========================================


@upload_bp.after_request
def prevent_upload_response_caching(response):
    """
    Prevent caching of upload-related responses.
    """

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Pragma"] = "no-cache"

    return response


# ==========================================
# Blueprint Error Handlers
# ==========================================


@upload_bp.errorhandler(CSRFError)
def handle_csrf_error(error):
    """Handle invalid or expired CSRF tokens."""

    return error_response(
        code="CSRF_ERROR",
        message=(
            "Your security token is invalid or expired. "
            "Please refresh the page and try again."
        ),
        status_code=400,
    )


@upload_bp.errorhandler(400)
def handle_bad_request(error):
    """Handle malformed upload requests."""

    return error_response(
        code="BAD_REQUEST",
        message=("The upload request is invalid."),
        status_code=400,
    )


@upload_bp.errorhandler(413)
def handle_large_upload(error):
    """Handle requests exceeding the upload limit."""

    maximum_size = current_app.config["MAX_UPLOAD_SIZE_MB"]

    return error_response(
        code="FILE_TOO_LARGE",
        message=(f"The maximum allowed ZIP file size " f"is {maximum_size} MB."),
        status_code=413,
    )


@upload_bp.errorhandler(429)
def handle_rate_limit(error):
    """
    Handle excessive upload requests while
    preserving rate-limit response headers.
    """

    response = error.get_response()

    response.set_data(
        current_app.json.dumps(
            {
                "success": False,
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": ("Upload limit reached. " "Please try again later."),
                },
            }
        )
    )

    response.content_type = "application/json"

    return response


@upload_bp.errorhandler(500)
def handle_internal_error(error):
    """Handle internal upload errors."""

    current_app.logger.error("Internal upload error.")

    return error_response(
        code="INTERNAL_ERROR",
        message=("Unable to process your upload."),
        status_code=500,
    )


@upload_bp.errorhandler(Exception)
def handle_unexpected_error(error):
    """
    Prevent unexpected application exceptions
    from exposing internal implementation details.
    """

    # Preserve standard HTTP exceptions.

    if isinstance(error, HTTPException):

        return error

    current_app.logger.error(
        "Unexpected upload route error. " "Error type: %s.",
        type(error).__name__,
    )

    return handle_internal_error(error)
