"""
FlowDocs AI - ZIP Archive Security Validator

Validates ZIP archive metadata and entry paths
before secure extraction.
"""

import logging
import re
import stat
import unicodedata

from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from zipfile import BadZipFile, LargeZipFile, ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED

logger = logging.getLogger(__name__)


# ==========================================
# ZIP Validation Exception
# ==========================================


class ZipValidationError(Exception):
    """Raised when ZIP archive validation fails."""


# ==========================================
# ZIP Validation Result
# ==========================================


@dataclass(frozen=True, slots=True)
class ValidatedArchive:
    """Validated ZIP archive information."""

    total_entries: int

    total_files: int

    total_directories: int

    total_compressed_bytes: int

    total_extracted_bytes: int


# ==========================================
# ZIP Archive Validator
# ==========================================


class ZipValidator:
    """Validate ZIP archive security restrictions."""

    ALLOWED_COMPRESSION_METHODS = frozenset({ZIP_STORED, ZIP_DEFLATED})

    MAX_PATH_LENGTH = 1024

    MAX_PATH_DEPTH = 30

    MAX_COMPONENT_LENGTH = 255

    RESERVED_NAMES = frozenset(
        {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            "CONIN$",
            "CONOUT$",
            *(f"COM{i}" for i in range(10)),
            *(f"LPT{i}" for i in range(10)),
        }
    )

    def __init__(
        self,
        max_entries: int,
        max_extracted_size_bytes: int,
        max_single_file_size_bytes: int,
        max_compression_ratio: int,
    ):

        limits = (
            max_entries,
            max_extracted_size_bytes,
            max_single_file_size_bytes,
            max_compression_ratio,
        )

        for limit in limits:

            if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:

                raise ValueError("ZIP security limits must be " "positive integers.")

        self.max_entries = max_entries

        self.max_extracted_size_bytes = max_extracted_size_bytes

        self.max_single_file_size_bytes = max_single_file_size_bytes

        self.max_compression_ratio = max_compression_ratio

    # ======================================
    # Main Validation Method
    # ======================================

    def validate(self, archive_path: Path) -> ValidatedArchive:
        """Validate a ZIP archive without extraction."""

        archive_path = Path(archive_path)

        if archive_path.is_symlink() or not archive_path.is_file():

            raise ZipValidationError("ZIP archive is unavailable.")

        try:

            with ZipFile(archive_path, "r") as archive:

                result = self.validate_open_archive(archive)

            logger.info("ZIP archive metadata validation successful.")

            return result

        except (
            BadZipFile,
            LargeZipFile,
            OSError,
            UnicodeError,
            NotImplementedError,
            EOFError,
        ) as exc:

            raise ZipValidationError("Invalid or unsupported ZIP archive.") from exc

    # ======================================
    # Validate Open Archive
    # ======================================

    def validate_open_archive(self, archive: ZipFile) -> ValidatedArchive:
        """Validate entries in an open ZIP archive."""

        entries = archive.infolist()

        if not entries:

            raise ZipValidationError("ZIP archive is empty.")

        if len(entries) > self.max_entries:

            raise ZipValidationError("ZIP archive exceeds the entry limit.")

        total_files = 0

        total_directories = 0

        total_compressed_bytes = 0

        total_extracted_bytes = 0

        registered_paths = set()

        file_paths = set()

        directory_paths = set()

        for entry in entries:

            path_key = self._validate_entry_path(entry)

            self._validate_entry_type(entry)

            self._validate_encryption(entry)

            self._validate_compression(entry)

            self._validate_file_size(entry)

            self._validate_compression_ratio(entry)

            self._validate_path_conflicts(
                path_key, entry.is_dir(), registered_paths, file_paths, directory_paths
            )

            if entry.is_dir():

                total_directories += 1

            else:

                total_files += 1

            total_compressed_bytes += entry.compress_size

            total_extracted_bytes += entry.file_size

            if total_extracted_bytes > self.max_extracted_size_bytes:

                raise ZipValidationError(
                    "Total extracted size exceeds " "the permitted limit."
                )

        if total_files == 0:

            raise ZipValidationError("ZIP archive contains no files.")

        return ValidatedArchive(
            total_entries=len(entries),
            total_files=total_files,
            total_directories=total_directories,
            total_compressed_bytes=total_compressed_bytes,
            total_extracted_bytes=total_extracted_bytes,
        )

    # ======================================
    # Validate Archive Entry Path
    # ======================================

    def _validate_entry_path(self, entry: ZipInfo) -> str:
        """Reject unsafe archive paths."""

        name = entry.orig_filename

        if not name:

            raise ZipValidationError("Empty archive entry path.")

        if len(name) > self.MAX_PATH_LENGTH:

            raise ZipValidationError("Archive entry path is too long.")

        if "\x00" in name:

            raise ZipValidationError("Null bytes are not allowed.")

        if "\\" in name:

            raise ZipValidationError("Backslashes are not allowed " "in archive paths.")

        if name.startswith("/") or PureWindowsPath(name).drive:

            raise ZipValidationError("Absolute archive paths are not allowed.")

        if re.search(r'[\x00-\x1f\x7f<>:"|?*]', name):

            raise ZipValidationError("Invalid archive path characters.")

        clean_name = name[:-1] if entry.is_dir() else name

        components = clean_name.split("/")

        if len(components) > self.MAX_PATH_DEPTH:

            raise ZipValidationError("Archive directory depth exceeded.")

        normalized_components = []

        for component in components:

            if component in ("", ".", ".."):

                raise ZipValidationError("Unsafe archive path detected.")

            if len(component) > self.MAX_COMPONENT_LENGTH:

                raise ZipValidationError("Archive filename is too long.")

            if component.endswith((" ", ".")):

                raise ZipValidationError("Unsafe filename ending detected.")

            normalized = unicodedata.normalize("NFC", component)

            device_name = (
                unicodedata.normalize("NFKC", normalized.split(".")[0]).rstrip().upper()
            )

            if device_name in self.RESERVED_NAMES:

                raise ZipValidationError("Reserved archive filename detected.")

            normalized_components.append(normalized.casefold())

        return "/".join(normalized_components)

    # ======================================
    # Validate Archive Entry Type
    # ======================================

    @staticmethod
    def _validate_entry_type(entry: ZipInfo) -> None:
        """Reject symbolic links and special files."""

        mode = entry.external_attr >> 16

        file_type = stat.S_IFMT(mode)

        if stat.S_ISLNK(mode):

            raise ZipValidationError("Symbolic links are not allowed.")

        if file_type not in (0, stat.S_IFREG, stat.S_IFDIR):

            raise ZipValidationError("Special files are not allowed.")

        if file_type == stat.S_IFDIR and not entry.is_dir():

            raise ZipValidationError("Invalid directory entry.")

        if file_type == stat.S_IFREG and entry.is_dir():

            raise ZipValidationError("Invalid file entry.")

        if entry.is_dir() and entry.file_size != 0:

            raise ZipValidationError("Directory entries cannot contain data.")

    # ======================================
    # Validate Encryption
    # ======================================

    @staticmethod
    def _validate_encryption(entry: ZipInfo) -> None:
        """Reject encrypted ZIP entries."""

        if entry.flag_bits & 0x41:

            raise ZipValidationError("Encrypted ZIP files are not supported.")

    # ======================================
    # Validate Compression Method
    # ======================================

    def _validate_compression(self, entry: ZipInfo) -> None:
        """Allow supported compression methods only."""

        if entry.compress_type not in self.ALLOWED_COMPRESSION_METHODS:

            raise ZipValidationError("Unsupported ZIP compression method.")

    # ======================================
    # Validate Individual File Size
    # ======================================

    def _validate_file_size(self, entry: ZipInfo) -> None:
        """Validate individual entry size."""

        if entry.file_size < 0 or entry.compress_size < 0:

            raise ZipValidationError("Invalid archive entry size.")

        if entry.file_size > self.max_single_file_size_bytes:

            raise ZipValidationError(
                "Individual file size exceeds " "the permitted limit."
            )

    # ======================================
    # Validate Compression Ratio
    # ======================================

    def _validate_compression_ratio(self, entry: ZipInfo) -> None:
        """Reject suspicious compression ratios."""

        if entry.file_size == 0:

            return

        if entry.compress_size == 0:

            raise ZipValidationError("Invalid compressed file size.")

        if entry.file_size > entry.compress_size * self.max_compression_ratio:

            raise ZipValidationError("Maximum compression ratio exceeded.")

    # ======================================
    # Validate Duplicate and Conflicting Paths
    # ======================================

    @staticmethod
    def _validate_path_conflicts(
        path_key: str,
        is_directory: bool,
        registered_paths: set,
        file_paths: set,
        directory_paths: set,
    ) -> None:
        """Reject duplicate and conflicting paths."""

        if path_key in registered_paths:

            raise ZipValidationError("Duplicate archive entry detected.")

        components = path_key.split("/")

        for index in range(1, len(components)):

            parent = "/".join(components[:index])

            if parent in file_paths:

                raise ZipValidationError("Archive path conflict detected.")

            directory_paths.add(parent)

        if is_directory:

            if path_key in file_paths:

                raise ZipValidationError("Archive path conflict detected.")

            directory_paths.add(path_key)

        else:

            if path_key in directory_paths:

                raise ZipValidationError("Archive path conflict detected.")

            file_paths.add(path_key)

        registered_paths.add(path_key)
