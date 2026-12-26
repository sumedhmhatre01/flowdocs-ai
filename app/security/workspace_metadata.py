"""
FlowDocs AI - Workspace Metadata Security

Responsible for:
- Workspace metadata generation
- Application-specific signing key derivation
- HMAC-SHA256 authentication
- Deterministic JSON serialization
- Workspace identity validation
- Metadata signature verification

No uploaded integration content is stored
inside workspace ownership metadata.
"""

import hashlib
import hmac
import json
import re
import os
import stat
import tempfile

from pathlib import Path

from datetime import datetime, timezone
from typing import Any

# ==========================================
# Workspace Metadata Exception
# ==========================================


class WorkspaceMetadataError(Exception):
    """Raised when workspace metadata is invalid."""


# ==========================================
# Workspace Metadata Security
# ==========================================


class WorkspaceMetadataSecurity:
    """
    Generate and authenticate temporary
    workspace ownership metadata.
    """

    APPLICATION_NAME = "flowdocs-ai"

    METADATA_VERSION = 1

    METADATA_FILENAME = ".workspace.json"

    MAX_METADATA_SIZE_BYTES = 4096

    KEY_DERIVATION_CONTEXT = b"flowdocs-ai:workspace-metadata:v1"

    WORKSPACE_ID_PATTERN = re.compile(r"[a-f0-9]{64}")

    DIRECTORY_NAME_PATTERN = re.compile(r"flowdocs-ai-[a-zA-Z0-9_-]{6,64}")

    SIGNATURE_PATTERN = re.compile(r"[a-f0-9]{64}")

    # ======================================
    # Initialize Metadata Security
    # ======================================

    def __init__(self, secret_key: str | bytes):

        if isinstance(secret_key, str):

            secret_key = secret_key.encode("utf-8")

        if not isinstance(secret_key, bytes):

            raise WorkspaceMetadataError("Invalid metadata signing key.")

        if len(secret_key) < 32:

            raise WorkspaceMetadataError(
                "Metadata signing key must contain " "at least 32 bytes."
            )

        # Derive a purpose-specific signing key.
        # Do not use the Flask secret directly
        # for workspace metadata signatures.

        self._signing_key = hmac.new(
            key=secret_key,
            msg=self.KEY_DERIVATION_CONTEXT,
            digestmod=hashlib.sha256,
        ).digest()

    # ======================================
    # Validate Workspace Identifier
    # ======================================

    @classmethod
    def _validate_workspace_id(
        cls,
        workspace_id: str,
    ) -> None:
        """Validate the workspace identifier."""

        if not isinstance(workspace_id, str):

            raise WorkspaceMetadataError("Invalid workspace identifier.")

        if not cls.WORKSPACE_ID_PATTERN.fullmatch(workspace_id):

            raise WorkspaceMetadataError("Invalid workspace identifier format.")

    # ======================================
    # Validate Workspace Directory Name
    # ======================================

    @classmethod
    def _validate_directory_name(
        cls,
        directory_name: str,
    ) -> None:
        """Validate the workspace directory name."""

        if not isinstance(directory_name, str):

            raise WorkspaceMetadataError("Invalid workspace directory name.")

        if not cls.DIRECTORY_NAME_PATTERN.fullmatch(directory_name):

            raise WorkspaceMetadataError("Invalid workspace directory format.")

    # ======================================
    # Normalize UTC Timestamp
    # ======================================

    @staticmethod
    def _normalize_timestamp(
        value: datetime,
    ) -> str:
        """Convert a timezone-aware datetime to UTC."""

        if not isinstance(value, datetime):

            raise WorkspaceMetadataError("Invalid workspace timestamp.")

        if value.tzinfo is None or value.utcoffset() is None:

            raise WorkspaceMetadataError(
                "Workspace timestamp must be " "timezone-aware."
            )

        return value.astimezone(timezone.utc).isoformat()

    # ======================================
    # Canonical JSON Serialization
    # ======================================

    @staticmethod
    def _serialize(
        metadata: dict[str, Any],
    ) -> bytes:
        """
        Generate deterministic JSON bytes.

        Consistent serialization is required
        for reliable HMAC verification.
        """

        try:

            return json.dumps(
                metadata,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            ).encode("utf-8")

        except (
            TypeError,
            ValueError,
            RecursionError,
            OverflowError,
        ) as exc:

            raise WorkspaceMetadataError(
                "Unable to serialize workspace metadata."
            ) from exc

    # ======================================
    # Generate HMAC Signature
    # ======================================

    def _generate_signature(
        self,
        metadata: dict[str, Any],
    ) -> str:
        """Generate an HMAC-SHA256 signature."""

        serialized_metadata = self._serialize(metadata)

        return hmac.new(
            key=self._signing_key,
            msg=serialized_metadata,
            digestmod=hashlib.sha256,
        ).hexdigest()

    # ======================================
    # Generate Workspace Metadata
    # ======================================

    def generate_metadata(
        self,
        workspace_id: str,
        directory_name: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> dict[str, Any]:
        """Generate authenticated workspace metadata."""

        self._validate_workspace_id(workspace_id)

        self._validate_directory_name(directory_name)

        created_timestamp = self._normalize_timestamp(created_at)

        expiration_timestamp = self._normalize_timestamp(expires_at)

        if expires_at.astimezone(timezone.utc) <= created_at.astimezone(timezone.utc):

            raise WorkspaceMetadataError(
                "Workspace expiration must be " "later than creation."
            )

        metadata = {
            "application": self.APPLICATION_NAME,
            "version": self.METADATA_VERSION,
            "workspace_id": workspace_id,
            "directory_name": directory_name,
            "created_at": created_timestamp,
            "expires_at": expiration_timestamp,
        }

        metadata["signature"] = self._generate_signature(metadata)

        return metadata

    # ======================================
    # Verify Metadata Signature
    # ======================================

    def verify_signature(
        self,
        metadata: dict[str, Any],
    ) -> bool:
        """
        Verify the authenticity of signed metadata.

        This method verifies the signature only.

        Complete metadata schema validation and
        filesystem ownership checks are performed
        separately.
        """

        if not isinstance(metadata, dict):

            return False

        signature = metadata.get("signature")

        if not isinstance(signature, str):

            return False

        if not self.SIGNATURE_PATTERN.fullmatch(signature):

            return False

        # Copy metadata to avoid modifying
        # the original dictionary.

        unsigned_metadata = metadata.copy()

        unsigned_metadata.pop(
            "signature",
            None,
        )

        try:

            expected_signature = self._generate_signature(unsigned_metadata)

        except WorkspaceMetadataError:

            return False

        # Constant-time signature comparison.

        return hmac.compare_digest(
            expected_signature,
            signature,
        )

        # ======================================

    # Store Signed Metadata
    # ======================================

    def write_metadata(
        self,
        root_path: Path,
        metadata: dict[str, Any],
    ) -> None:
        """Store authenticated metadata atomically."""

        if not self.verify_signature(metadata):
            raise WorkspaceMetadataError("Invalid metadata signature.")

        if metadata.get("directory_name") != root_path.name:
            raise WorkspaceMetadataError("Metadata directory mismatch.")

        payload = self._serialize(metadata)

        if len(payload) > self.MAX_METADATA_SIZE_BYTES:
            raise WorkspaceMetadataError("Metadata size limit exceeded.")

        target = root_path / self.METADATA_FILENAME

        temporary_path = None

        try:

            if (
                root_path.is_symlink()
                or root_path.is_junction()
                or not root_path.is_dir()
            ):
                raise WorkspaceMetadataError("Unsafe metadata directory.")

            if target.exists() or target.is_symlink():
                raise WorkspaceMetadataError("Metadata already exists.")

            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=root_path,
                prefix=".metadata-",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:

                temporary_path = Path(temporary_file.name)

                temporary_file.write(payload)

                temporary_file.flush()

                os.fsync(temporary_file.fileno())

            os.replace(temporary_path, target)

        except OSError as exc:

            raise WorkspaceMetadataError("Unable to store workspace metadata.") from exc

        finally:

            if temporary_path is not None:

                try:
                    temporary_path.unlink(missing_ok=True)

                except OSError:
                    pass

    # ======================================
    # Reject Duplicate JSON Keys
    # ======================================

    @staticmethod
    def _reject_duplicate_keys(pairs):

        result = {}

        for key, value in pairs:

            if key in result:
                raise WorkspaceMetadataError("Duplicate metadata field.")

            result[key] = value

        return result

    # ======================================
    # Read and Validate Signed Metadata
    # ======================================

    def read_metadata(
        self,
        root_path: Path,
    ) -> dict[str, Any]:

        metadata_path = root_path / self.METADATA_FILENAME

        try:

            if (
                root_path.is_symlink()
                or root_path.is_junction()
                or not root_path.is_dir()
            ):
                raise WorkspaceMetadataError("Unsafe workspace directory.")

            file_stat = metadata_path.lstat()

            if (
                not stat.S_ISREG(file_stat.st_mode)
                or metadata_path.is_symlink()
                or metadata_path.is_junction()
                or file_stat.st_nlink != 1
            ):
                raise WorkspaceMetadataError("Unsafe metadata file.")

            if os.name == "nt":

                if file_stat.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise WorkspaceMetadataError("Metadata reparse points rejected.")

            if not (0 < file_stat.st_size <= self.MAX_METADATA_SIZE_BYTES):
                raise WorkspaceMetadataError("Invalid metadata size.")

            flags = (
                os.O_RDONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_BINARY", 0)
                | getattr(os, "O_NONBLOCK", 0)
            )

            descriptor = os.open(
                metadata_path,
                flags,
            )

            with os.fdopen(descriptor, "rb") as handle:

                opened_stat = os.fstat(handle.fileno())

                if (
                    not stat.S_ISREG(opened_stat.st_mode)
                    or opened_stat.st_nlink != 1
                    or not os.path.samestat(
                        file_stat,
                        opened_stat,
                    )
                ):
                    raise WorkspaceMetadataError("Metadata file changed.")

                payload = handle.read(self.MAX_METADATA_SIZE_BYTES + 1)

            if len(payload) > self.MAX_METADATA_SIZE_BYTES:

                raise WorkspaceMetadataError("Metadata exceeds size limit.")

            metadata = json.loads(
                payload.decode("utf-8"),
                object_pairs_hook=(self._reject_duplicate_keys),
            )

            self.validate_metadata(
                metadata,
                root_path.name,
            )

            return metadata

        except (
            OSError,
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
            OverflowError,
        ) as exc:

            raise WorkspaceMetadataError("Unable to read workspace metadata.") from exc

    # ======================================
    # Validate Metadata Structure
    # ======================================

    def validate_metadata(
        self,
        metadata: dict[str, Any],
        directory_name: str,
    ) -> None:

        required_fields = {
            "application",
            "version",
            "workspace_id",
            "directory_name",
            "created_at",
            "expires_at",
            "signature",
        }

        if not isinstance(metadata, dict):

            raise WorkspaceMetadataError("Invalid metadata structure.")

        if set(metadata) != required_fields:

            raise WorkspaceMetadataError("Unexpected metadata fields.")

        if not self.verify_signature(metadata):

            raise WorkspaceMetadataError("Metadata authentication failed.")

        if metadata["application"] != self.APPLICATION_NAME:

            raise WorkspaceMetadataError("Application identity mismatch.")

        if (
            type(metadata["version"]) is not int
            or metadata["version"] != self.METADATA_VERSION
        ):
            raise WorkspaceMetadataError("Unsupported metadata version.")

        self._validate_workspace_id(metadata["workspace_id"])

        self._validate_directory_name(metadata["directory_name"])

        if metadata["directory_name"] != directory_name:

            raise WorkspaceMetadataError("Workspace directory mismatch.")

        try:

            created_at = datetime.fromisoformat(metadata["created_at"])

            expires_at = datetime.fromisoformat(metadata["expires_at"])

            if (
                self._normalize_timestamp(created_at) != metadata["created_at"]
                or self._normalize_timestamp(expires_at) != metadata["expires_at"]
            ):
                raise WorkspaceMetadataError("Invalid UTC timestamps.")

            if expires_at <= created_at:

                raise WorkspaceMetadataError("Invalid workspace expiration.")

        except (
            ValueError,
            TypeError,
            OverflowError,
        ) as exc:

            raise WorkspaceMetadataError("Invalid metadata timestamps.") from exc
