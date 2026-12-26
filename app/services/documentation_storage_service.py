"""
FlowDocs AI - Documentation Storage Service

Stores validated technical documentation and
generalized integration explanations inside
the existing protected temporary workspace.

No permanent database is used.
"""

from datetime import datetime, timezone

import json
import logging

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from app.models.documentation import (
    AIDocumentationResponse,
)

from app.services.analysis_storage_service import (
    AnalysisStorageService,
    AnalysisStorageError,
)

from app.services.gemini_service import (
    GeminiDocumentationResult,
)

from app.services.workspace_service import (
    WorkspaceService,
    WorkspaceError,
)

logger = logging.getLogger(__name__)


# ==========================================
# Documentation Storage Exception
# ==========================================


class DocumentationStorageError(Exception):
    """Raised when documentation cannot be stored or retrieved."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "DOCUMENTATION_STORAGE_ERROR",
    ) -> None:

        super().__init__(message)

        self.message = message

        self.code = code


# ==========================================
# Stored Token Usage Model
# ==========================================


class StoredTokenUsage(BaseModel):

    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        hide_input_in_errors=True,
    )

    input_tokens: int | None = Field(ge=0)

    output_tokens: int | None = Field(ge=0)

    total_tokens: int | None = Field(ge=0)


# ==========================================
# Stored Documentation Model
# ==========================================


class StoredDocumentation(BaseModel):
    """Internal temporary combined documentation record."""

    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        hide_input_in_errors=True,
    )

    # ======================================
    # Storage Metadata
    # ======================================

    storage_version: Literal["1.1"]

    generated_at: datetime

    model: str = Field(
        min_length=1,
        max_length=128,
    )

    # ======================================
    # Combined Documentation
    # ======================================

    documentation: AIDocumentationResponse = Field(
        repr=False,
    )

    private_alias_mapping: dict[
        str,
        dict[str, str],
    ] = Field(
        repr=False,
    )

    usage: StoredTokenUsage

    # ======================================
    # Validate Stored Metadata
    # ======================================

    @model_validator(mode="after")
    def validate_metadata(self):

        if self.generated_at.tzinfo is None or self.generated_at.utcoffset() is None:

            raise ValueError("Documentation timestamp must " "be timezone aware.")

        flow_ids = {flow.flow_id for flow in self.documentation.integration_flows}

        if flow_ids != set(self.private_alias_mapping):

            raise ValueError("Documentation identifier mapping mismatch.")

        original_flow_ids = set()

        # ==================================
        # Validate Individual Documentation
        # ==================================

        for flow in self.documentation.integration_flows:

            mapping = self.private_alias_mapping[flow.flow_id]

            original_flow_id = mapping.get("original_flow_id")

            if not original_flow_id or not original_flow_id.strip():

                raise ValueError("Original integration flow " "reference is missing.")

            if original_flow_id in original_flow_ids:

                raise ValueError("Duplicate original integration " "flow reference.")

            original_flow_ids.add(original_flow_id)

            # ==================================
            # Collect Valid Evidence
            # ==================================

            valid_evidence = {
                key for key in mapping if key.startswith(f"{flow.flow_id}-")
            }

            valid_evidence.add(flow.flow_id)

            # ==================================
            # Validate Both Documentation Types
            # ==================================

            all_sections = flow.general_explanation + flow.sections

            for section in all_sections:

                for statement in section.statements:

                    if not set(statement.evidence_ids).issubset(valid_evidence):

                        raise ValueError("Invalid documentation " "evidence mapping.")

        return self


# ==========================================
# Protected Documentation File Storage
# ==========================================


class _DocumentationFileStorage(AnalysisStorageService):
    """
    Reuse existing protected filesystem
    operations for combined documentation.
    """

    ANALYSIS_FILENAME = "technical_documentation_v1_1.json"

    MAX_ANALYSIS_SIZE_BYTES = 4 * 1024 * 1024


# ==========================================
# Documentation Storage Service
# ==========================================


class DocumentationStorageService:
    """Manage temporary combined documentation."""

    DOCUMENTATION_FILENAME = _DocumentationFileStorage.ANALYSIS_FILENAME

    STORAGE_VERSION = "1.1"

    MAX_DOCUMENTATION_SIZE_BYTES = _DocumentationFileStorage.MAX_ANALYSIS_SIZE_BYTES

    # ======================================
    # Constructor
    # ======================================

    def __init__(
        self,
        workspace_service: WorkspaceService,
    ) -> None:

        if not isinstance(
            workspace_service,
            WorkspaceService,
        ):

            raise TypeError("A valid workspace service is required.")

        self.workspace_service = workspace_service

        self._file_storage = _DocumentationFileStorage(
            workspace_service=workspace_service,
        )

        logger.info("Combined documentation storage " "service initialized.")

    # ======================================
    # Save Generated Documentation
    # ======================================

    def save_documentation(
        self,
        workspace_id: str,
        result: GeminiDocumentationResult,
    ) -> StoredDocumentation:

        if not isinstance(
            result,
            GeminiDocumentationResult,
        ):

            raise DocumentationStorageError(
                "Invalid documentation generation result.",
                code="INVALID_DOCUMENTATION_RESULT",
            )

        try:

            # ==================================
            # Prepare Combined Documentation
            # ==================================

            stored = StoredDocumentation(
                storage_version=self.STORAGE_VERSION,
                generated_at=datetime.now(timezone.utc),
                model=result.model,
                documentation=result.documentation,
                private_alias_mapping={
                    flow_id: dict(mapping)
                    for flow_id, mapping in (
                        result.sanitized_input.private_alias_mapping.items()
                    )
                },
                usage=StoredTokenUsage(
                    input_tokens=(result.usage.input_tokens),
                    output_tokens=(result.usage.output_tokens),
                    total_tokens=(result.usage.total_tokens),
                ),
            )

            # ==================================
            # Serialize Documentation
            # ==================================

            payload = self._serialize_documentation(stored)

            # ==================================
            # Secure Workspace Storage
            # ==================================

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._file_storage._validate_directory(workspace)

                target = directory / self.DOCUMENTATION_FILENAME

                self._file_storage._validate_target(
                    target,
                    allow_missing=True,
                )

                self._file_storage._write_atomic(
                    directory,
                    target,
                    payload,
                )

            logger.info(
                "Combined documentation stored successfully. "
                "Integration flows: %d, Size: %d bytes.",
                len(stored.documentation.integration_flows),
                len(payload),
            )

            return stored

        except DocumentationStorageError:

            raise

        except WorkspaceError as exc:

            raise DocumentationStorageError(
                "The documentation workspace is unavailable.",
                code="WORKSPACE_UNAVAILABLE",
            ) from exc

        except (
            AnalysisStorageError,
            ValidationError,
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
        ) as exc:

            logger.error(
                "Documentation storage failed. " "Error type: %s.",
                type(exc).__name__,
            )

            raise DocumentationStorageError(
                "Unable to store generated documentation.",
                code="DOCUMENTATION_WRITE_FAILED",
            ) from exc

    # ======================================
    # Load Generated Documentation
    # ======================================

    def load_documentation(
        self,
        workspace_id: str,
    ) -> StoredDocumentation:

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._file_storage._validate_directory(workspace)

                target = directory / self.DOCUMENTATION_FILENAME

                self._file_storage._validate_target(
                    target,
                    allow_missing=False,
                )

                payload = self._file_storage._read_analysis_file(target)

                documentation = self._deserialize_documentation(payload)

            logger.info("Combined documentation " "retrieved successfully.")

            return documentation

        except DocumentationStorageError:

            raise

        except WorkspaceError as exc:

            raise DocumentationStorageError(
                "The documentation workspace has " "expired or is unavailable.",
                code="WORKSPACE_UNAVAILABLE",
            ) from exc

        except AnalysisStorageError as exc:

            if exc.code == "ANALYSIS_NOT_FOUND":

                raise DocumentationStorageError(
                    "Generated documentation is unavailable.",
                    code="DOCUMENTATION_NOT_FOUND",
                ) from exc

            raise DocumentationStorageError(
                "Unable to retrieve generated documentation.",
                code="DOCUMENTATION_READ_FAILED",
            ) from exc

        except (
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            RecursionError,
        ) as exc:

            raise DocumentationStorageError(
                "Unable to retrieve generated documentation.",
                code="DOCUMENTATION_READ_FAILED",
            ) from exc

    # ======================================
    # Check Documentation Availability
    # ======================================

    def has_documentation(
        self,
        workspace_id: str,
    ) -> bool:
        """
        Check combined documentation file
        availability without loading the
        complete documentation.
        """

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._file_storage._validate_directory(workspace)

                target = directory / self.DOCUMENTATION_FILENAME

                self._file_storage._validate_target(
                    target,
                    allow_missing=False,
                )

                return True

        except (
            WorkspaceError,
            AnalysisStorageError,
            OSError,
            RuntimeError,
        ):

            return False

    # ======================================
    # Documentation Serialization
    # ======================================

    def _serialize_documentation(
        self,
        documentation: StoredDocumentation,
    ) -> bytes:

        payload = documentation.model_dump_json().encode("utf-8")

        if len(payload) > self.MAX_DOCUMENTATION_SIZE_BYTES:

            raise DocumentationStorageError(
                "Generated documentation exceeds " "the permitted storage size.",
                code="DOCUMENTATION_SIZE_LIMIT",
            )

        return payload

    # ======================================
    # Documentation Deserialization
    # ======================================

    def _deserialize_documentation(
        self,
        payload: bytes,
    ) -> StoredDocumentation:

        if not payload or len(payload) > self.MAX_DOCUMENTATION_SIZE_BYTES:

            raise DocumentationStorageError(
                "Invalid stored documentation size.",
                code="INVALID_DOCUMENTATION_SIZE",
            )

        try:

            # ==================================
            # Parse Stored JSON
            # ==================================

            document = json.loads(
                payload.decode("utf-8"),
                object_pairs_hook=(self._file_storage._reject_duplicate_keys),
                parse_constant=(self._file_storage._reject_invalid_constant),
            )

            if not isinstance(document, dict):

                raise ValueError("Invalid documentation structure.")

            # ==================================
            # Validate Storage Version
            # ==================================

            if document.get("storage_version") != self.STORAGE_VERSION:

                raise DocumentationStorageError(
                    "Unsupported documentation storage version.",
                    code="UNSUPPORTED_STORAGE_VERSION",
                )

            # ==================================
            # Normalize JSON
            # ==================================

            normalized_json = json.dumps(
                document,
                ensure_ascii=True,
                allow_nan=False,
                separators=(",", ":"),
            )

            # ==================================
            # Validate Complete Documentation
            # ==================================

            return StoredDocumentation.model_validate_json(
                normalized_json,
                strict=True,
            )

        except DocumentationStorageError:

            raise

        except (
            ValidationError,
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
        ) as exc:

            raise DocumentationStorageError(
                "Stored documentation failed validation.",
                code="CORRUPTED_DOCUMENTATION",
            ) from exc
