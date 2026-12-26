"""
FlowDocs AI - Artifact Validation Service

Discovers and validates SAP CPI integration flows
from direct, nested and hybrid exports.

This service coordinates existing validators
without executing integration resources.
"""

import logging

from dataclasses import dataclass
from pathlib import Path

from app.security.artifact_validator import (
    ArtifactValidator,
    ArtifactValidationError,
    ValidatedArtifact,
)

from app.services.workspace_service import Workspace

from app.services.export_detection_service import (
    ExportDetectionService,
    ExportDetectionError,
    ExportType,
)

from app.services.nested_extraction_service import NestedExtractionResult

logger = logging.getLogger(__name__)


# ==========================================
# Service Exception
# ==========================================


class ArtifactValidationServiceError(Exception):
    """Raised when package artifact validation fails."""


# ==========================================
# Individual Validated Integration Flow
# ==========================================


@dataclass(frozen=True, slots=True)
class ValidatedIntegrationFlow:
    """A validated iFlow with its source information."""

    flow_id: str

    source_artifact_id: str | None

    source_root: Path

    relative_path: Path

    artifact: ValidatedArtifact

    @property
    def is_nested(self) -> bool:

        return self.source_artifact_id is not None

    @property
    def file_name(self) -> str:

        return self.artifact.file_name

    @property
    def file_path(self) -> Path:

        return self.artifact.file_path

    @property
    def has_warnings(self) -> bool:

        return self.artifact.has_warnings


# ==========================================
# Consolidated Validation Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ArtifactValidationResult:
    """Consolidated integration package information."""

    export_type: ExportType

    flows: tuple[ValidatedIntegrationFlow, ...]

    warnings: tuple[str, ...]

    @property
    def total_iflows(self) -> int:

        return len(self.flows)

    @property
    def direct_iflow_count(self) -> int:

        return sum(1 for flow in self.flows if not flow.is_nested)

    @property
    def nested_iflow_count(self) -> int:

        return sum(1 for flow in self.flows if flow.is_nested)

    @property
    def total_processes(self) -> int:

        return sum(flow.artifact.process_count for flow in self.flows)

    @property
    def total_subprocesses(self) -> int:

        return sum(flow.artifact.subprocess_count for flow in self.flows)

    @property
    def total_participants(self) -> int:

        return sum(flow.artifact.participant_count for flow in self.flows)

    @property
    def total_message_flows(self) -> int:

        return sum(flow.artifact.message_flow_count for flow in self.flows)

    @property
    def total_sequence_flows(self) -> int:

        return sum(flow.artifact.sequence_flow_count for flow in self.flows)

    @property
    def total_xml_elements(self) -> int:

        return sum(flow.artifact.xml_document.total_elements for flow in self.flows)

    @property
    def total_xml_attributes(self) -> int:

        return sum(flow.artifact.xml_document.total_attributes for flow in self.flows)

    @property
    def total_xml_bytes(self) -> int:

        return sum(flow.artifact.file_size_bytes for flow in self.flows)

    @property
    def has_multiple_iflows(self) -> bool:

        return self.total_iflows > 1

    @property
    def has_warnings(self) -> bool:

        return bool(self.warnings)

    @property
    def warning_count(self) -> int:

        return len(self.warnings)


# ==========================================
# Internal Artifact Candidate
# ==========================================


@dataclass(frozen=True, slots=True)
class _ArtifactCandidate:
    """Internal representation of a discovered iFlow."""

    file_path: Path

    source_root: Path

    source_artifact_id: str | None


# ==========================================
# Artifact Validation Service
# ==========================================


