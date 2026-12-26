"""
FlowDocs AI - Secure Nested Extraction Service

Securely extracts nested SAP CPI package artifacts
using cumulative security limits and isolated
artifact directories.

Security responsibilities:
- Validate nested archive locations.
- Enforce cumulative archive entry limits.
- Enforce cumulative extracted byte limits.
- Enforce cumulative compression ratio limits.
- Isolate individual integration artifacts.
- Prevent recursive archive extraction.
- Clean up incomplete extraction directories.
"""

import logging
import shutil
import tempfile
import zlib

from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, LargeZipFile, ZipFile

from app.security.zip_validator import (
    ZipValidator,
    ZipValidationError,
)

from app.security.extraction_budget import (
    ExtractionBudget,
    ExtractionBudgetError,
    ExtractionBudgetState,
)

from app.services.extraction_service import (
    ExtractionService,
    ExtractionError,
)

from app.services.export_detection_service import (
    ExportDetectionService,
    ExportDetectionError,
    ExportType,
)

from app.services.workspace_service import Workspace

logger = logging.getLogger(__name__)


# ==========================================
# Nested Extraction Exception
# ==========================================


class NestedExtractionError(Exception):
    """Raised when nested extraction fails."""


# ==========================================
# Extracted Artifact
# ==========================================


@dataclass(frozen=True, slots=True)
class ExtractedArtifact:
    """Information about an extracted artifact."""

    artifact_id: str

    source_path: Path

    extracted_path: Path

    total_entries: int

    total_files: int

    total_directories: int

    total_extracted_bytes: int


# ==========================================
# Nested Extraction Result
# ==========================================


@dataclass(frozen=True, slots=True)
class NestedExtractionResult:
    """Result of secure nested extraction."""

    export_type: ExportType

    nested_root: Path | None

    artifacts: tuple[ExtractedArtifact, ...]

    budget_state: ExtractionBudgetState

    @property
    def artifact_count(self) -> int:

        return len(self.artifacts)

    @property
    def has_nested_artifacts(self) -> bool:

        return bool(self.artifacts)

    @property
    def total_nested_files(self) -> int:

        return sum(artifact.total_files for artifact in self.artifacts)

    @property
    def total_nested_extracted_bytes(self) -> int:

        return sum(artifact.total_extracted_bytes for artifact in self.artifacts)


# ==========================================
# Nested Extraction Service
# ==========================================


