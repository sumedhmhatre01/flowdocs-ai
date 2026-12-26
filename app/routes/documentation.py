"""
FlowDocs AI - Documentation Routes

Provides session-based documentation generation,
retrieval, availability and secure document
download APIs.

Supported export formats:
- PDF
- DOCX
"""

from io import BytesIO
from threading import RLock

from flask import (
    Blueprint,
    current_app,
    jsonify,
    request,
    send_file,
    session,
)

from flask_wtf.csrf import CSRFError

from werkzeug.exceptions import HTTPException

from app.extensions import limiter

from app.services.analysis_storage_service import (
    AnalysisStorageError,
)

from app.services.documentation_storage_service import (
    DocumentationStorageError,
    StoredDocumentation,
)

from app.services.documentation_pdf_service import (
    DocumentationPDFService,
    DocumentationPDFError,
)

from app.services.documentation_docx_service import (
    DocumentationDOCXService,
    DocumentationDOCXError,
)

from app.services.gemini_service import (
    GeminiServiceError,
)

from app.services.workspace_service import (
    WorkspaceError,
)

# ==========================================
# Blueprint Configuration
# ==========================================


documentation_bp = Blueprint(
    "documentation",
    __name__,
    url_prefix="/api/documentation",
)


# ==========================================
# Session Configuration
# ==========================================


WORKSPACE_SESSION_KEY = "workspace_id"


# ==========================================
# Download Configuration
# ==========================================


DOCUMENTATION_DOWNLOAD_LIMIT = "10 per minute"

PDF_FILENAME = "FlowDocs_AI_Technical_Documentation.pdf"

DOCX_FILENAME = "FlowDocs_AI_Technical_Documentation.docx"

PDF_MIMETYPE = "application/pdf"

DOCX_MIMETYPE = (
    "application/vnd.openxmlformats-officedocument." "wordprocessingml.document"
)


# ==========================================
# Generation Protection
# ==========================================


_generation_lock = RLock()

_active_generations: set[str] = set()


# ==========================================
# Response Helpers
# ==========================================


def success_response(
    message: str,
    data=None,
    status_code: int = 200,
):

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
# Documentation Access Exception
# ==========================================


class DocumentationAccessError(Exception):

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
# Current Session Workspace
# ==========================================


def get_current_workspace_id() -> str:

    workspace_id = session.get(WORKSPACE_SESSION_KEY)

    if (
        not isinstance(
            workspace_id,
            str,
        )
        or not workspace_id
    ):

        raise DocumentationAccessError(
            code="NO_ACTIVE_UPLOAD",
            message=("Please upload an SAP CPI " "integration package first."),
            status_code=404,
        )

    return workspace_id


# ==========================================
# Application Service Access
# ==========================================


def get_workspace_service():

    return current_app.extensions["workspace_service"]


def get_analysis_storage_service():

    return current_app.extensions["analysis_storage_service"]


def get_documentation_storage_service():

    return current_app.extensions["documentation_storage_service"]


def get_gemini_service():

    return current_app.extensions["gemini_service"]


# ==========================================
# Documentation Source Validation
# ==========================================


def validate_documentation_source(
    stored: StoredDocumentation,
    flows,
) -> dict:
    """
    Ensure stored documentation belongs to
    the current integration analysis.

    Validate original integration flow references
    before previewing or exporting documentation.
    """

    source_flows = {flow.flow_id: flow for flow in flows}

    mapped_flow_ids = []

    for flow_documentation in stored.documentation.integration_flows:

        alias = flow_documentation.flow_id

        mapping = stored.private_alias_mapping.get(
            alias,
            {},
        )

        original_id = mapping.get("original_flow_id")

        if original_id not in source_flows:

            raise DocumentationAccessError(
                code="DOCUMENTATION_SOURCE_MISMATCH",
                message=(
                    "The generated documentation "
                    "no longer matches the current "
                    "integration analysis."
                ),
                status_code=409,
            )

        mapped_flow_ids.append(original_id)

    if len(mapped_flow_ids) != len(source_flows) or set(mapped_flow_ids) != set(
        source_flows
    ):

        raise DocumentationAccessError(
            code="DOCUMENTATION_SOURCE_MISMATCH",
            message=(
                "The generated documentation does "
                "not match all current integration flows."
            ),
            status_code=409,
        )

    return source_flows


