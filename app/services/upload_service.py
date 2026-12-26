"""
FlowDocs AI - Upload Service

Centralized upload processing, secure temporary
storage, archive extraction, SAP CPI artifact
validation and controlled error handling.
"""

import logging

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from werkzeug.datastructures import FileStorage

from app.security.file_validator import (
    FileValidator,
    FileValidationError,
    ValidatedFile,
)

from app.security.zip_validator import (
    ZipValidator,
    ZipValidationError,
    ValidatedArchive,
)

from app.security.xml_validator import (
    XMLValidator,
)

from app.security.artifact_validator import (
    ArtifactValidator,
)

from app.services.workspace_service import (
    Workspace,
    WorkspaceService,
    WorkspaceError,
)

from app.services.extraction_service import (
    ExtractionService,
    ExtractionError,
    ExtractionResult,
)

from app.services.export_detection_service import (
    ExportType,
    ExportDetectionError,
)

from app.services.nested_extraction_service import (
    NestedExtractionService,
    NestedExtractionError,
    NestedExtractionResult,
)

from app.services.artifact_validation_service import (
    ArtifactValidationService,
    ArtifactValidationServiceError,
    ArtifactValidationResult,
)

logger = logging.getLogger(__name__)


# ==========================================
# Upload Error Codes
# ==========================================


class UploadErrorCode(str, Enum):
    """Supported upload processing error codes."""

    INVALID_FILE = "INVALID_FILE"

    INVALID_ARCHIVE = "INVALID_ARCHIVE"

    WORKSPACE_ERROR = "WORKSPACE_ERROR"

    STORAGE_ERROR = "STORAGE_ERROR"

    EXTRACTION_ERROR = "EXTRACTION_ERROR"

    EXPORT_DETECTION_ERROR = "EXPORT_DETECTION_ERROR"

    NESTED_EXTRACTION_ERROR = "NESTED_EXTRACTION_ERROR"

    ARTIFACT_VALIDATION_ERROR = "ARTIFACT_VALIDATION_ERROR"

    INTERNAL_ERROR = "INTERNAL_ERROR"


# ==========================================
# Safe Upload Error Messages
# ==========================================


_UPLOAD_ERROR_MESSAGES = {
    UploadErrorCode.INVALID_FILE: (
        "Please upload a valid SAP CPI ZIP file " "within the permitted size limit."
    ),
    UploadErrorCode.INVALID_ARCHIVE: (
        "The uploaded ZIP archive is invalid "
        "or exceeds the permitted security limits."
    ),
    UploadErrorCode.WORKSPACE_ERROR: (
        "Unable to prepare a temporary workspace. " "Please try again."
    ),
    UploadErrorCode.STORAGE_ERROR: (
        "Unable to temporarily store the uploaded file. " "Please try again."
    ),
    UploadErrorCode.EXTRACTION_ERROR: (
        "The uploaded ZIP archive could not " "be extracted safely."
    ),
    UploadErrorCode.EXPORT_DETECTION_ERROR: (
        "No supported SAP CPI integration export " "was detected."
    ),
    UploadErrorCode.NESTED_EXTRACTION_ERROR: (
        "The integration package could not " "be processed safely."
    ),
    UploadErrorCode.ARTIFACT_VALIDATION_ERROR: (
        "One or more integration flows contain " "invalid or unsupported structures."
    ),
    UploadErrorCode.INTERNAL_ERROR: (
        "An unexpected error occurred while "
        "processing the uploaded file. "
        "Please try again."
    ),
}


# ==========================================
# Upload Service Exception
# ==========================================


class UploadServiceError(Exception):
    """A controlled upload processing exception."""

    def __init__(
        self,
        error_code: UploadErrorCode,
    ) -> None:

        if not isinstance(
            error_code,
            UploadErrorCode,
        ):

            raise ValueError("A valid UploadErrorCode is required.")

        self.error_code = error_code

        self.message = _UPLOAD_ERROR_MESSAGES[error_code]

        super().__init__(self.message)

    def to_dict(self) -> dict[str, str]:
        """Return safe error information."""

        return {
            "code": self.error_code.value,
            "message": self.message,
        }


# ==========================================
# Upload Result Model
# ==========================================


