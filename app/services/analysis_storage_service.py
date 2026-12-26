"""
FlowDocs AI - Temporary Analysis Storage Service

Provides temporary storage and retrieval of
structured SAP CPI integration analysis.

Analysis belongs exclusively to the existing
temporary workspace.

No permanent database is used.
"""

from __future__ import annotations

import json
import logging
import os
import stat
import tempfile

from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from app.parsers.models import (
    ParsedIntegrationFlow,
)

from app.services.workspace_service import (
    Workspace,
    WorkspaceError,
    WorkspaceService,
)

logger = logging.getLogger(__name__)


# ==========================================
# Analysis Storage Exception
# ==========================================


class AnalysisStorageError(Exception):
    """
    Raised when temporary integration analysis
    cannot be stored or retrieved.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "ANALYSIS_STORAGE_ERROR",
    ) -> None:

        super().__init__(message)

        self.message = message

        self.code = code


# ==========================================
# Analysis Storage Service
# ==========================================


class AnalysisStorageService:
    """
    Manage structured integration analysis
    inside protected temporary workspaces.
    """

    ANALYSIS_FILENAME = "integration_analysis.json"

    SCHEMA_VERSION = "1.0"

    MAX_ANALYSIS_SIZE_BYTES = 25 * 1024 * 1024

    MAX_INTEGRATION_FLOWS = 500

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

        self._flow_adapter = TypeAdapter(tuple[ParsedIntegrationFlow, ...])

        logger.info("Analysis storage service initialized.")

    # ======================================
    # Save Integration Analysis
    # ======================================

    def save_analysis(
        self,
        workspace_id: str,
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> None:
        """
        Store analysis using an atomic file
        replacement operation.
        """

        self._validate_flows(flows)

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._validate_directory(workspace)

                target = directory / self.ANALYSIS_FILENAME

                self._validate_target(
                    target,
                    allow_missing=True,
                )

                payload = self._serialize_analysis(flows)

                self._write_atomic(
                    directory,
                    target,
                    payload,
                )

                logger.info(
                    "Temporary analysis stored. " "Flows: %d, Size: %d bytes.",
                    len(flows),
                    len(payload),
                )

        except AnalysisStorageError:

            raise

        except WorkspaceError as exc:

            raise AnalysisStorageError(
                "The analysis workspace is unavailable.",
                code="WORKSPACE_UNAVAILABLE",
            ) from exc

        except (
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
        ) as exc:

            logger.error(
                "Analysis storage failed. " "Error type: %s.",
                type(exc).__name__,
            )

            raise AnalysisStorageError(
                "Unable to store integration analysis.",
                code="ANALYSIS_WRITE_FAILED",
            ) from exc

    # ======================================
    # Retrieve Integration Analysis
    # ======================================

    def load_analysis(
        self,
        workspace_id: str,
    ) -> tuple[ParsedIntegrationFlow, ...]:
        """
        Retrieve and validate structured
        integration analysis.
        """

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._validate_directory(workspace)

                target = directory / self.ANALYSIS_FILENAME

                self._validate_target(
                    target,
                    allow_missing=False,
                )

                payload = self._read_analysis_file(target)

                flows = self._deserialize_analysis(payload)

                self._validate_flows(flows)

                logger.info(
                    "Temporary analysis retrieved. " "Flows: %d.",
                    len(flows),
                )

                return flows

        except AnalysisStorageError:

            raise

        except WorkspaceError as exc:

            raise AnalysisStorageError(
                "The analysis workspace has expired " "or is unavailable.",
                code="WORKSPACE_UNAVAILABLE",
            ) from exc

        except (
            OSError,
            RuntimeError,
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
        ) as exc:

            logger.error(
                "Analysis retrieval failed. " "Error type: %s.",
                type(exc).__name__,
            )

            raise AnalysisStorageError(
                "Unable to retrieve integration analysis.",
                code="ANALYSIS_READ_FAILED",
            ) from exc

    # ======================================
    # Analysis Availability
    # ======================================

    def has_analysis(
        self,
        workspace_id: str,
    ) -> bool:
        """
        Determine whether an analysis file exists.

        This method checks file availability,
        not complete JSON validity.
        """

        try:

            with self.workspace_service.workspace_operation(workspace_id) as workspace:

                directory = self._validate_directory(workspace)

                target = directory / self.ANALYSIS_FILENAME

                self._validate_target(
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
    # Integration Flow Validation
    # ======================================

    def _validate_flows(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> None:

        if not isinstance(flows, tuple):

            raise AnalysisStorageError(
                "Invalid integration analysis collection.",
                code="INVALID_ANALYSIS_COLLECTION",
            )

        if not flows:

            raise AnalysisStorageError(
                "No integration analysis was provided.",
                code="EMPTY_ANALYSIS",
            )

        if len(flows) > self.MAX_INTEGRATION_FLOWS:

            raise AnalysisStorageError(
                "Integration analysis limit exceeded.",
                code="ANALYSIS_FLOW_LIMIT",
            )

        flow_ids = set()

        for flow in flows:

            if not isinstance(
                flow,
                ParsedIntegrationFlow,
            ):

                raise AnalysisStorageError(
                    "Invalid integration analysis model.",
                    code="INVALID_ANALYSIS_MODEL",
                )

            if flow.flow_id in flow_ids:

                raise AnalysisStorageError(
                    "Duplicate integration flow identifier.",
                    code="DUPLICATE_ANALYSIS_FLOW",
                )

            flow_ids.add(flow.flow_id)

            if flow.execution_graph is None:

                raise AnalysisStorageError(
                    "Integration execution graph is missing.",
                    code="MISSING_EXECUTION_GRAPH",
                )

    # ======================================
    # Analysis Directory Validation
    # ======================================

    def _validate_directory(
        self,
        workspace: Workspace,
    ) -> Path:

        directory = workspace.analysis_path

        expected_directory = workspace.root_path / "analysis"

        if directory != expected_directory:

            raise AnalysisStorageError(
                "Invalid analysis directory location.",
                code="INVALID_ANALYSIS_DIRECTORY",
            )

        if not directory.is_absolute():

            raise AnalysisStorageError(
                "Analysis directory must be absolute.",
                code="INVALID_ANALYSIS_DIRECTORY",
            )

        if self._is_unsafe_path(directory):

            raise AnalysisStorageError(
                "Unsafe analysis directory.",
                code="UNSAFE_ANALYSIS_DIRECTORY",
            )

        if not directory.is_dir():

            raise AnalysisStorageError(
                "Analysis directory is unavailable.",
                code="ANALYSIS_DIRECTORY_MISSING",
            )

        resolved = directory.resolve(strict=True)

        if resolved != directory or resolved.parent != workspace.root_path:

            raise AnalysisStorageError(
                "Analysis directory boundary violation.",
                code="ANALYSIS_DIRECTORY_VIOLATION",
            )

        return resolved

    # ======================================
    # Analysis File Validation
    # ======================================

    def _validate_target(
        self,
        target: Path,
        *,
        allow_missing: bool,
    ) -> None:

        if target.name != self.ANALYSIS_FILENAME:

            raise AnalysisStorageError(
                "Unexpected analysis filename.",
                code="INVALID_ANALYSIS_FILENAME",
            )

        try:

            file_stat = target.lstat()

        except FileNotFoundError:

            if allow_missing:

                return

            raise AnalysisStorageError(
                "Integration analysis is unavailable.",
                code="ANALYSIS_NOT_FOUND",
            )

        if self._is_unsafe_path(target):

            raise AnalysisStorageError(
                "Unsafe analysis file detected.",
                code="UNSAFE_ANALYSIS_FILE",
            )

        if not stat.S_ISREG(file_stat.st_mode):

            raise AnalysisStorageError(
                "Invalid analysis file type.",
                code="INVALID_ANALYSIS_FILE_TYPE",
            )

        if file_stat.st_nlink != 1:

            raise AnalysisStorageError(
                "Linked analysis files are prohibited.",
                code="LINKED_ANALYSIS_FILE",
            )

        if file_stat.st_size <= 0 or file_stat.st_size > self.MAX_ANALYSIS_SIZE_BYTES:

            raise AnalysisStorageError(
                "Invalid analysis file size.",
                code="INVALID_ANALYSIS_SIZE",
            )

        if target.resolve(strict=True) != target:

            raise AnalysisStorageError(
                "Unexpected analysis file resolution.",
                code="INVALID_ANALYSIS_PATH",
            )

    # ======================================
    # Unsafe Filesystem Path Detection
    # ======================================

    @staticmethod
    def _is_unsafe_path(
        path: Path,
    ) -> bool:

        if path.is_symlink():

            return True

        is_junction = getattr(
            path,
            "is_junction",
            None,
        )

        if is_junction and is_junction():

            return True

        file_stat = path.lstat()

        attributes = getattr(
            file_stat,
            "st_file_attributes",
            0,
        )

        reparse_flag = getattr(
            stat,
            "FILE_ATTRIBUTE_REPARSE_POINT",
            0,
        )

        return bool(attributes & reparse_flag)

    # ======================================
    # Analysis Serialization
    # ======================================

    def _serialize_analysis(
        self,
        flows: tuple[ParsedIntegrationFlow, ...],
    ) -> bytes:

        document = {
            "schema_version": self.SCHEMA_VERSION,
            "flows": [flow.model_dump(mode="json") for flow in flows],
        }

        payload = json.dumps(
            document,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")

        if len(payload) > self.MAX_ANALYSIS_SIZE_BYTES:

            raise AnalysisStorageError(
                "Integration analysis exceeds " "the storage size limit.",
                code="ANALYSIS_SIZE_LIMIT",
            )

        return payload

    # ======================================
    # Analysis Deserialization
    # ======================================

    def _deserialize_analysis(
        self,
        payload: bytes,
    ) -> tuple[ParsedIntegrationFlow, ...]:

        try:

            document = json.loads(
                payload.decode("utf-8"),
                object_pairs_hook=(self._reject_duplicate_keys),
                parse_constant=(self._reject_invalid_constant),
            )

            if not isinstance(document, dict):

                raise AnalysisStorageError(
                    "Invalid analysis document.",
                    code="INVALID_ANALYSIS_DOCUMENT",
                )

            if set(document) != {
                "schema_version",
                "flows",
            }:

                raise AnalysisStorageError(
                    "Unexpected analysis document structure.",
                    code="INVALID_ANALYSIS_STRUCTURE",
                )

            if document["schema_version"] != self.SCHEMA_VERSION:

                raise AnalysisStorageError(
                    "Unsupported analysis schema version.",
                    code="UNSUPPORTED_ANALYSIS_VERSION",
                )

            raw_flows = document["flows"]

            if not isinstance(raw_flows, list):

                raise AnalysisStorageError(
                    "Invalid integration flow collection.",
                    code="INVALID_ANALYSIS_COLLECTION",
                )

            if not raw_flows or len(raw_flows) > self.MAX_INTEGRATION_FLOWS:

                raise AnalysisStorageError(
                    "Invalid integration flow count.",
                    code="INVALID_ANALYSIS_COUNT",
                )

            # Validate using JSON mode so strict
            # Pydantic models correctly reconstruct
            # tuples and enumeration values.

            serialized_flows = json.dumps(
                raw_flows,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )

            return self._flow_adapter.validate_json(
                serialized_flows,
                strict=True,
            )

        except AnalysisStorageError:

            raise

        except (
            ValidationError,
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
        ) as exc:

            raise AnalysisStorageError(
                "Stored analysis failed validation.",
                code="CORRUPTED_ANALYSIS",
            ) from exc

    # ======================================
    # Duplicate JSON Key Protection
    # ======================================

    @staticmethod
    def _reject_duplicate_keys(
        pairs: list,
    ) -> dict:

        result = {}

        for key, value in pairs:

            if key in result:

                raise ValueError("Duplicate JSON key.")

            result[key] = value

        return result

    # ======================================
    # Invalid JSON Constant Protection
    # ======================================

    @staticmethod
    def _reject_invalid_constant(
        value: str,
    ) -> None:

        raise ValueError("Unsupported JSON numeric constant.")

    # ======================================
    # Atomic Analysis Writing
    # ======================================

    def _write_atomic(
        self,
        directory: Path,
        target: Path,
        payload: bytes,
    ) -> None:

        temporary_path = None

        try:

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=directory,
                prefix=".analysis-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(temporary_file.name)

                temporary_file.write(payload)

                temporary_file.flush()

                os.fsync(temporary_file.fileno())

            self._validate_target(
                target,
                allow_missing=True,
            )

            os.replace(
                temporary_path,
                target,
            )

        finally:

            if temporary_path is not None:

                try:

                    temporary_path.unlink(missing_ok=True)

                except OSError:

                    logger.warning(
                        "Unable to remove temporary " "analysis staging file."
                    )

    # ======================================
    # Bounded Analysis Reading
    # ======================================

    def _read_analysis_file(
        self,
        target: Path,
    ) -> bytes:

        previous_stat = target.lstat()

        flags = (
            os.O_RDONLY
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )

        descriptor = os.open(
            target,
            flags,
        )

        with os.fdopen(
            descriptor,
            "rb",
        ) as file:

            current_stat = os.fstat(file.fileno())

            if (
                not stat.S_ISREG(current_stat.st_mode)
                or current_stat.st_nlink != 1
                or not os.path.samestat(
                    previous_stat,
                    current_stat,
                )
            ):

                raise AnalysisStorageError(
                    "Analysis file changed unexpectedly.",
                    code="ANALYSIS_FILE_CHANGED",
                )

            if (
                current_stat.st_size <= 0
                or current_stat.st_size > self.MAX_ANALYSIS_SIZE_BYTES
            ):

                raise AnalysisStorageError(
                    "Analysis file exceeds permitted limits.",
                    code="ANALYSIS_SIZE_LIMIT",
                )

            payload = file.read(self.MAX_ANALYSIS_SIZE_BYTES + 1)

        if not payload or len(payload) > self.MAX_ANALYSIS_SIZE_BYTES:

            raise AnalysisStorageError(
                "Invalid analysis file content size.",
                code="INVALID_ANALYSIS_SIZE",
            )

        return payload