# ==========================================
# Safe Documentation Presentation
# ==========================================


def build_public_documentation(
    stored: StoredDocumentation,
    flows,
) -> dict:
    """
    Prepare validated documentation for the frontend.

    Never return private identifier mappings.
    """

    source_flows = validate_documentation_source(
        stored,
        flows,
    )

    documentation = stored.documentation.model_dump(mode="json")

    for flow_documentation in documentation["integration_flows"]:

        alias = flow_documentation["flow_id"]

        mapping = stored.private_alias_mapping[alias]

        original_id = mapping["original_flow_id"]

        original_flow = source_flows[original_id]

        flow_documentation["source_flow_id"] = original_flow.flow_id

        flow_documentation["display_name"] = (
            original_flow.name or original_flow.file_name
        )

        flow_documentation["version"] = original_flow.version

    return {
        "generated_at": stored.generated_at.isoformat(),
        "flow_count": len(stored.documentation.integration_flows),
        "documentation": documentation,
    }


# ==========================================
# Generation Request Protection
# ==========================================


def acquire_generation(
    workspace_id: str,
) -> bool:

    with _generation_lock:

        if workspace_id in _active_generations:

            return False

        _active_generations.add(workspace_id)

        return True


def release_generation(
    workspace_id: str,
) -> None:

    with _generation_lock:

        _active_generations.discard(workspace_id)


def is_generation_active(
    workspace_id: str,
) -> bool:

    with _generation_lock:

        return workspace_id in _active_generations


# ==========================================
# Gemini Rate Limit
# ==========================================


def get_generation_rate_limit() -> str:

    maximum_requests = current_app.config["GEMINI_REQUESTS_PER_HOUR"]

    return f"{maximum_requests} per hour"


def get_generation_rate_limit_key() -> str:
    """Use one application-wide generation limit."""

    return "flowdocs-ai-gemini-generation"


# ==========================================
# Secure Download Response
# ==========================================


def build_download_response(
    content: bytes,
    filename: str,
    mimetype: str,
):
    """
    Prepare an in-memory document download.

    Generated export files are not permanently
    stored on the server by this route.
    """

    if (
        not isinstance(
            content,
            bytes,
        )
        or not content
    ):

        raise DocumentationAccessError(
            code="INVALID_EXPORT_CONTENT",
            message=("The generated document " "is empty or invalid."),
            status_code=500,
        )

    document_buffer = BytesIO(content)

    document_buffer.seek(0)

    response = send_file(
        document_buffer,
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename,
        conditional=False,
        etag=False,
        max_age=0,
    )

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Pragma"] = "no-cache"

    response.headers["Expires"] = "0"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


# ==========================================
# Documentation Availability
# ==========================================


@documentation_bp.get("/status")
def documentation_status():
    """Return documentation generation availability."""

    workspace_id = session.get(WORKSPACE_SESSION_KEY)

    gemini_enabled = bool(get_gemini_service().enabled)

    if (
        not isinstance(
            workspace_id,
            str,
        )
        or not workspace_id
    ):

        return success_response(
            "No active integration workspace.",
            data={
                "has_upload": False,
                "analysis_available": False,
                "documentation_available": False,
                "generating": False,
                "gemini_enabled": gemini_enabled,
            },
        )

    if is_generation_active(workspace_id):

        return success_response(
            "Documentation generation in progress.",
            data={
                "has_upload": True,
                "analysis_available": True,
                "documentation_available": False,
                "generating": True,
                "gemini_enabled": gemini_enabled,
            },
        )

    analysis_available = get_analysis_storage_service().has_analysis(workspace_id)

    documentation_available = (
        analysis_available
        and get_documentation_storage_service().has_documentation(workspace_id)
    )

    return success_response(
        "Documentation status retrieved successfully.",
        data={
            "has_upload": analysis_available,
            "analysis_available": analysis_available,
            "documentation_available": (documentation_available),
            "generating": False,
            "gemini_enabled": gemini_enabled,
        },
    )


# ==========================================
# Generate Technical Documentation
# ==========================================