@dataclass(frozen=True, slots=True)
class UploadResult:
    """
    Internal result of a successful upload.

    This object must not be directly serialized
    into a public HTTP response.
    """

    workspace: Workspace = field(repr=False)

    validated_file: ValidatedFile = field(repr=False)

    validated_archive: ValidatedArchive

    extraction_result: ExtractionResult = field(repr=False)

    nested_extraction_result: NestedExtractionResult = field(repr=False)

    artifact_validation_result: ArtifactValidationResult = field(repr=False)

    # --------------------------------------
    # Workspace Information
    # --------------------------------------

    @property
    def workspace_id(self) -> str:
        """Return the internal workspace identifier."""

        return self.workspace.workspace_id

    @property
    def created_at(self) -> datetime:
        """Return the workspace creation time."""

        return self.workspace.created_at

    @property
    def expires_at(self) -> datetime:
        """Return the workspace expiration time."""

        return self.workspace.expires_at

    # --------------------------------------
    # Uploaded File Information
    # --------------------------------------

    @property
    def filename(self) -> str:
        """Return the validated upload filename."""

        return self.validated_file.filename

    @property
    def file_size_bytes(self) -> int:
        """Return the uploaded file size."""

        return self.validated_file.size_bytes

    # --------------------------------------
    # SAP CPI Export Information
    # --------------------------------------

    @property
    def export_type(self) -> ExportType:
        """Return the detected SAP CPI export type."""

        return self.artifact_validation_result.export_type

    @property
    def total_iflows(self) -> int:
        """Return the total validated iFlows."""

        return self.artifact_validation_result.total_iflows

    @property
    def direct_iflow_count(self) -> int:
        """Return the number of direct iFlows."""

        return self.artifact_validation_result.direct_iflow_count

    @property
    def nested_iflow_count(self) -> int:
        """Return the number of nested iFlows."""

        return self.artifact_validation_result.nested_iflow_count

    @property
    def has_multiple_iflows(self) -> bool:
        """Check whether multiple iFlows exist."""

        return self.total_iflows > 1

    @property
    def nested_artifact_count(self) -> int:
        """Return the number of nested artifacts."""

        return self.nested_extraction_result.artifact_count

    # --------------------------------------
    # Extraction Statistics
    # --------------------------------------

    @property
    def total_extracted_files(self) -> int:
        """Return cumulative extracted file count."""

        return (
            self.extraction_result.total_files
            + self.nested_extraction_result.total_nested_files
        )

    @property
    def total_extracted_bytes(self) -> int:
        """Return cumulative extracted bytes."""

        return (
            self.extraction_result.total_extracted_bytes
            + self.nested_extraction_result.total_nested_extracted_bytes
        )

    @property
    def total_archive_entries(self) -> int:
        """Return cumulative archive entries."""

        return self.nested_extraction_result.budget_state.used_entries

    # --------------------------------------
    # Integration Statistics
    # --------------------------------------

    @property
    def total_processes(self) -> int:
        """Return the total BPMN process count."""

        return self.artifact_validation_result.total_processes

    @property
    def total_subprocesses(self) -> int:
        """Return the total subprocess count."""

        return self.artifact_validation_result.total_subprocesses

    @property
    def total_participants(self) -> int:
        """Return the total participant count."""

        return self.artifact_validation_result.total_participants

    @property
    def total_message_flows(self) -> int:
        """Return the total message flow count."""

        return self.artifact_validation_result.total_message_flows

    @property
    def total_sequence_flows(self) -> int:
        """Return the total sequence flow count."""

        return self.artifact_validation_result.total_sequence_flows

    # --------------------------------------
    # XML Statistics
    # --------------------------------------

    @property
    def total_xml_elements(self) -> int:
        """Return the cumulative XML element count."""

        return self.artifact_validation_result.total_xml_elements

    @property
    def total_xml_attributes(self) -> int:
        """Return the cumulative XML attribute count."""

        return self.artifact_validation_result.total_xml_attributes

    @property
    def total_xml_bytes(self) -> int:
        """Return the cumulative XML file size."""

        return self.artifact_validation_result.total_xml_bytes

    # --------------------------------------
    # Validation Warnings
    # --------------------------------------

    @property
    def warnings(self) -> tuple[str, ...]:
        """Return internal validation warnings."""

        return self.artifact_validation_result.warnings

    @property
    def has_warnings(self) -> bool:
        """Check whether validation warnings exist."""

        return self.artifact_validation_result.has_warnings

    @property
    def warning_count(self) -> int:
        """Return the number of validation warnings."""

        return self.artifact_validation_result.warning_count

    # --------------------------------------
    # Public Upload Summary
    # --------------------------------------

    def to_public_summary(self) -> dict:
        """
        Return an allowlisted upload summary.

        Excludes workspace identifiers, file paths,
        XML contents, scripts, credentials and
        internal exception information.
        """

        return {
            "file_size_bytes": self.file_size_bytes,
            "export_type": self.export_type.value,
            "expires_at": self.expires_at.isoformat(),
            "integration_flows": {
                "total": self.total_iflows,
                "direct": self.direct_iflow_count,
                "nested": self.nested_iflow_count,
                "multiple": self.has_multiple_iflows,
            },
            "extraction": {
                "nested_artifacts": self.nested_artifact_count,
                "total_files": self.total_extracted_files,
                "total_bytes": self.total_extracted_bytes,
                "total_entries": self.total_archive_entries,
            },
            "statistics": {
                "processes": self.total_processes,
                "subprocesses": self.total_subprocesses,
                "participants": self.total_participants,
                "message_flows": self.total_message_flows,
                "sequence_flows": self.total_sequence_flows,
            },
            "xml": {
                "elements": self.total_xml_elements,
                "attributes": self.total_xml_attributes,
                "size_bytes": self.total_xml_bytes,
            },
            "validation": {
                "has_warnings": self.has_warnings,
                "warning_count": self.warning_count,
            },
        }


