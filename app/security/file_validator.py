"""
FlowDocs AI - File Validation

Validates uploaded files before ZIP archive processing.

Security responsibilities:
- Validate uploaded file presence.
- Reject unsafe filenames.
- Validate original and sanitized extensions.
- Reject unsafe Unicode control characters.
- Reject Windows reserved filenames.
- Enforce actual upload size limits.
- Verify ZIP file signatures.
- Reset uploaded file streams.
"""

import logging
import ntpath
import re
import unicodedata

from dataclasses import dataclass
from pathlib import PureWindowsPath

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)


# ==========================================
# File Validation Exception
# ==========================================


class FileValidationError(Exception):
    """Raised when uploaded file validation fails."""


# ==========================================
# Validated File Information
# ==========================================


@dataclass(frozen=True, slots=True)
class ValidatedFile:
    """Validated uploaded file information."""

    filename: str

    extension: str

    size_bytes: int


# ==========================================
# File Validator
# ==========================================


class FileValidator:
    """Validate uploaded integration files."""

    ZIP_SIGNATURE = b"PK\x03\x04"

    MAX_FILENAME_LENGTH = 255

    UNSAFE_UNICODE_CATEGORIES = frozenset(
        {
            "Cc",
            "Cf",
            "Cs",
        }
    )

    # ======================================
    # Initialization
    # ======================================

    def __init__(
        self,
        max_size_bytes: int,
        allowed_extensions: frozenset[str],
    ) -> None:

        if (
            isinstance(max_size_bytes, bool)
            or not isinstance(max_size_bytes, int)
            or max_size_bytes <= 0
        ):

            raise ValueError("Maximum file size must be a positive integer.")

        if not allowed_extensions:

            raise ValueError("Allowed extensions cannot be empty.")

        if not isinstance(
            allowed_extensions,
            (set, frozenset, list, tuple),
        ):

            raise ValueError("Invalid allowed extensions configuration.")

        if not all(isinstance(extension, str) for extension in allowed_extensions):

            raise ValueError("File extensions must be strings.")

        self.max_size_bytes = max_size_bytes

        self.allowed_extensions = frozenset(
            extension.lower().lstrip(".") for extension in allowed_extensions
        )

        if self.allowed_extensions != {"zip"}:

            raise ValueError("Only ZIP files are supported.")

    # ======================================
    # Main Validation Method
    # ======================================

    def validate(
        self,
        uploaded_file: FileStorage,
    ) -> ValidatedFile:
        """Perform initial uploaded file validation."""

        # Validate uploaded file presence

        self._validate_file_presence(uploaded_file)

        original_filename = uploaded_file.filename

        # Validate and sanitize filename

        filename = self._validate_filename(original_filename)

        # Validate sanitized extension

        extension = self._validate_extension(filename)

        # Validate actual file size

        size_bytes = self._validate_file_size(uploaded_file)

        # Validate ZIP signature

        self._validate_zip_signature(uploaded_file)

        logger.info("Initial file validation successful.")

        return ValidatedFile(
            filename=filename,
            extension=extension,
            size_bytes=size_bytes,
        )

    # ======================================
    # Validate File Presence
    # ======================================

    @staticmethod
    def _validate_file_presence(
        uploaded_file: FileStorage,
    ) -> None:
        """Ensure a file has been provided."""

        if uploaded_file is None:

            raise FileValidationError("No file was uploaded.")

        if not isinstance(
            uploaded_file,
            FileStorage,
        ):

            raise FileValidationError("Invalid uploaded file.")

        if (
            not isinstance(
                uploaded_file.filename,
                str,
            )
            or not uploaded_file.filename.strip()
        ):

            raise FileValidationError("No file selected.")

        if uploaded_file.stream is None:

            raise FileValidationError("Invalid uploaded file stream.")

    # ======================================
    # Validate Filename
    # ======================================

    def _validate_filename(
        self,
        filename: str,
    ) -> str:
        """Reject unsafe or invalid filenames."""

        # Validate filename type

        if not isinstance(filename, str):

            raise FileValidationError("Invalid filename.")

        # Validate filename length

        if len(filename) > self.MAX_FILENAME_LENGTH:

            raise FileValidationError("Filename is too long.")

        # Reject empty filenames

        if not filename.strip():

            raise FileValidationError("Invalid filename.")

        # Reject leading and trailing spaces

        if filename != filename.strip():

            raise FileValidationError("Filename contains invalid spacing.")

        # Reject file paths

        if "/" in filename or "\\" in filename:

            raise FileValidationError("File paths are not allowed.")

        # Reject directory traversal patterns

        if ".." in filename:

            raise FileValidationError("Unsafe filename detected.")

        # Reject hidden files

        if filename.startswith("."):

            raise FileValidationError("Hidden files are not allowed.")

        # Reject invalid filesystem characters

        if re.search(
            r'[\x00-\x1f\x7f<>:"|?*]',
            filename,
        ):

            raise FileValidationError("Filename contains invalid characters.")

        # Reject unsafe Unicode characters

        self._validate_unicode_characters(filename)

        # Reject Windows reserved filenames

        if self._is_reserved_filename(filename):

            raise FileValidationError("Reserved filenames are not allowed.")

        # Validate original extension BEFORE
        # filename sanitization

        self._validate_extension(filename)

        # Sanitize filename

        safe_filename = secure_filename(filename)

        if not safe_filename:

            raise FileValidationError("Invalid filename.")

        # Validate sanitized filename length

        if len(safe_filename) > self.MAX_FILENAME_LENGTH:

            raise FileValidationError("Filename is too long.")

        # Reject empty sanitized filename stem

        if not PureWindowsPath(safe_filename).stem.strip():

            raise FileValidationError("Invalid filename.")

        # Recheck reserved filenames after
        # sanitization

        if self._is_reserved_filename(safe_filename):

            raise FileValidationError("Reserved filenames are not allowed.")

        return safe_filename

    # ======================================
    # Validate Unicode Characters
    # ======================================

    def _validate_unicode_characters(
        self,
        filename: str,
    ) -> None:
        """
        Reject Unicode control, formatting and
        surrogate characters.
        """

        for character in filename:

            category = unicodedata.category(character)

            if category in self.UNSAFE_UNICODE_CATEGORIES:

                raise FileValidationError("Filename contains invalid characters.")

    # ======================================
    # Windows Reserved Filename Validation
    # ======================================

    @staticmethod
    def _is_reserved_filename(
        filename: str,
    ) -> bool:
        """
        Check Windows reserved filenames.

        Supports newer and older Python versions.
        """

        is_reserved = getattr(
            ntpath,
            "isreserved",
            None,
        )

        if is_reserved is not None:

            return is_reserved(filename)

        # Compatibility fallback for Python 3.12
        # and earlier supported versions

        return PureWindowsPath(filename).is_reserved()

    # ======================================
    # Validate File Extension
    # ======================================

    def _validate_extension(
        self,
        filename: str,
    ) -> str:
        """Allow only configured file extensions."""

        extension = PureWindowsPath(filename).suffix.lower().lstrip(".")

        if extension not in self.allowed_extensions:

            raise FileValidationError("Only ZIP files are allowed.")

        return extension

    # ======================================
    # Validate File Size
    # ======================================

    def _validate_file_size(
        self,
        uploaded_file: FileStorage,
    ) -> int:
        """Check actual uploaded file size."""

        try:

            stream = uploaded_file.stream

            # Move to the end of the uploaded file

            stream.seek(0, 2)

            # Read actual file size

            size_bytes = stream.tell()

            # Reset stream position

            stream.seek(0)

        except (
            OSError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
        ) as exc:

            raise FileValidationError("Unable to determine file size.") from exc

        # Validate reported stream size

        if isinstance(size_bytes, bool) or not isinstance(size_bytes, int):

            raise FileValidationError("Unable to determine file size.")

        # Reject empty files

        if size_bytes <= 0:

            raise FileValidationError("Uploaded file is empty.")

        # Enforce configured size limit

        if size_bytes > self.max_size_bytes:

            max_size_mb = self.max_size_bytes / (1024 * 1024)

            raise FileValidationError(
                f"File size exceeds the " f"{max_size_mb:g} MB limit."
            )

        return size_bytes

    # ======================================
    # Validate ZIP Signature
    # ======================================

    def _validate_zip_signature(
        self,
        uploaded_file: FileStorage,
    ) -> None:
        """Check ZIP local file header signature."""

        try:

            stream = uploaded_file.stream

            stream.seek(0)

            try:

                signature = stream.read(len(self.ZIP_SIGNATURE))

            finally:

                # Restore stream position even
                # when signature reading fails

                stream.seek(0)

        except (
            OSError,
            ValueError,
            TypeError,
            AttributeError,
            OverflowError,
        ) as exc:

            raise FileValidationError("Unable to read uploaded file.") from exc

        # Validate binary signature type

        if not isinstance(signature, bytes):

            raise FileValidationError("Invalid ZIP file signature.")

        # Validate ZIP magic bytes

        if signature != self.ZIP_SIGNATURE:

            raise FileValidationError("Invalid ZIP file signature.")