@documentation_bp.post("/generate")
@limiter.limit(
    get_generation_rate_limit,
    key_func=get_generation_rate_limit_key,
)
def generate_documentation():
    """Generate documentation using sanitized integration data."""

    workspace_id = get_current_workspace_id()

    # ======================================
    # Request Validation
    # ======================================

    if not request.is_json:

        return error_response(
            code="INVALID_CONTENT_TYPE",
            message="A JSON request is required.",
            status_code=415,
        )

    if request.content_length is not None and request.content_length > 1024:

        return error_response(
            code="INVALID_GENERATION_REQUEST",
            message=("The generation request " "is too large."),
            status_code=413,
        )

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict) or set(payload) != {"consent"}:

        return error_response(
            code="INVALID_GENERATION_REQUEST",
            message=("Invalid documentation " "generation request."),
            status_code=400,
        )

    # ======================================
    # AI Consent Validation
    # ======================================

    if payload["consent"] is not True:

        return error_response(
            code="AI_CONSENT_REQUIRED",
            message=(
                "Your consent is required before "
                "sanitized integration information "
                "is sent to Gemini."
            ),
            status_code=400,
        )

    # ======================================
    # Concurrent Generation Protection
    # ======================================

    if not acquire_generation(workspace_id):

        return error_response(
            code="GENERATION_IN_PROGRESS",
            message=("Documentation generation " "is already in progress."),
            status_code=409,
        )

    try:

        workspace_service = get_workspace_service()

        # Protect the workspace throughout
        # documentation generation.

        with workspace_service.workspace_operation(workspace_id):

            # ==================================
            # Load Integration Analysis
            # ==================================

            flows = get_analysis_storage_service().load_analysis(workspace_id)

            storage_service = get_documentation_storage_service()

            # ==================================
            # Reuse Previously Generated
            # Documentation
            # ==================================

            try:

                stored = storage_service.load_documentation(workspace_id)

            except DocumentationStorageError as exc:

                if exc.code != ("DOCUMENTATION_NOT_FOUND"):

                    raise

            else:

                return success_response(
                    ("Previously generated " "documentation retrieved."),
                    data=build_public_documentation(
                        stored,
                        flows,
                    ),
                )

            # ==================================
            # Validate Gemini Availability
            # ==================================

            gemini_service = get_gemini_service()

            if not gemini_service.enabled:

                return error_response(
                    code="GEMINI_DISABLED",
                    message=("AI documentation generation " "is currently disabled."),
                    status_code=503,
                )

            # ==================================
            # Generate Validated Documentation
            # ==================================

            result = gemini_service.generate_documentation(
                flows,
                consent=True,
            )

            # ==================================
            # Store Generated Documentation
            # ==================================

            stored = storage_service.save_documentation(
                workspace_id,
                result,
            )

            current_app.logger.info(
                "Technical documentation " "generated successfully."
            )

            return success_response(
                ("Technical documentation " "generated successfully."),
                data=build_public_documentation(
                    stored,
                    flows,
                ),
                status_code=201,
            )

    finally:

        release_generation(workspace_id)


# ==========================================
# Retrieve Generated Documentation
# ==========================================


@documentation_bp.get("")
def get_documentation():
    """Retrieve documentation belonging to the current session."""

    workspace_id = get_current_workspace_id()

    if is_generation_active(workspace_id):

        return error_response(
            code="GENERATION_IN_PROGRESS",
            message=("Documentation generation " "is still in progress."),
            status_code=409,
        )

    workspace_service = get_workspace_service()

    with workspace_service.workspace_operation(workspace_id):

        flows = get_analysis_storage_service().load_analysis(workspace_id)

        stored = get_documentation_storage_service().load_documentation(workspace_id)

        return success_response(
            ("Technical documentation " "retrieved successfully."),
            data=build_public_documentation(
                stored,
                flows,
            ),
        )


# ==========================================
# Download Technical Documentation PDF
# ==========================================