# ==========================================
# Upload Service
# ==========================================


class UploadService:
    """
    Coordinate secure SAP CPI ZIP processing.

    Responsibilities:
    - Validate uploaded files.
    - Create isolated temporary workspaces.
    - Securely store uploaded archives.
    - Validate and extract ZIP archives.
    - Process nested integration artifacts.
    - Validate SAP CPI integration flows.
    - Return consolidated processing results.
    - Clean up failed uploads.
    """

    STORAGE_FILENAME = "integration.zip"

    WRITE_CHUNK_SIZE = 64 * 1024

    # --------------------------------------
    # Service Initialization
    # --------------------------------------

    def __init__(
        self,
        config: Mapping[str, Any],
        workspace_service: WorkspaceService,
    ) -> None:

        if not isinstance(config, Mapping):

            raise ValueError("A valid configuration mapping is required.")

        if not isinstance(
            workspace_service,
            WorkspaceService,
        ):

            raise ValueError("A valid WorkspaceService is required.")

        self._validate_configuration(config)

        self.workspace_service = workspace_service

        self.max_upload_size_bytes = config["MAX_UPLOAD_SIZE_BYTES"]

        self.allowed_extensions = config["ALLOWED_EXTENSIONS"]

        # File validator

        self.file_validator = FileValidator(
            max_size_bytes=self.max_upload_size_bytes,
            allowed_extensions=self.allowed_extensions,
        )

        # ZIP validator

        self.zip_validator = ZipValidator(
            max_entries=config["MAX_ARCHIVE_ENTRIES"],
            max_extracted_size_bytes=(config["MAX_EXTRACTED_SIZE_BYTES"]),
            max_single_file_size_bytes=(config["MAX_SINGLE_FILE_SIZE_BYTES"]),
            max_compression_ratio=(config["MAX_COMPRESSION_RATIO"]),
        )

        # Secure extraction service

        self.extraction_service = ExtractionService(self.zip_validator)

        # Nested extraction service

        self.nested_extraction_service = NestedExtractionService(self.zip_validator)

        # XML validator

        self.xml_validator = XMLValidator(
            max_file_size_bytes=(config["MAX_SINGLE_FILE_SIZE_BYTES"])
        )

        # SAP CPI artifact validator

        self.artifact_validator = ArtifactValidator(self.xml_validator)

        # Artifact validation service

        self.artifact_validation_service = ArtifactValidationService(
            self.artifact_validator
        )

        logger.info("Upload service initialized successfully.")

    # --------------------------------------
    # Configuration Validation
    # --------------------------------------

    @staticmethod
    def _validate_configuration(
        config: Mapping[str, Any],
    ) -> None:
        """Validate required upload configuration."""

        required_integer_settings = (
            "MAX_UPLOAD_SIZE_BYTES",
            "MAX_EXTRACTED_SIZE_BYTES",
            "MAX_SINGLE_FILE_SIZE_BYTES",
            "MAX_ARCHIVE_ENTRIES",
            "MAX_COMPRESSION_RATIO",
        )

        for setting in required_integer_settings:

            value = config.get(setting)

            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:

                raise ValueError(f"Invalid upload configuration: {setting}")

        allowed_extensions = config.get("ALLOWED_EXTENSIONS")

        if not isinstance(
            allowed_extensions, frozenset
        ) or allowed_extensions != frozenset({"zip"}):

            raise ValueError("Only ZIP uploads are supported.")

        if config["MAX_SINGLE_FILE_SIZE_BYTES"] > config["MAX_EXTRACTED_SIZE_BYTES"]:

            raise ValueError(
                "Single file size cannot exceed " "the total extraction limit."
            )

    # --------------------------------------
    # Main Upload Processing
    # --------------------------------------

    def process_upload(
        self,
        uploaded_file: FileStorage,
    ) -> UploadResult:
        """Process an uploaded SAP CPI ZIP archive."""

        workspace = None

        processing_completed = False

        try:

            # ==================================
            # Step 1 - Validate uploaded file
            # ==================================

            validated_file = self.file_validator.validate(uploaded_file)

            logger.info("Uploaded file validation completed.")

            # ==================================
            # Step 2 - Create isolated workspace
            # ==================================

            workspace = self.workspace_service.create_workspace()

            logger.info("Temporary upload workspace created.")

            # ==================================
            # Protect workspace during processing
            # ==================================

            with self.workspace_service.workspace_operation(
                workspace.workspace_id
            ) as protected_workspace:

                logger.info("Workspace processing protection acquired.")

                # ==================================
                # Step 3 - Securely store uploaded ZIP
                # ==================================

                archive_path = self._store_uploaded_file(
                    uploaded_file=uploaded_file,
                    validated_file=validated_file,
                    workspace=protected_workspace,
                )

                logger.info("Uploaded archive stored successfully.")

                # ==================================
                # Step 4 - Validate ZIP security
                # ==================================

                validated_archive = self.zip_validator.validate(archive_path)

                logger.info("Archive security validation completed.")

                # ==================================
                # Step 5 - Secure archive extraction
                # ==================================

                extraction_result = self.extraction_service.extract(
                    archive_path,
                    protected_workspace,
                )

                logger.info("Secure archive extraction completed.")

                # ==================================
                # Step 6 - Nested artifact extraction
                # ==================================

                nested_result = self.nested_extraction_service.extract(
                    archive_path,
                    protected_workspace,
                )

                logger.info("Nested artifact processing completed.")

                # ==================================
                # Step 7 - Validate SAP CPI artifacts
                # ==================================

                artifact_result = self.artifact_validation_service.validate(
                    protected_workspace,
                    nested_result,
                )

                logger.info("SAP CPI artifact validation completed.")

                # ==================================
                # Step 8 - Build consolidated result
                # ==================================

                result = UploadResult(
                    workspace=protected_workspace,
                    validated_file=validated_file,
                    validated_archive=validated_archive,
                    extraction_result=extraction_result,
                    nested_extraction_result=nested_result,
                    artifact_validation_result=artifact_result,
                )

                # Do not return an already expired workspace.

                if self.workspace_service.is_expired(protected_workspace):

                    raise WorkspaceError("Workspace expired during processing.")

                logger.info(
                    "Upload processing completed. "
                    "iFlows: %d, "
                    "Processes: %d, "
                    "Warnings: %d",
                    result.total_iflows,
                    result.total_processes,
                    result.warning_count,
                )

            logger.info("Workspace processing protection released.")

            processing_completed = True

            return result

        # ======================================
        # Controlled Exception Handling
        # ======================================

        except UploadServiceError:

            raise

        except FileValidationError as exc:

            raise UploadServiceError(UploadErrorCode.INVALID_FILE) from exc

        except WorkspaceError as exc:

            raise UploadServiceError(UploadErrorCode.WORKSPACE_ERROR) from exc

        except ZipValidationError as exc:

            raise UploadServiceError(UploadErrorCode.INVALID_ARCHIVE) from exc

        except ExtractionError as exc:

            raise UploadServiceError(UploadErrorCode.EXTRACTION_ERROR) from exc

        except ExportDetectionError as exc:

            raise UploadServiceError(UploadErrorCode.EXPORT_DETECTION_ERROR) from exc

        except NestedExtractionError as exc:

            if isinstance(
                exc.__cause__,
                ExportDetectionError,
            ):

                raise UploadServiceError(
                    UploadErrorCode.EXPORT_DETECTION_ERROR
                ) from exc

            raise UploadServiceError(UploadErrorCode.NESTED_EXTRACTION_ERROR) from exc

        except ArtifactValidationServiceError as exc:

            raise UploadServiceError(UploadErrorCode.ARTIFACT_VALIDATION_ERROR) from exc

        except Exception as exc:

            logger.error("Unexpected upload processing failure.")

            raise UploadServiceError(UploadErrorCode.INTERNAL_ERROR) from exc

        # ======================================
        # Failed Upload Workspace Cleanup
        # ======================================

        finally:

            if workspace is not None and not processing_completed:

                self._cleanup_failed_workspace(workspace)

    # --------------------------------------
    # Secure File Storage
    # --------------------------------------

    def _store_uploaded_file(
        self,
        uploaded_file: FileStorage,
        validated_file: ValidatedFile,
        workspace: Workspace,
    ) -> Path:
        """Securely store the validated ZIP archive."""

        try:

            uploads_directory = self._validate_storage_directory(workspace)

            archive_path = uploads_directory / self.STORAGE_FILENAME

            # Prevent existing file replacement

            if archive_path.exists() or archive_path.is_symlink():

                raise UploadServiceError(UploadErrorCode.STORAGE_ERROR)

            # Reset uploaded stream

            uploaded_file.stream.seek(0)

            total_written = 0

            # Exclusive binary creation

            with archive_path.open("xb") as target:

                while True:

                    chunk = uploaded_file.stream.read(self.WRITE_CHUNK_SIZE)

                    if chunk == b"":

                        break

                    if not isinstance(chunk, bytes):

                        raise UploadServiceError(UploadErrorCode.INVALID_FILE)

                    total_written += len(chunk)

                    # Enforce runtime upload limit

                    if total_written > self.max_upload_size_bytes:

                        raise UploadServiceError(UploadErrorCode.INVALID_FILE)

                    # Detect unexpected stream growth

                    if total_written > validated_file.size_bytes:

                        raise UploadServiceError(UploadErrorCode.INVALID_FILE)

                    written = target.write(chunk)

                    if written != len(chunk):

                        raise UploadServiceError(UploadErrorCode.STORAGE_ERROR)

            # Verify stored file size

            if total_written <= 0:

                raise UploadServiceError(UploadErrorCode.INVALID_FILE)

            if total_written != validated_file.size_bytes:

                raise UploadServiceError(UploadErrorCode.INVALID_FILE)

            if archive_path.stat().st_size != total_written:

                raise UploadServiceError(UploadErrorCode.STORAGE_ERROR)

            # Verify stored file type

            if archive_path.is_symlink() or not archive_path.is_file():

                raise UploadServiceError(UploadErrorCode.STORAGE_ERROR)

            # Verify final storage location

            resolved_archive = archive_path.resolve(strict=True)

            if resolved_archive.parent != uploads_directory:

                raise UploadServiceError(UploadErrorCode.STORAGE_ERROR)

            return resolved_archive

        except UploadServiceError:

            raise

        except (
            OSError,
            ValueError,
            RuntimeError,
            UnicodeError,
        ) as exc:

            logger.warning("Temporary upload storage failed.")

            raise UploadServiceError(UploadErrorCode.STORAGE_ERROR) from exc

    # --------------------------------------
    # Storage Directory Validation
    # --------------------------------------

    @staticmethod
    def _validate_storage_directory(
        workspace: Workspace,
    ) -> Path:
        """Verify the upload storage directory."""

        if not isinstance(workspace, Workspace):

            raise UploadServiceError(UploadErrorCode.WORKSPACE_ERROR)

        root_path = workspace.root_path

        uploads_path = workspace.uploads_path

        for directory in (
            root_path,
            uploads_path,
        ):

            # Reject symlinks and invalid directories

            if directory.is_symlink() or not directory.is_dir():

                raise UploadServiceError(UploadErrorCode.WORKSPACE_ERROR)

            # Reject Windows directory junctions

            is_junction = getattr(
                directory,
                "is_junction",
                None,
            )

            if is_junction is not None and is_junction():

                raise UploadServiceError(UploadErrorCode.WORKSPACE_ERROR)

        # Resolve directories

        resolved_root = root_path.resolve(strict=True)

        resolved_uploads = uploads_path.resolve(strict=True)

        expected_uploads = resolved_root / "uploads"

        # Verify expected workspace structure

        if resolved_uploads != expected_uploads:

            raise UploadServiceError(UploadErrorCode.WORKSPACE_ERROR)

        return resolved_uploads

    # --------------------------------------
    # Failed Upload Cleanup
    # --------------------------------------

    def _cleanup_failed_workspace(
        self,
        workspace: Workspace,
    ) -> None:
        """
        Remove the temporary workspace after failure.

        Preserve the original processing exception
        if cleanup also fails.
        """

        try:

            deleted = self.workspace_service.delete_workspace(workspace.workspace_id)

            if deleted:

                logger.info("Failed upload workspace removed.")

            else:

                logger.warning("Failed upload workspace could " "not be removed.")

        except Exception:

            logger.error("Unexpected workspace cleanup failure.")