class NestedExtractionService:
    """Securely extract SAP CPI package artifacts."""

    NESTED_DIRECTORY_NAME = "nested"

    NESTED_ARCHIVE_SUFFIX = "_content"

    # ======================================
    # Initialization
    # ======================================

    def __init__(
        self,
        zip_validator: ZipValidator,
    ) -> None:

        if not isinstance(
            zip_validator,
            ZipValidator,
        ):

            raise ValueError("A valid ZipValidator is required.")

        self.zip_validator = zip_validator

        self.extraction_service = ExtractionService(zip_validator)

        self.export_detection_service = ExportDetectionService()

    # ======================================
    # Main Extraction Method
    # ======================================

    def extract(
        self,
        archive_path: Path,
        workspace: Workspace,
    ) -> NestedExtractionResult:
        """Extract nested artifacts from a workspace."""

        staging_path = None

        try:

            if not isinstance(archive_path, Path):

                raise NestedExtractionError("Invalid archive path.")

            # Validate workspace

            self.extraction_service._validate_workspace(workspace)

            # Validate original archive location

            self.extraction_service._validate_archive_location(
                archive_path,
                workspace,
            )

            # Validate extracted content directory

            content_path = self._validate_content_directory(workspace)

            # Identify SAP CPI export structure

            detection_result = self.export_detection_service.detect(content_path)

            # Initialize cumulative security budget

            budget = self._initialize_budget(archive_path)

            # Identify incomplete or invalid
            # nested package resources

            self._validate_nested_candidates(
                content_path,
                detection_result.nested_archives,
            )

            # Direct iFlow exports do not require
            # additional extraction

            if not detection_result.has_nested_archives:

                logger.info("No nested artifacts detected.")

                return NestedExtractionResult(
                    export_type=detection_result.export_type,
                    nested_root=None,
                    artifacts=(),
                    budget_state=budget.snapshot(),
                )

            # Prepare final destination

            destination = workspace.extracted_path / self.NESTED_DIRECTORY_NAME

            if destination.exists() or destination.is_symlink():

                raise NestedExtractionError(
                    "Nested extraction destination " "already exists."
                )

            # Create isolated staging directory

            staging_path = Path(
                tempfile.mkdtemp(
                    prefix="nested-staging-",
                    dir=workspace.extracted_path,
                )
            ).resolve()

            extracted_artifacts = []

            # Process nested archives sequentially

            for index, nested_archive in enumerate(
                detection_result.nested_archives,
                start=1,
            ):

                self._validate_nested_archive_location(
                    nested_archive,
                    content_path,
                )

                artifact_id = f"artifact-{index:04d}"

                artifact_directory = staging_path / artifact_id

                artifact_directory.mkdir(
                    mode=0o700,
                    exist_ok=False,
                )

                artifact = self._extract_nested_archive(
                    archive_path=nested_archive,
                    artifact_id=artifact_id,
                    artifact_directory=artifact_directory,
                    final_directory=destination / artifact_id,
                    budget=budget,
                )

                extracted_artifacts.append(artifact)

            # Publish only after successful extraction
            # of every nested artifact

            staging_path.rename(destination)

            staging_path = None

            logger.info(
                "Nested extraction completed. "
                "Artifacts: %d, "
                "Cumulative entries: %d, "
                "Cumulative bytes: %d",
                len(extracted_artifacts),
                budget.used_entries,
                budget.used_extracted_bytes,
            )

            return NestedExtractionResult(
                export_type=detection_result.export_type,
                nested_root=destination,
                artifacts=tuple(extracted_artifacts),
                budget_state=budget.snapshot(),
            )

        except NestedExtractionError:

            raise

        except ExtractionBudgetError as exc:

            logger.warning("Cumulative extraction limit exceeded.")

            raise NestedExtractionError(
                "The integration package exceeds " "the cumulative extraction limits."
            ) from exc

        except ZipValidationError as exc:

            logger.warning("Nested archive security validation failed.")

            raise NestedExtractionError("Archive security validation failed.") from exc

        except ExportDetectionError as exc:

            logger.warning("SAP CPI export detection failed.")

            raise NestedExtractionError(
                "Unable to identify a supported " "SAP CPI export."
            ) from exc

        except ExtractionError as exc:

            logger.warning("Secure nested extraction failed.")

            raise NestedExtractionError(
                "Unable to safely extract " "the integration artifact."
            ) from exc

        except (
            BadZipFile,
            LargeZipFile,
            OSError,
            EOFError,
            RuntimeError,
            UnicodeError,
            zlib.error,
            NotImplementedError,
        ) as exc:

            logger.error("Nested archive processing failed.")

            raise NestedExtractionError(
                "Unable to process nested " "integration artifacts."
            ) from exc

        finally:

            if staging_path is not None:

                self._cleanup_staging_directory(staging_path)

    # ======================================
    # Initialize Cumulative Security Budget
    # ======================================

    def _initialize_budget(
        self,
        archive_path: Path,
    ) -> ExtractionBudget:
        """
        Include original ZIP usage in the budget.

        Apply the stricter of:
        - Configured maximum extraction size.
        - Original ZIP size multiplied by the
          configured maximum compression ratio.
        """

        # Validate the original ZIP archive

        original_archive = self.zip_validator.validate(archive_path)

        # Obtain actual original archive size

        original_archive_size = archive_path.stat().st_size

        if original_archive_size <= 0:

            raise NestedExtractionError("Original archive size is invalid.")

        # Calculate dynamic extraction limit

        effective_extraction_limit = self._calculate_effective_extraction_limit(
            original_archive_size
        )

        # Create independent cumulative budget

        budget = ExtractionBudget(
            max_entries=(self.zip_validator.max_entries),
            max_extracted_size_bytes=(effective_extraction_limit),
        )

        # Include original archive extraction usage

        budget.consume(
            entries=original_archive.total_entries,
            extracted_bytes=(original_archive.total_extracted_bytes),
        )

        logger.info("Cumulative extraction budget initialized.")

        return budget

    # ======================================
    # Calculate Effective Extraction Limit
    # ======================================

    def _calculate_effective_extraction_limit(
        self,
        original_archive_size: int,
    ) -> int:
        """
        Calculate the maximum cumulative extraction
        size allowed for the original uploaded ZIP.

        Uses integer multiplication to avoid
        floating-point precision issues.
        """

        if (
            isinstance(original_archive_size, bool)
            or not isinstance(original_archive_size, int)
            or original_archive_size <= 0
        ):

            raise NestedExtractionError("Original archive size is invalid.")

        configured_size_limit = self.zip_validator.max_extracted_size_bytes

        configured_ratio_limit = self.zip_validator.max_compression_ratio

        ratio_based_size_limit = original_archive_size * configured_ratio_limit

        effective_limit = min(
            configured_size_limit,
            ratio_based_size_limit,
        )

        return effective_limit

    # ======================================
    # Validate Extracted Content Directory
    # ======================================

    @staticmethod
    def _validate_content_directory(
        workspace: Workspace,
    ) -> Path:
        """Verify the original extraction directory."""

        content_path = workspace.extracted_path / "content"

        if not content_path.is_dir() or content_path.is_symlink():

            raise NestedExtractionError(
                "Extracted content directory " "is unavailable."
            )

        # Reject Windows directory junctions

        is_junction = getattr(
            content_path,
            "is_junction",
            None,
        )

        if is_junction and is_junction():

            raise NestedExtractionError("Directory junctions are not allowed.")

        resolved_content = content_path.resolve(strict=True)

        if resolved_content.parent != workspace.extracted_path.resolve():

            raise NestedExtractionError("Unsafe extracted content directory.")

        return resolved_content

    # ======================================
    # Validate Nested Archive Candidates
    # ======================================

    def _validate_nested_candidates(
        self,
        content_path: Path,
        nested_archives: tuple[Path, ...],
    ) -> None:
        """Reject invalid _content archive candidates."""

        detected_archives = set(nested_archives)

        for resource in content_path.rglob("*"):

            if not resource.name.casefold().endswith(self.NESTED_ARCHIVE_SUFFIX):

                continue

            if resource.is_symlink():

                raise NestedExtractionError(
                    "Symbolic link resources " "are not allowed."
                )

            if resource.is_file():

                if resource.resolve() not in detected_archives:

                    raise NestedExtractionError(
                        "Invalid nested package " "archive detected."
                    )

    # ======================================
    # Validate Nested Archive Location
    # ======================================

    def _validate_nested_archive_location(
        self,
        archive_path: Path,
        content_path: Path,
    ) -> None:
        """Allow nested archives inside content only."""

        if not archive_path.is_file() or archive_path.is_symlink():

            raise NestedExtractionError("Nested archive is unavailable.")

        resolved_archive = archive_path.resolve(strict=True)

        if not resolved_archive.is_relative_to(content_path):

            raise NestedExtractionError(
                "Nested archive is outside " "the extraction directory."
            )

        if not archive_path.name.casefold().endswith(self.NESTED_ARCHIVE_SUFFIX):

            raise NestedExtractionError("Unsupported nested archive name.")

        archive_size = archive_path.stat().st_size

        if archive_size <= 0:

            raise NestedExtractionError("Nested archive is empty.")

        if archive_size > self.zip_validator.max_single_file_size_bytes:

            raise NestedExtractionError(
                "Nested archive exceeds " "the permitted file size."
            )

    # ======================================
    # Extract Individual Nested Archive
    # ======================================

    def _extract_nested_archive(
        self,
        archive_path: Path,
        artifact_id: str,
        artifact_directory: Path,
        final_directory: Path,
        budget: ExtractionBudget,
    ) -> ExtractedArtifact:
        """Extract a single validated nested archive."""

        with ZipFile(archive_path, "r") as archive:

            # Validate archive using existing
            # ZIP security validator

            validated_archive = self.zip_validator.validate_open_archive(archive)

            # Verify remaining cumulative limits
            # before writing extracted files

            budget.check_available(
                entries=validated_archive.total_entries,
                extracted_bytes=(validated_archive.total_extracted_bytes),
            )

            total_files = 0

            total_extracted_bytes = 0

            for entry in archive.infolist():

                # Reuse existing path security checks

                target_path = self.extraction_service._get_safe_destination(
                    artifact_directory,
                    entry,
                )

                if entry.is_dir():

                    target_path.mkdir(
                        mode=0o700,
                        parents=True,
                        exist_ok=True,
                    )

                    continue

                # Recheck remaining effective budget
                # before extracting the next file

                budget.check_available(
                    entries=0,
                    extracted_bytes=(total_extracted_bytes + entry.file_size),
                )

                target_path.parent.mkdir(
                    mode=0o700,
                    parents=True,
                    exist_ok=True,
                )

                # Reuse existing chunk-based
                # extraction security checks

                extracted_bytes = self.extraction_service._extract_file(
                    archive=archive,
                    entry=entry,
                    target_path=target_path,
                    current_total=(budget.used_extracted_bytes + total_extracted_bytes),
                )

                total_files += 1

                total_extracted_bytes += extracted_bytes

                # Verify actual cumulative usage
                # after each extracted file

                budget.check_available(
                    entries=0,
                    extracted_bytes=total_extracted_bytes,
                )

            # Verify actual extracted file count

            if total_files != validated_archive.total_files:

                raise NestedExtractionError("Nested archive file count mismatch.")

            # Verify actual extracted byte count

            if total_extracted_bytes != validated_archive.total_extracted_bytes:

                raise NestedExtractionError(
                    "Nested archive extracted " "size mismatch."
                )

            # Record successful extraction usage

            budget.consume(
                entries=validated_archive.total_entries,
                extracted_bytes=total_extracted_bytes,
            )

            total_directories = sum(
                1 for path in artifact_directory.rglob("*") if path.is_dir()
            )

            logger.info(
                "Nested artifact extracted. "
                "Artifact ID: %s, "
                "Files: %d, "
                "Extracted bytes: %d",
                artifact_id,
                total_files,
                total_extracted_bytes,
            )

            return ExtractedArtifact(
                artifact_id=artifact_id,
                source_path=archive_path,
                extracted_path=final_directory,
                total_entries=validated_archive.total_entries,
                total_files=total_files,
                total_directories=total_directories,
                total_extracted_bytes=total_extracted_bytes,
            )

    # ======================================
    # Cleanup Failed Nested Extraction
    # ======================================

    @staticmethod
    def _cleanup_staging_directory(
        staging_path: Path,
    ) -> None:
        """Remove incomplete nested extraction data."""

        try:

            if staging_path.exists() and not staging_path.is_symlink():

                shutil.rmtree(staging_path)

        except OSError:

            logger.error("Failed to clean incomplete " "nested extraction directory.")