@documentation_bp.get("/download/pdf")
@limiter.limit(DOCUMENTATION_DOWNLOAD_LIMIT)
def download_documentation_pdf():
    """Generate and download the current documentation PDF."""

    workspace_id = get_current_workspace_id()

    # ======================================
    # Generation Status Validation
    # ======================================

    if is_generation_active(workspace_id):

        return error_response(
            code="GENERATION_IN_PROGRESS",
            message=("Technical documentation generation " "is still in progress."),
            status_code=409,
        )

    # ======================================
    # Retrieve Session-Based Documentation
    # ======================================

    workspace_service = get_workspace_service()

    try:

        with workspace_service.workspace_operation(workspace_id):

            # ==================================
            # Load Integration Analysis
            # ==================================

            flows = get_analysis_storage_service().load_analysis(workspace_id)

            # ==================================
            # Load Stored Documentation
            # ==================================

            stored = get_documentation_storage_service().load_documentation(
                workspace_id
            )

            # ==================================
            # Validate Documentation Source
            # ==================================

            validate_documentation_source(
                stored,
                flows,
            )

            # ==================================
            # Generate PDF
            # ==================================

            pdf_service = DocumentationPDFService()

            pdf_content = pdf_service.generate(
                stored=stored,
                flows=flows,
            )

    except DocumentationPDFError:

        current_app.logger.error("Technical documentation PDF " "generation failed.")

        return error_response(
            code="PDF_GENERATION_FAILED",
            message=("Unable to generate technical " "documentation PDF."),
            status_code=500,
        )

    # ======================================
    # Prepare Secure PDF Download
    # ======================================

    response = build_download_response(
        content=pdf_content,
        filename=PDF_FILENAME,
        mimetype=PDF_MIMETYPE,
    )

    current_app.logger.info(
        "Technical documentation PDF " "download prepared successfully."
    )

    return response


# ==========================================
# Download Integration Documentation DOCX
# ==========================================


@documentation_bp.get("/download/docx")
@limiter.limit(DOCUMENTATION_DOWNLOAD_LIMIT)
def download_documentation_docx():
    """Generate and download the current documentation DOCX."""

    workspace_id = get_current_workspace_id()

    # ======================================
    # Generation Status Validation
    # ======================================

    if is_generation_active(workspace_id):

        return error_response(
            code="GENERATION_IN_PROGRESS",
            message=("Integration documentation generation " "is still in progress."),
            status_code=409,
        )

    # ======================================
    # Retrieve Session-Based Documentation
    # ======================================

    workspace_service = get_workspace_service()

    try:

        with workspace_service.workspace_operation(workspace_id):

            # ==================================
            # Load Integration Analysis
            # ==================================

            flows = get_analysis_storage_service().load_analysis(workspace_id)

            # ==================================
            # Load Stored Documentation
            # ==================================

            stored = get_documentation_storage_service().load_documentation(
                workspace_id
            )

            # ==================================
            # Validate Documentation Source
            # ==================================

            validate_documentation_source(
                stored,
                flows,
            )

            # ==================================
            # Generate Combined DOCX
            # ==================================

            docx_service = DocumentationDOCXService()

            docx_content = docx_service.generate(
                stored=stored,
                flows=flows,
            )

    except DocumentationDOCXError:

        current_app.logger.error("Integration documentation DOCX " "generation failed.")

        return error_response(
            code="DOCX_GENERATION_FAILED",
            message=("Unable to generate integration " "documentation DOCX."),
            status_code=500,
        )

    # ======================================
    # Prepare Secure DOCX Download
    # ======================================

    response = build_download_response(
        content=docx_content,
        filename=DOCX_FILENAME,
        mimetype=DOCX_MIMETYPE,
    )

    current_app.logger.info(
        "Integration documentation DOCX " "download prepared successfully."
    )

    return response


# ==========================================
# Response Security
# ==========================================


@documentation_bp.after_request
def prevent_documentation_caching(response):

    response.headers["Cache-Control"] = "no-store, private"

    response.headers["Pragma"] = "no-cache"

    response.headers["Expires"] = "0"

    response.headers["X-Content-Type-Options"] = "nosniff"

    return response


# ==========================================
# Documentation Access Error
# ==========================================


@documentation_bp.errorhandler(DocumentationAccessError)
def handle_documentation_access_error(
    error: DocumentationAccessError,
):

    return error_response(
        code=error.code,
        message=error.message,
        status_code=error.status_code,
    )


