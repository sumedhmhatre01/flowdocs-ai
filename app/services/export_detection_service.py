"""
FlowDocs AI - SAP CPI Export Detection Service

Dynamically identifies direct iFlow exports
and integration package exports.

Does not execute scripts or extract nested archives.
"""

import logging

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from zipfile import is_zipfile

logger = logging.getLogger(__name__)


# ==========================================
# Export Detection Exception
# ==========================================


class ExportDetectionError(Exception):
    """Raised when export detection fails."""


# ==========================================
# Export Types
# ==========================================


class ExportType(str, Enum):
    """Supported SAP CPI export structures."""

    DIRECT_IFLOW = "direct_iflow"

    INTEGRATION_PACKAGE = "integration_package"

    HYBRID_EXPORT = "hybrid_export"


# ==========================================
# Export Detection Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ExportDetectionResult:
    """Detected export structure and resources."""

    export_type: ExportType

    root_path: Path

    iflow_files: tuple[Path, ...]

    nested_archives: tuple[Path, ...]

    manifest_files: tuple[Path, ...]

    project_files: tuple[Path, ...]

    parameter_files: tuple[Path, ...]

    total_files: int

    @property
    def iflow_count(self) -> int:

        return len(self.iflow_files)

    @property
    def nested_archive_count(self) -> int:

        return len(self.nested_archives)

    @property
    def has_nested_archives(self) -> bool:

        return bool(self.nested_archives)

    @property
    def has_multiple_iflows(self) -> bool:

        return self.iflow_count > 1


# ==========================================
# Export Detection Service
# ==========================================


class ExportDetectionService:
    """Detect SAP CPI export structures."""

    NESTED_ARCHIVE_SUFFIX = "_content"

    IFLOW_EXTENSION = ".iflw"

    PARAMETER_EXTENSIONS = frozenset({".prop", ".propdef"})

    # ======================================
    # Main Detection Method
    # ======================================

    def detect(self, extracted_path: Path) -> ExportDetectionResult:
        """Detect the extracted archive structure."""

        try:

            root_path = self._validate_root(extracted_path)

            files = self._discover_files(root_path)

            iflow_files = []

            nested_archives = []

            manifest_files = []

            project_files = []

            parameter_files = []

            for file_path in files:

                filename = file_path.name.casefold()

                extension = file_path.suffix.casefold()

                # Detect integration flow resources

                if extension == self.IFLOW_EXTENSION:

                    iflow_files.append(file_path)

                # Detect nested package artifacts

                elif filename.endswith(self.NESTED_ARCHIVE_SUFFIX):

                    if self._is_nested_archive(file_path):

                        nested_archives.append(file_path)

                # Detect manifest resources

                elif filename == "manifest.mf":

                    manifest_files.append(file_path)

                # Detect project resources

                elif filename == ".project":

                    project_files.append(file_path)

                # Detect parameter resources

                elif extension in self.PARAMETER_EXTENSIONS:

                    parameter_files.append(file_path)

            export_type = self._determine_export_type(
                iflow_files=iflow_files, nested_archives=nested_archives
            )

            result = ExportDetectionResult(
                export_type=export_type,
                root_path=root_path,
                iflow_files=tuple(iflow_files),
                nested_archives=tuple(nested_archives),
                manifest_files=tuple(manifest_files),
                project_files=tuple(project_files),
                parameter_files=tuple(parameter_files),
                total_files=len(files),
            )

            logger.info(
                "Export structure detected. "
                "Type: %s, Direct iFlows: %d, "
                "Nested archives: %d",
                result.export_type.value,
                result.iflow_count,
                result.nested_archive_count,
            )

            return result

        except OSError as exc:

            logger.error("Unable to inspect extracted resources.")

            raise ExportDetectionError(
                "Unable to inspect the extracted archive."
            ) from exc

    # ======================================
    # Validate Extraction Root
    # ======================================

    @staticmethod
    def _validate_root(extracted_path: Path) -> Path:
        """Verify the extraction directory."""

        if not isinstance(extracted_path, Path):

            raise ExportDetectionError("Invalid extraction path.")

        if extracted_path.is_symlink():

            raise ExportDetectionError("Symbolic link directories are not allowed.")

        if not extracted_path.is_dir():

            raise ExportDetectionError("Extraction directory is unavailable.")

        return extracted_path.resolve(strict=True)

    # ======================================
    # Discover Extracted Resources
    # ======================================

    def _discover_files(self, root_path: Path) -> tuple[Path, ...]:
        """Discover files inside the extraction root."""

        discovered_files = []

        pending_directories = [root_path]

        while pending_directories:

            current_directory = pending_directories.pop()

            for resource in current_directory.iterdir():

                if resource.is_symlink():

                    raise ExportDetectionError("Symbolic links are not allowed.")

                is_junction = getattr(resource, "is_junction", None)

                if is_junction and is_junction():

                    raise ExportDetectionError("Directory junctions are not allowed.")

                resolved_resource = resource.resolve(strict=True)

                if not resolved_resource.is_relative_to(root_path):

                    raise ExportDetectionError(
                        "Resource is outside the " "extraction directory."
                    )

                if resource.is_dir():

                    pending_directories.append(resolved_resource)

                elif resource.is_file():

                    discovered_files.append(resolved_resource)

                else:

                    raise ExportDetectionError("Unsupported filesystem resource.")

        if not discovered_files:

            raise ExportDetectionError("The extracted archive contains no files.")

        return tuple(
            sorted(
                discovered_files,
                key=lambda path: (path.relative_to(root_path).as_posix().casefold()),
            )
        )

    # ======================================
    # Nested Archive Detection
    # ======================================

    @staticmethod
    def _is_nested_archive(file_path: Path) -> bool:
        """Identify ZIP-based package resources."""

        if not file_path.is_file():

            return False

        if file_path.is_symlink():

            return False

        if file_path.stat().st_size == 0:

            return False

        return is_zipfile(file_path)

    # ======================================
    # Determine Export Type
    # ======================================

    @staticmethod
    def _determine_export_type(
        iflow_files: list[Path], nested_archives: list[Path]
    ) -> ExportType:
        """Classify the detected export structure."""

        has_iflows = bool(iflow_files)

        has_nested_archives = bool(nested_archives)

        if has_iflows and has_nested_archives:

            return ExportType.HYBRID_EXPORT

        if has_iflows:

            return ExportType.DIRECT_IFLOW

        if has_nested_archives:

            return ExportType.INTEGRATION_PACKAGE

        raise ExportDetectionError(
            "No supported SAP CPI integration " "artifacts were detected."
        )