class ArtifactValidationService:
    """Coordinate integration artifact validation."""

    DEFAULT_MAX_IFLOWS = 100

    DEFAULT_MAX_TOTAL_XML_BYTES = 25 * 1024 * 1024

    DEFAULT_MAX_TOTAL_XML_ELEMENTS = 250000

    DEFAULT_MAX_TOTAL_XML_ATTRIBUTES = 500000

    def __init__(
        self,
        artifact_validator: ArtifactValidator,
        max_iflows: int = DEFAULT_MAX_IFLOWS,
        max_total_xml_bytes: int = (DEFAULT_MAX_TOTAL_XML_BYTES),
        max_total_xml_elements: int = (DEFAULT_MAX_TOTAL_XML_ELEMENTS),
        max_total_xml_attributes: int = (DEFAULT_MAX_TOTAL_XML_ATTRIBUTES),
    ):

        if not isinstance(artifact_validator, ArtifactValidator):

            raise ValueError("A valid ArtifactValidator is required.")

        limits = {
            "Maximum iFlows": max_iflows,
            "Maximum total XML bytes": (max_total_xml_bytes),
            "Maximum total XML elements": (max_total_xml_elements),
            "Maximum total XML attributes": (max_total_xml_attributes),
        }

        for name, value in limits.items():

            self._validate_positive_integer(value, name)

        self.artifact_validator = artifact_validator

        self.export_detection_service = ExportDetectionService()

        self.max_iflows = max_iflows

        self.max_total_xml_bytes = max_total_xml_bytes

        self.max_total_xml_elements = max_total_xml_elements

        self.max_total_xml_attributes = max_total_xml_attributes

    # ======================================
    # Configuration Validation
    # ======================================

    @staticmethod
    def _validate_positive_integer(value: int, name: str) -> None:

        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:

            raise ValueError(f"{name} must be a positive integer.")

    # ======================================
    # Main Validation Method
    # ======================================

    def validate(
        self, workspace: Workspace, extraction_result: NestedExtractionResult
    ) -> ArtifactValidationResult:
        """Validate all discovered integration flows."""

        try:

            # Validate workspace directories

            content_root = self._validate_workspace(workspace)

            # Validate extraction result

            self._validate_extraction_result(workspace, extraction_result)

            # Discover direct and nested iFlows

            candidates = self._discover_candidates(content_root, extraction_result)

            # Validate cumulative file limits

            self._validate_candidate_limits(candidates)

            # Validate individual integration flows

            flows = self._validate_candidates(candidates)

            # Collect non-blocking warnings

            warnings = self._collect_warnings(flows)

            result = ArtifactValidationResult(
                export_type=(extraction_result.export_type),
                flows=flows,
                warnings=warnings,
            )

            logger.info(
                "Artifact validation completed. "
                "iFlows: %d, "
                "Processes: %d, "
                "Subprocesses: %d, "
                "Warnings: %d",
                result.total_iflows,
                result.total_processes,
                result.total_subprocesses,
                result.warning_count,
            )

            return result

        except ArtifactValidationServiceError:

            raise

        except ArtifactValidationError as exc:

            logger.warning("Integration artifact rejected.")

            raise ArtifactValidationServiceError(
                "One or more integration flows " "failed artifact validation."
            ) from exc

        except ExportDetectionError as exc:

            logger.warning("Integration artifact discovery failed.")

            raise ArtifactValidationServiceError(
                "Unable to discover supported " "integration artifacts."
            ) from exc

        except (OSError, UnicodeError, RuntimeError, ValueError) as exc:

            logger.error("Artifact validation service failed.")

            raise ArtifactValidationServiceError(
                "Unable to safely validate " "integration artifacts."
            ) from exc

    # ======================================
    # Workspace Validation
    # ======================================

    def _validate_workspace(self, workspace: Workspace) -> Path:
        """Verify workspace directory structure."""

        if not isinstance(workspace, Workspace):

            raise ArtifactValidationServiceError("Invalid workspace.")

        root = self._validate_directory(workspace.root_path)

        expected_extracted = root / "extracted"

        if workspace.extracted_path != expected_extracted:

            raise ArtifactValidationServiceError(
                "Invalid extracted workspace location."
            )

        extracted = self._validate_directory(workspace.extracted_path)

        if extracted.parent != root:

            raise ArtifactValidationServiceError(
                "Extracted directory is outside " "the workspace."
            )

        content = self._validate_directory(extracted / "content")

        if content.parent != extracted:

            raise ArtifactValidationServiceError("Invalid content directory.")

        return content

    # ======================================
    # Directory Security Validation
    # ======================================

    @staticmethod
    def _validate_directory(directory: Path) -> Path:
        """Reject missing or redirected directories."""

        if not isinstance(directory, Path):

            raise ArtifactValidationServiceError("Invalid directory path.")

        if directory.is_symlink():

            raise ArtifactValidationServiceError("Symbolic links are not allowed.")

        if getattr(directory, "is_junction", lambda: False)():

            raise ArtifactValidationServiceError("Directory junctions are not allowed.")

        if not directory.is_dir():

            raise ArtifactValidationServiceError("Required directory is unavailable.")

        return directory.resolve(strict=True)

    # ======================================
    # Extraction Result Validation
    # ======================================

    def _validate_extraction_result(
        self, workspace: Workspace, extraction_result: NestedExtractionResult
    ) -> None:
        """Verify nested extraction result ownership."""

        if not isinstance(extraction_result, NestedExtractionResult):

            raise ArtifactValidationServiceError("Invalid nested extraction result.")

        if not isinstance(extraction_result.export_type, ExportType):

            raise ArtifactValidationServiceError("Invalid export type.")

        if not extraction_result.artifacts:

            if extraction_result.nested_root is not None:

                raise ArtifactValidationServiceError(
                    "Unexpected nested extraction root."
                )

            if extraction_result.export_type != ExportType.DIRECT_IFLOW:

                raise ArtifactValidationServiceError(
                    "Nested integration artifacts " "are missing."
                )

            return

        if extraction_result.export_type == ExportType.DIRECT_IFLOW:

            raise ArtifactValidationServiceError(
                "Unexpected nested artifacts " "in a direct export."
            )

        expected_root = workspace.extracted_path / "nested"

        if extraction_result.nested_root != expected_root:

            raise ArtifactValidationServiceError(
                "Nested extraction belongs to " "an unexpected workspace."
            )

        nested_root = self._validate_directory(expected_root)

        if nested_root.parent != (workspace.extracted_path.resolve(strict=True)):

            raise ArtifactValidationServiceError("Invalid nested directory location.")

        for index, artifact in enumerate(extraction_result.artifacts, start=1):

            expected_id = f"artifact-{index:04d}"

            if artifact.artifact_id != expected_id:

                raise ArtifactValidationServiceError("Unexpected artifact identifier.")

            expected_directory = nested_root / expected_id

            if artifact.extracted_path != expected_directory:

                raise ArtifactValidationServiceError("Invalid artifact directory.")

            resolved_directory = self._validate_directory(artifact.extracted_path)

            if resolved_directory.parent != nested_root:

                raise ArtifactValidationServiceError(
                    "Artifact directory is outside " "the nested extraction root."
                )

    # ======================================
    # Integration Flow Discovery
    # ======================================

    def _discover_candidates(
        self, content_root: Path, extraction_result: NestedExtractionResult
    ) -> tuple[_ArtifactCandidate, ...]:
        """Discover all supported iFlow candidates."""

        candidates = []

        registered_paths = set()

        detection = self.export_detection_service.detect(content_root)

        if detection.export_type != (extraction_result.export_type):

            raise ArtifactValidationServiceError(
                "Export structure has changed " "since extraction."
            )

        expected_sources = tuple(
            artifact.source_path for artifact in extraction_result.artifacts
        )

        if detection.nested_archives != expected_sources:

            raise ArtifactValidationServiceError(
                "Nested artifact sources do not " "match the extracted package."
            )

        # Discover direct integration flows

        for file_path in detection.iflow_files:

            candidate = self._create_candidate(
                file_path=file_path,
                source_root=content_root,
                source_artifact_id=None,
                registered_paths=registered_paths,
            )

            candidates.append(candidate)

        # Discover nested integration flows

        for artifact in extraction_result.artifacts:

            artifact_root = artifact.extracted_path.resolve(strict=True)

            nested_detection = self.export_detection_service.detect(artifact_root)

            if nested_detection.has_nested_archives:

                raise ArtifactValidationServiceError(
                    "Additional nested archive levels " "are not supported."
                )

            if not nested_detection.iflow_files:

                raise ArtifactValidationServiceError(
                    "A nested artifact contains " "no integration flows."
                )

            for file_path in nested_detection.iflow_files:

                candidate = self._create_candidate(
                    file_path=file_path,
                    source_root=artifact_root,
                    source_artifact_id=(artifact.artifact_id),
                    registered_paths=registered_paths,
                )

                candidates.append(candidate)

        if not candidates:

            raise ArtifactValidationServiceError(
                "No integration flows were discovered."
            )

        return tuple(candidates)

    # ======================================
    # Individual Candidate Validation
    # ======================================

    @staticmethod
    def _create_candidate(
        file_path: Path,
        source_root: Path,
        source_artifact_id: str | None,
        registered_paths: set[Path],
    ) -> _ArtifactCandidate:
        """Validate individual iFlow file locations."""

        if not isinstance(file_path, Path):

            raise ArtifactValidationServiceError("Invalid integration flow path.")

        if file_path.is_symlink():

            raise ArtifactValidationServiceError("Symbolic links are not allowed.")

        if not file_path.is_file():

            raise ArtifactValidationServiceError(
                "Integration flow file is unavailable."
            )

        resolved_path = file_path.resolve(strict=True)

        if not resolved_path.is_relative_to(source_root):

            raise ArtifactValidationServiceError(
                "Integration flow is outside " "its artifact directory."
            )

        if resolved_path.suffix.casefold() != ".iflw":

            raise ArtifactValidationServiceError("Invalid integration flow extension.")

        if resolved_path in registered_paths:

            raise ArtifactValidationServiceError(
                "Duplicate integration flow " "path detected."
            )

        registered_paths.add(resolved_path)

        return _ArtifactCandidate(
            file_path=resolved_path,
            source_root=source_root,
            source_artifact_id=source_artifact_id,
        )

    # ======================================
    # Cumulative File Limit Validation
    # ======================================

    def _validate_candidate_limits(
        self, candidates: tuple[_ArtifactCandidate, ...]
    ) -> None:
        """Check package limits before XML parsing."""

        if len(candidates) > self.max_iflows:

            raise ArtifactValidationServiceError(
                "The package exceeds the maximum " "number of integration flows."
            )

        total_bytes = 0

        for candidate in candidates:

            file_size = candidate.file_path.stat().st_size

            if file_size <= 0:

                raise ArtifactValidationServiceError(
                    "An integration flow file is empty."
                )

            total_bytes += file_size

            if total_bytes > self.max_total_xml_bytes:

                raise ArtifactValidationServiceError(
                    "The package exceeds the cumulative " "XML file size limit."
                )

    # ======================================
    # Individual Artifact Validation
    # ======================================

    def _validate_candidates(
        self, candidates: tuple[_ArtifactCandidate, ...]
    ) -> tuple[ValidatedIntegrationFlow, ...]:
        """Validate each discovered integration flow."""

        validated_flows = []

        total_elements = 0

        total_attributes = 0

        total_bytes = 0

        for index, candidate in enumerate(candidates, start=1):

            flow_id = f"iflow-{index:04d}"

            validated_artifact = self.artifact_validator.validate(candidate.file_path)

            xml_document = validated_artifact.xml_document

            total_elements += xml_document.total_elements

            total_attributes += xml_document.total_attributes

            total_bytes += validated_artifact.file_size_bytes

            if total_elements > (self.max_total_xml_elements):

                raise ArtifactValidationServiceError(
                    "The package exceeds the cumulative " "XML element limit."
                )

            if total_attributes > (self.max_total_xml_attributes):

                raise ArtifactValidationServiceError(
                    "The package exceeds the cumulative " "XML attribute limit."
                )

            if total_bytes > self.max_total_xml_bytes:

                raise ArtifactValidationServiceError(
                    "The package exceeds the cumulative " "XML file size limit."
                )

            relative_path = validated_artifact.file_path.relative_to(
                candidate.source_root
            )

            flow = ValidatedIntegrationFlow(
                flow_id=flow_id,
                source_artifact_id=(candidate.source_artifact_id),
                source_root=candidate.source_root,
                relative_path=relative_path,
                artifact=validated_artifact,
            )

            validated_flows.append(flow)

        return tuple(validated_flows)

    # ======================================
    # Warning Collection
    # ======================================

    @staticmethod
    def _collect_warnings(
        flows: tuple[ValidatedIntegrationFlow, ...],
    ) -> tuple[str, ...]:
        """Collect warnings with individual flow IDs."""

        warnings = []

        for flow in flows:

            for warning in flow.artifact.warnings:

                warnings.append(f"{flow.flow_id}: {warning}")

        return tuple(warnings)
