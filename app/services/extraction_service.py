"""
FlowDocs AI - Secure ZIP Extraction Service

Extracts validated ZIP archives into isolated
temporary workspaces with runtime security checks.
"""

import logging
import shutil
import tempfile
import zlib

from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile, LargeZipFile, ZipFile, ZipInfo

from app.security.zip_validator import ZipValidator, ZipValidationError

from app.services.workspace_service import Workspace

logger = logging.getLogger(__name__)


# ==========================================
# Extraction Exception
# ==========================================


class ExtractionError(Exception):
    """Raised when secure ZIP extraction fails."""


# ==========================================
# Extraction Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Information about extracted resources."""

    extracted_path: Path

    total_files: int

    total_directories: int

    total_extracted_bytes: int


# ==========================================
# Secure Extraction Service
# ==========================================


class ExtractionService:
    """Perform controlled ZIP archive extraction."""

    CHUNK_SIZE = 64 * 1024

    def __init__(self, zip_validator: ZipValidator):

        if not isinstance(zip_validator, ZipValidator):

            raise ValueError("A valid ZipValidator is required.")

        self.zip_validator = zip_validator

    # ======================================
    # Main Extraction Method
    # ======================================

    def extract(self, archive_path: Path, workspace: Workspace) -> ExtractionResult:
        """Extract a ZIP into an isolated workspace."""

        archive_path = Path(archive_path)

        staging_path = None

        try:

            self._validate_workspace(workspace)

            self._validate_archive_location(archive_path, workspace)

            destination = workspace.extracted_path / "content"

            if destination.exists() or destination.is_symlink():

                raise ExtractionError("Extraction destination already exists.")

            with ZipFile(archive_path, "r") as archive:

                validated_archive = self.zip_validator.validate_open_archive(archive)

                staging_path = Path(
                    tempfile.mkdtemp(prefix="staging-", dir=workspace.extracted_path)
                ).resolve()

                total_files = 0

                total_extracted_bytes = 0

                for entry in archive.infolist():

                    target_path = self._get_safe_destination(staging_path, entry)

                    if entry.is_dir():

                        target_path.mkdir(mode=0o700, parents=True, exist_ok=True)

                        continue

                    target_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

                    extracted_bytes = self._extract_file(
                        archive=archive,
                        entry=entry,
                        target_path=target_path,
                        current_total=total_extracted_bytes,
                    )

                    total_files += 1

                    total_extracted_bytes += extracted_bytes

                if total_files != validated_archive.total_files:

                    raise ExtractionError("Extracted file count mismatch.")

                if total_extracted_bytes != validated_archive.total_extracted_bytes:

                    raise ExtractionError("Extracted archive size mismatch.")

            total_directories = sum(
                1 for path in staging_path.rglob("*") if path.is_dir()
            )

            staging_path.rename(destination)

            staging_path = None

            logger.info(
                "ZIP extraction completed successfully. "
                "Files: %d, Extracted bytes: %d",
                total_files,
                total_extracted_bytes,
            )

            return ExtractionResult(
                extracted_path=destination,
                total_files=total_files,
                total_directories=total_directories,
                total_extracted_bytes=total_extracted_bytes,
            )

        except ZipValidationError as exc:

            logger.warning("Archive security validation failed.")

            raise ExtractionError("ZIP archive failed security validation.") from exc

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

            logger.error("Secure ZIP extraction failed.")

            raise ExtractionError("Unable to extract ZIP archive.") from exc

        finally:

            if staging_path is not None:

                self._cleanup_staging_directory(staging_path)

    # ======================================
    # Validate Workspace
    # ======================================

    @staticmethod
    def _validate_workspace(workspace: Workspace) -> None:
        """Verify workspace directories."""

        if not isinstance(workspace, Workspace):

            raise ExtractionError("Invalid workspace.")

        root_path = workspace.root_path

        if not root_path.is_dir() or root_path.is_symlink():

            raise ExtractionError("Workspace directory is unavailable.")

        expected_directories = (
            (workspace.uploads_path, "uploads"),
            (workspace.extracted_path, "extracted"),
        )

        for directory, expected_name in expected_directories:

            if (
                not directory.is_dir()
                or directory.is_symlink()
                or directory != root_path / expected_name
                or directory.resolve().parent != root_path.resolve()
            ):

                raise ExtractionError("Unsafe workspace directory.")

    # ======================================
    # Validate Archive Location
    # ======================================

    @staticmethod
    def _validate_archive_location(archive_path: Path, workspace: Workspace) -> None:
        """Allow archives from the uploads directory only."""

        if not archive_path.is_file() or archive_path.is_symlink():

            raise ExtractionError("Uploaded archive is unavailable.")

        if archive_path.resolve().parent != workspace.uploads_path.resolve():

            raise ExtractionError("Archive is outside the upload directory.")

        if archive_path.suffix.lower() != ".zip":

            raise ExtractionError("Only ZIP archives can be extracted.")

    # ======================================
    # Verify Destination Path
    # ======================================

    @staticmethod
    def _get_safe_destination(extraction_root: Path, entry: ZipInfo) -> Path:
        """Keep extracted files inside the staging directory."""

        root = extraction_root.resolve()

        target = root.joinpath(*entry.filename.rstrip("/").split("/"))

        resolved_target = target.resolve()

        if resolved_target == root or not resolved_target.is_relative_to(root):

            raise ExtractionError("Unsafe extraction destination detected.")

        if target.is_symlink():

            raise ExtractionError("Symbolic link destination detected.")

        return resolved_target

    # ======================================
    # Extract Individual File
    # ======================================

    def _extract_file(
        self, archive: ZipFile, entry: ZipInfo, target_path: Path, current_total: int
    ) -> int:
        """Extract a file using bounded chunks."""

        extracted_bytes = 0

        max_file_size = self.zip_validator.max_single_file_size_bytes

        max_total_size = self.zip_validator.max_extracted_size_bytes

        max_ratio = self.zip_validator.max_compression_ratio

        with archive.open(entry, "r") as source:

            with target_path.open("xb") as destination:

                while True:

                    chunk = source.read(self.CHUNK_SIZE)

                    if not chunk:

                        break

                    extracted_bytes += len(chunk)

                    if extracted_bytes > max_file_size:

                        raise ExtractionError(
                            "Individual extracted file " "exceeds the size limit."
                        )

                    if current_total + extracted_bytes > max_total_size:

                        raise ExtractionError(
                            "Total extracted size " "exceeds the permitted limit."
                        )

                    if extracted_bytes > entry.file_size:

                        raise ExtractionError(
                            "Extracted file exceeds " "its declared size."
                        )

                    if extracted_bytes > entry.compress_size * max_ratio:

                        raise ExtractionError("Runtime compression ratio " "exceeded.")

                    destination.write(chunk)

        if extracted_bytes != entry.file_size:

            raise ExtractionError("Extracted file size mismatch.")

        return extracted_bytes

    # ======================================
    # Cleanup Failed Extraction
    # ======================================

    @staticmethod
    def _cleanup_staging_directory(staging_path: Path) -> None:
        """Remove incomplete extraction resources."""

        try:

            if staging_path.exists() and not staging_path.is_symlink():

                shutil.rmtree(staging_path)

        except OSError:

            logger.error("Failed to clean incomplete " "extraction directory.")