# ==========================================
# Workspace Error
# ==========================================


@documentation_bp.errorhandler(WorkspaceError)
def handle_workspace_error(error):

    return error_response(
        code="WORKSPACE_UNAVAILABLE",
        message=("Your temporary workspace has expired " "or is unavailable."),
        status_code=410,
    )


# ==========================================
# Analysis Storage Error
# ==========================================


@documentation_bp.errorhandler(AnalysisStorageError)
def handle_analysis_storage_error(
    error: AnalysisStorageError,
):

    if error.code == "WORKSPACE_UNAVAILABLE":

        return handle_workspace_error(error)

    if error.code == "ANALYSIS_NOT_FOUND":

        return error_response(
            code="ANALYSIS_NOT_FOUND",
            message=("Integration analysis " "is unavailable."),
            status_code=404,
        )

    return error_response(
        code="ANALYSIS_READ_FAILED",
        message=("Unable to retrieve " "integration analysis."),
        status_code=500,
    )


# ==========================================
# Documentation Storage Error
# ==========================================


@documentation_bp.errorhandler(DocumentationStorageError)
def handle_documentation_storage_error(
    error: DocumentationStorageError,
):

    if error.code == "WORKSPACE_UNAVAILABLE":

        return handle_workspace_error(error)

    if error.code == "DOCUMENTATION_NOT_FOUND":

        return error_response(
            code=error.code,
            message=("No generated documentation " "is available."),
            status_code=404,
        )

    current_app.logger.warning(
        "Documentation storage operation " "failed. Code: %s.",
        error.code,
    )

    return error_response(
        code=error.code,
        message=("Unable to access " "generated documentation."),
        status_code=500,
    )


# ==========================================
# Gemini Service Error
# ==========================================


@documentation_bp.errorhandler(GeminiServiceError)
def handle_gemini_service_error(
    error: GeminiServiceError,
):

    status_codes = {
        "GEMINI_DISABLED": 503,
        "AI_CONSENT_REQUIRED": 400,
        "GEMINI_RATE_LIMIT": 429,
        "GEMINI_TIMEOUT": 504,
        "GEMINI_INPUT_TOKEN_LIMIT": 422,
        "GEMINI_OUTPUT_TOKEN_LIMIT": 422,
        "AI_INPUT_PREPARATION_FAILED": 422,
        "GEMINI_CONNECTION_ERROR": 503,
        "GEMINI_ACCESS_DENIED": 503,
        "GEMINI_AUTHENTICATION_FAILED": 503,
        "GEMINI_MODEL_NOT_FOUND": 503,
        "INVALID_AI_DOCUMENTATION": 502,
    }

    current_app.logger.warning(
        "Gemini generation failed. Code: %s.",
        error.code,
    )

    return error_response(
        code=error.code,
        message=error.message,
        status_code=status_codes.get(
            error.code,
            502,
        ),
    )


# ==========================================
# CSRF Validation Error
# ==========================================


@documentation_bp.errorhandler(CSRFError)
def handle_documentation_csrf_error(error):

    return error_response(
        code="CSRF_VALIDATION_FAILED",
        message=("Request security validation failed. " "Please refresh the page."),
        status_code=400,
    )


# ==========================================
# Rate Limit Error
# ==========================================


@documentation_bp.errorhandler(429)
def handle_documentation_rate_limit(error):

    return error_response(
        code="DOCUMENTATION_RATE_LIMIT",
        message=(
            "The documentation request limit "
            "has been reached. "
            "Please try again later."
        ),
        status_code=429,
    )


# ==========================================
# Unexpected Error Handling
# ==========================================


@documentation_bp.errorhandler(Exception)
def handle_unexpected_documentation_error(error):

    if isinstance(error, HTTPException):

        return error_response(
            code="DOCUMENTATION_HTTP_ERROR",
            message=("Unable to complete the " "documentation request."),
            status_code=error.code or 500,
        )

    current_app.logger.error(
        "Unexpected documentation error. " "Error type: %s.",
        type(error).__name__,
    )

    return error_response(
        code="INTERNAL_DOCUMENTATION_ERROR",
        message=("Unable to process " "technical documentation."),
        status_code=500,
    )
