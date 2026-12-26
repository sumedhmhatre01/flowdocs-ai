"""
FlowDocs AI - Temporary Workspace Service

Manages isolated temporary workspaces for
SAP CPI integration artifact processing.

Provides:
- Secure workspace creation
- Dedicated application temporary directory
- Workspace expiration management
- Active processing protection
- Windows junction protection
- Symbolic link protection
- Thread-safe workspace management
- HMAC-authenticated workspace metadata
- Cross-process filesystem locking
- Expired workspace cleanup
- Orphaned workspace recovery
- Graceful shutdown cleanup
"""

import logging
import os
import shutil
import stat
import tempfile

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_hex
from threading import RLock
from typing import Iterator

from app.security.workspace_metadata import (
    WorkspaceMetadataSecurity,
    WorkspaceMetadataError,
)

if os.name == "nt":
    import msvcrt
else:
    import fcntl


logger = logging.getLogger(__name__)


# ==========================================
# Workspace Exception
# ==========================================


class WorkspaceError(Exception):
    """Raised when a workspace operation fails."""


# ==========================================
# Workspace Data Model
# ==========================================


@dataclass(frozen=True, slots=True)
class Workspace:
    """Represents an isolated temporary workspace."""

    workspace_id: str

    root_path: Path

    uploads_path: Path

    extracted_path: Path

    analysis_path: Path

    generated_path: Path

    created_at: datetime

    expires_at: datetime


# ==========================================
# Workspace Service
# ==========================================


class WorkspaceService:
    """Manage temporary workspace lifecycle."""

    APPLICATION_ROOT_NAME = "flowdocs-ai"

    WORKSPACE_PREFIX = "flowdocs-ai-"

    def __init__(
        self,
        expiry_minutes: int = 30,
        secret_key: str | bytes | None = None,
    ):

        if (
            isinstance(expiry_minutes, bool)
            or not isinstance(expiry_minutes, int)
            or expiry_minutes <= 0
        ):
            raise ValueError("Workspace expiry must be a positive integer.")

        self.expiry_minutes = expiry_minutes

        self._workspaces: dict[str, Workspace] = {}

        self._active_operations: dict[str, int] = {}

        self._workspace_locks: dict[str, int] = {}

        self._lock = RLock()

        self._shutting_down = False

        self._system_temp_root = Path(tempfile.gettempdir()).resolve(strict=True)

        self._temp_root = self._initialize_workspace_root()

        self._metadata_security = (
            WorkspaceMetadataSecurity(secret_key) if secret_key is not None else None
        )

    # ======================================
    # Initialize Application Workspace Root
    # ======================================

    @staticmethod
    def _secure_initial_directory(path: Path) -> None:
        """Normalize owner-controlled directories only during initialization."""
        if os.name != "posix":
            return
        before = path.lstat()
        if not stat.S_ISDIR(before.st_mode) or before.st_uid != os.geteuid():
            raise WorkspaceError("Unsafe workspace directory or ownership.")
        mode = stat.S_IMODE(before.st_mode)
        if mode == 0o700:
            return
        logger.warning("Workspace initialization: observed mode %04o.", mode)
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            current = os.fstat(fd)
            if not os.path.samestat(before, current) or current.st_uid != os.geteuid():
                raise WorkspaceError("Workspace directory changed during setup.")
            if current.st_mode & 0o022 and os.listdir(fd):
                raise WorkspaceError("Refusing to reuse a nonempty shared writable directory.")
            os.fchmod(fd, 0o700)
            after = os.fstat(fd)
            if (stat.S_IMODE(after.st_mode) != 0o700
                    or not os.path.samestat(after, path.lstat())):
                raise WorkspaceError("Unable to enforce private workspace permissions.")
        finally:
            os.close(fd)

    def _initialize_workspace_root(self) -> Path:
        """Initialize the dedicated temporary directory."""

        application_root = self._system_temp_root / self.APPLICATION_ROOT_NAME

        try:

            try:

                application_root.mkdir(
                    mode=0o700,
                    parents=False,
                    exist_ok=False,
                )

                logger.info("Application workspace root " "created successfully.")

            except FileExistsError:

                logger.debug("Existing application workspace " "root detected.")

            self._secure_initial_directory(application_root)
            self._validate_application_root(application_root)

            logger.info("Application workspace root " "validated successfully.")

            return application_root

        except WorkspaceError:

            logger.error("Application workspace root " "security validation failed.")

            raise

        except (OSError, RuntimeError) as exc:

            raise WorkspaceError(
                "Unable to initialize the application " "workspace directory."
            ) from exc

    # ======================================
    # Validate Application Workspace Root
    # ======================================

    def _validate_application_root(
        self,
        application_root: Path,
    ) -> None:
        """Validate the dedicated application directory."""

        try:

            if not isinstance(application_root, Path):

                raise WorkspaceError("Invalid application workspace path.")

            if not application_root.is_absolute():

                raise WorkspaceError("Application workspace path " "must be absolute.")

            if application_root.name != self.APPLICATION_ROOT_NAME:

                raise WorkspaceError("Invalid application workspace " "directory name.")

            if application_root.parent != self._system_temp_root:

                raise WorkspaceError(
                    "Application workspace location " "is not permitted."
                )

            if self._is_unsafe_path(application_root):

                raise WorkspaceError(
                    "Unsafe application workspace " "directory detected."
                )

            root_stat = application_root.lstat()

            if not stat.S_ISDIR(root_stat.st_mode):

                raise WorkspaceError(
                    "Application workspace root " "must be a directory."
                )

            if os.name == "posix":

                if root_stat.st_uid != os.geteuid():

                    raise WorkspaceError(
                        "Application workspace ownership " "validation failed."
                    )

                permissions = stat.S_IMODE(root_stat.st_mode)

                if permissions != 0o700:

                    raise WorkspaceError(
                        "Application workspace directory "
                        "must have private permissions."
                    )

            resolved_root = application_root.resolve(strict=True)

            if resolved_root != application_root:

                raise WorkspaceError(
                    "Unexpected application workspace " "path resolution."
                )

            if resolved_root.parent != self._system_temp_root:

                raise WorkspaceError(
                    "Application workspace resolved " "outside the permitted location."
                )

        except (OSError, RuntimeError) as exc:

            raise WorkspaceError(
                "Unable to validate the application " "workspace directory."
            ) from exc

    # ======================================
    # Unsafe Path Detection
    # ======================================

    @staticmethod
    def _is_unsafe_path(path: Path) -> bool:
        """
        Detect symbolic links, junctions and
        Windows reparse points.
        """

        if path.is_symlink() or path.is_junction():

            return True

        if os.name == "nt":

            try:

                path_stat = path.lstat()

            except FileNotFoundError:

                return False

            attributes = getattr(
                path_stat,
                "st_file_attributes",
                0,
            )

            if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:

                return True

        return False

    # ======================================
    # Workspace Root Validation
    # ======================================

    def _validate_root_path(
        self,
        root_path: Path,
    ) -> None:
        """Validate a workspace root before accessing it."""

        try:

            self._validate_application_root(self._temp_root)

            if not isinstance(root_path, Path):

                raise WorkspaceError("Invalid workspace path.")

            if not root_path.is_absolute():

                raise WorkspaceError("Invalid workspace path.")

            if root_path.parent != self._temp_root:

                raise WorkspaceError("Workspace location is not permitted.")

            if not root_path.name.startswith(self.WORKSPACE_PREFIX):

                raise WorkspaceError("Invalid workspace directory.")

            if self._is_unsafe_path(root_path):

                raise WorkspaceError("Unsafe workspace path detected.")

            if not root_path.is_dir():

                raise WorkspaceError("Workspace directory is unavailable.")

            root_stat = root_path.lstat()

            if not stat.S_ISDIR(root_stat.st_mode):

                raise WorkspaceError("Invalid workspace directory.")

            if os.name == "posix":

                if root_stat.st_uid != os.geteuid():

                    raise WorkspaceError("Invalid workspace ownership.")

                if stat.S_IMODE(root_stat.st_mode) != 0o700:

                    raise WorkspaceError("Invalid workspace permissions.")

            resolved_path = root_path.resolve(strict=True)

            if resolved_path != root_path:

                raise WorkspaceError("Unsafe workspace path detected.")

            if resolved_path.parent != self._temp_root:

                raise WorkspaceError("Workspace location is not permitted.")

        except (OSError, RuntimeError) as exc:

            raise WorkspaceError("Unable to validate workspace directory.") from exc

    # ======================================
    # Workspace Directory Validation
    # ======================================

    def _validate_workspace_directories(
        self,
        workspace: Workspace,
    ) -> None:
        """Validate the expected workspace structure."""

        self._validate_root_path(workspace.root_path)

        directories = {
            "uploads": workspace.uploads_path,
            "extracted": workspace.extracted_path,
            "analysis": workspace.analysis_path,
            "generated": workspace.generated_path,
        }

        try:

            for name, directory in directories.items():

                expected_path = workspace.root_path / name

                if directory != expected_path:

                    raise WorkspaceError("Invalid workspace directory structure.")

                if self._is_unsafe_path(directory):

                    raise WorkspaceError("Unsafe workspace directory detected.")

                if not directory.is_dir():

                    raise WorkspaceError("Workspace directory is unavailable.")

                resolved_directory = directory.resolve(strict=True)

                if resolved_directory != expected_path:

                    raise WorkspaceError("Unsafe workspace directory detected.")

                if resolved_directory.parent != workspace.root_path:

                    raise WorkspaceError("Invalid workspace directory structure.")

        except (OSError, RuntimeError) as exc:

            raise WorkspaceError("Unable to validate workspace structure.") from exc

    # ======================================
    # Workspace Lock Path
    # ======================================

    def _workspace_lock_path(
        self,
        root_path: Path,
    ) -> Path:
        """Return the external workspace lock path."""

        if root_path.parent != self._temp_root or not root_path.name.startswith(
            self.WORKSPACE_PREFIX
        ):
            raise WorkspaceError("Invalid workspace lock location.")

        return self._temp_root / (f".{root_path.name}.lock")

    # ======================================
    # Acquire Filesystem Lock
    # ======================================

    def _acquire_filesystem_lock(
        self,
        root_path: Path,
        *,
        create: bool = False,
    ) -> int:
        """
        Acquire a non-blocking exclusive filesystem lock.

        Supports Windows and POSIX systems.
        """

        self._validate_root_path(root_path)

        lock_path = self._workspace_lock_path(root_path)

        flags = (
            os.O_RDWR
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )

        existing_stat = None

        if create:

            flags |= os.O_CREAT | os.O_EXCL

        else:

            existing_stat = lock_path.lstat()

            if (
                not stat.S_ISREG(existing_stat.st_mode)
                or existing_stat.st_nlink != 1
                or self._is_unsafe_path(lock_path)
            ):

                raise WorkspaceError("Unsafe workspace lock.")

            if os.name == "posix":

                if existing_stat.st_uid != os.geteuid():

                    raise WorkspaceError("Invalid workspace lock ownership.")

        descriptor = os.open(
            lock_path,
            flags,
            0o600,
        )

        try:

            file_stat = os.fstat(descriptor)

            if (
                not stat.S_ISREG(file_stat.st_mode)
                or file_stat.st_nlink != 1
                or not os.path.samestat(
                    lock_path.lstat(),
                    file_stat,
                )
            ):

                raise WorkspaceError("Invalid workspace lock file.")

            if existing_stat is not None and not os.path.samestat(
                existing_stat,
                file_stat,
            ):

                raise WorkspaceError("Workspace lock file changed.")

            if create:

                if os.write(descriptor, b"\x00") != 1:

                    raise WorkspaceError("Unable to initialize workspace lock.")

            elif file_stat.st_size != 1:

                raise WorkspaceError("Invalid workspace lock size.")

            os.lseek(
                descriptor,
                0,
                os.SEEK_SET,
            )

            if os.name == "nt":

                msvcrt.locking(
                    descriptor,
                    msvcrt.LK_NBLCK,
                    1,
                )

            else:

                fcntl.flock(
                    descriptor,
                    fcntl.LOCK_EX | fcntl.LOCK_NB,
                )

            return descriptor

        except Exception:

            os.close(descriptor)

            raise

    # ======================================
    # Release Filesystem Lock
    # ======================================

    def _release_filesystem_lock(
        self,
        root_path: Path,
        descriptor: int,
        *,
        remove: bool = False,
    ) -> None:
        """Release a workspace filesystem lock."""

        descriptor_stat = None

        try:

            descriptor_stat = os.fstat(descriptor)

        except OSError:

            logger.warning("Unable to inspect workspace lock.")

        try:

            os.close(descriptor)

        except OSError:

            logger.warning("Workspace lock release failed.")

            return

        if not remove or descriptor_stat is None:

            return

        try:

            self._validate_application_root(self._temp_root)

            lock_path = self._workspace_lock_path(root_path)

            if self._is_unsafe_path(lock_path):

                return

            current_stat = lock_path.lstat()

            if (
                stat.S_ISREG(current_stat.st_mode)
                and current_stat.st_nlink == 1
                and os.path.samestat(
                    descriptor_stat,
                    current_stat,
                )
            ):

                lock_path.unlink(missing_ok=True)

        except FileNotFoundError:

            pass

        except (OSError, WorkspaceError):

            logger.warning("Unused workspace lock removal failed.")

    # ======================================
    # Initialize Workspace Protection
    # ======================================

    def _protect_workspace(
        self,
        workspace: Workspace,
    ) -> None:
        """
        Acquire a filesystem lock and write
        authenticated workspace metadata.
        """

        if self._metadata_security is None:

            return

        descriptor = None

        try:

            descriptor = self._acquire_filesystem_lock(
                workspace.root_path,
                create=True,
            )

            metadata = self._metadata_security.generate_metadata(
                workspace_id=workspace.workspace_id,
                directory_name=workspace.root_path.name,
                created_at=workspace.created_at,
                expires_at=workspace.expires_at,
            )

            self._metadata_security.write_metadata(
                workspace.root_path,
                metadata,
            )

            self._workspace_locks[workspace.workspace_id] = descriptor

            logger.debug("Workspace protection initialized.")

        except Exception as exc:

            if descriptor is not None:

                self._release_filesystem_lock(
                    workspace.root_path,
                    descriptor,
                    remove=True,
                )

            raise WorkspaceError("Unable to protect temporary workspace.") from exc

    # ======================================
    # Create Workspace
    # ======================================

    def create_workspace(self) -> Workspace:
        """Create a unique temporary workspace."""

        workspace_id = token_hex(32)

        root_path = None

        with self._lock:

            if self._shutting_down:

                raise WorkspaceError("Application shutdown in progress.")

        try:

            self._validate_application_root(self._temp_root)

            root_path = Path(
                tempfile.mkdtemp(
                    prefix=self.WORKSPACE_PREFIX,
                    dir=self._temp_root,
                )
            )

            self._secure_initial_directory(root_path)
            self._validate_root_path(root_path)

            uploads_path = root_path / "uploads"

            extracted_path = root_path / "extracted"

            analysis_path = root_path / "analysis"

            generated_path = root_path / "generated"

            directories = (
                uploads_path,
                extracted_path,
                analysis_path,
                generated_path,
            )

            for directory in directories:

                directory.mkdir(
                    mode=0o700,
                    parents=False,
                    exist_ok=False,
                )

            created_at = datetime.now(timezone.utc)

            expires_at = created_at + timedelta(minutes=self.expiry_minutes)

            workspace = Workspace(
                workspace_id=workspace_id,
                root_path=root_path,
                uploads_path=uploads_path,
                extracted_path=extracted_path,
                analysis_path=analysis_path,
                generated_path=generated_path,
                created_at=created_at,
                expires_at=expires_at,
            )

            self._validate_workspace_directories(workspace)

            with self._lock:

                if self._shutting_down:

                    raise WorkspaceError("Application shutdown in progress.")

                if workspace_id in self._workspaces:

                    raise WorkspaceError("Workspace identifier conflict.")

                self._protect_workspace(workspace)

                self._workspaces[workspace_id] = workspace

                self._active_operations[workspace_id] = 0

            logger.info("Temporary workspace created successfully.")

            return workspace

        except (
            OSError,
            OverflowError,
            RuntimeError,
            WorkspaceError,
            WorkspaceMetadataError,
        ) as exc:

            if root_path is not None:

                try:

                    self._validate_root_path(root_path)

                    shutil.rmtree(root_path)

                except (OSError, WorkspaceError):

                    logger.error("Incomplete workspace cleanup failed.")

            logger.error("Temporary workspace creation failed.")

            raise WorkspaceError("Unable to create temporary workspace.") from exc

    # ======================================
    # Retrieve Workspace
    # ======================================

    def get_workspace(
        self,
        workspace_id: str,
    ) -> Workspace:
        """Retrieve an active and valid workspace."""

        with self._lock:

            workspace = self._workspaces.get(workspace_id)

            if workspace is None:

                raise WorkspaceError("Workspace not found.")

            if self.is_expired(workspace):

                if not self.is_in_use(workspace_id):

                    try:

                        self.delete_workspace(workspace_id)

                    except WorkspaceError:

                        logger.error("Expired workspace removal failed.")

                raise WorkspaceError("Workspace has expired.")

            self._validate_workspace_directories(workspace)

            return workspace

    # ======================================
    # Check Workspace Expiration
    # ======================================

    @staticmethod
    def is_expired(workspace: Workspace) -> bool:
        """Check whether a workspace has expired."""

        return datetime.now(timezone.utc) >= workspace.expires_at

    # ======================================
    # Check Active Processing
    # ======================================

    def is_in_use(
        self,
        workspace_id: str,
    ) -> bool:
        """Check whether a workspace is being processed."""

        with self._lock:

            return (
                self._active_operations.get(
                    workspace_id,
                    0,
                )
                > 0
            )

    # ======================================
    # Acquire Workspace
    # ======================================

    def acquire_workspace(
        self,
        workspace_id: str,
    ) -> Workspace:
        """Protect a workspace during active processing."""

        with self._lock:

            if self._shutting_down:

                raise WorkspaceError("Application shutdown in progress.")

            workspace = self.get_workspace(workspace_id)

            self._active_operations[workspace_id] = (
                self._active_operations.get(
                    workspace_id,
                    0,
                )
                + 1
            )

            return workspace

    # ======================================
    # Release Workspace
    # ======================================

    def release_workspace(
        self,
        workspace_id: str,
    ) -> None:
        """Release a previously acquired workspace."""

        with self._lock:

            current_count = self._active_operations.get(
                workspace_id,
                0,
            )

            if current_count <= 0:

                raise WorkspaceError("Workspace has no active operation.")

            self._active_operations[workspace_id] = current_count - 1

    # ======================================
    # Protected Workspace Context
    # ======================================

    @contextmanager
    def workspace_operation(
        self,
        workspace_id: str,
    ) -> Iterator[Workspace]:
        """
        Protect a workspace during processing.

        Automatically release the workspace even
        when processing raises an exception.
        """

        workspace = self.acquire_workspace(workspace_id)

        try:

            yield workspace

        finally:

            self.release_workspace(workspace_id)

    # ======================================
    # Delete Workspace
    # ======================================

    def delete_workspace(
        self,
        workspace_id: str,
    ) -> bool:
        """Delete a registered temporary workspace."""

        with self._lock:

            workspace = self._workspaces.get(workspace_id)

            if workspace is None:

                return False

            if self.is_in_use(workspace_id):

                raise WorkspaceError("Workspace is currently in use.")

            root_path = workspace.root_path

            try:

                self._validate_application_root(self._temp_root)

                if root_path.parent != self._temp_root:

                    raise WorkspaceError("Workspace location is not permitted.")

                if not root_path.name.startswith(self.WORKSPACE_PREFIX):

                    raise WorkspaceError("Invalid workspace directory.")

                if self._is_unsafe_path(root_path):

                    raise WorkspaceError("Unsafe workspace path detected.")

                try:

                    root_path.lstat()

                except FileNotFoundError:

                    pass

                else:

                    self._validate_root_path(root_path)

                    shutil.rmtree(root_path)

                # Remove registry entries only after
                # successful filesystem cleanup.

                self._workspaces.pop(
                    workspace_id,
                    None,
                )

                self._active_operations.pop(
                    workspace_id,
                    None,
                )

                descriptor = self._workspace_locks.pop(
                    workspace_id,
                    None,
                )

                if descriptor is not None:

                    self._release_filesystem_lock(
                        root_path,
                        descriptor,
                        remove=True,
                    )

                logger.info("Temporary workspace deleted successfully.")

                return True

            except OSError as exc:

                logger.error("Temporary workspace deletion failed.")

                raise WorkspaceError("Unable to delete temporary workspace.") from exc

    # ======================================
    # Cleanup Expired Workspaces
    # ======================================

    def cleanup_expired_workspaces(self) -> int:
        """
        Remove expired registered workspaces and
        eligible orphaned workspaces.
        """

        removed_count = 0

        with self._lock:

            expired_ids = [
                workspace_id
                for workspace_id, workspace in self._workspaces.items()
                if self.is_expired(workspace) and not self.is_in_use(workspace_id)
            ]

        for workspace_id in expired_ids:

            try:

                if self.delete_workspace(workspace_id):

                    removed_count += 1

            except WorkspaceError:

                logger.error("Expired workspace cleanup failed.")

        if removed_count:

            logger.info(
                "Removed %d expired workspaces.",
                removed_count,
            )

        try:

            orphan_count = self.recover_orphaned_workspaces()

            removed_count += orphan_count

        except WorkspaceError:

            logger.warning("Orphan recovery could not be completed.")

        return removed_count

    # ======================================
    # Recover Orphaned Workspaces
    # ======================================

    def recover_orphaned_workspaces(self) -> int:
        """
        Remove expired authenticated workspaces
        not owned by a running application instance.

        Recovery requirements:
        - Valid workspace directory
        - Authenticated workspace metadata
        - Expired workspace
        - Available filesystem lock
        - Valid directory structure
        - No registered local workspace
        """

        if self._metadata_security is None:

            return 0

        with self._lock:

            if self._shutting_down:

                return 0

        self._validate_application_root(self._temp_root)

        removed_count = 0

        skipped_count = 0

        try:

            candidates = tuple(self._temp_root.iterdir())

        except OSError as exc:

            raise WorkspaceError("Unable to inspect workspace root.") from exc

        for root_path in candidates:

            if not (
                self._metadata_security.DIRECTORY_NAME_PATTERN.fullmatch(root_path.name)
            ):

                continue

            descriptor = None

            deleted = False

            try:

                with self._lock:

                    if self._shutting_down:

                        break

                    if any(
                        workspace.root_path == root_path
                        for workspace in self._workspaces.values()
                    ):

                        continue

                # Validate the candidate directory.

                self._validate_root_path(root_path)

                root_stat = root_path.lstat()

                # Read and authenticate metadata.

                metadata = self._metadata_security.read_metadata(root_path)

                expires_at = datetime.fromisoformat(metadata["expires_at"])

                # Preserve unexpired workspaces.

                if datetime.now(timezone.utc) < expires_at:

                    continue

                # Acquire the existing lock.
                # Never create a missing recovery lock.

                descriptor = self._acquire_filesystem_lock(
                    root_path,
                    create=False,
                )

                # Revalidate after acquiring the lock.

                self._validate_root_path(root_path)

                if not os.path.samestat(
                    root_stat,
                    root_path.lstat(),
                ):

                    continue

                current_metadata = self._metadata_security.read_metadata(root_path)

                if current_metadata != metadata:

                    continue

                # Validate expected workspace structure.

                allowed_entries = {
                    "uploads",
                    "extracted",
                    "analysis",
                    "generated",
                    ".workspace.json",
                }

                actual_entries = {entry.name for entry in root_path.iterdir()}

                if actual_entries != allowed_entries:

                    continue

                candidate = Workspace(
                    workspace_id=metadata["workspace_id"],
                    root_path=root_path,
                    uploads_path=root_path / "uploads",
                    extracted_path=root_path / "extracted",
                    analysis_path=root_path / "analysis",
                    generated_path=root_path / "generated",
                    created_at=datetime.fromisoformat(metadata["created_at"]),
                    expires_at=expires_at,
                )

                self._validate_workspace_directories(candidate)

                with self._lock:

                    if self._shutting_down:

                        break

                    if candidate.workspace_id in self._workspaces:

                        continue

                    if any(
                        workspace.root_path == root_path
                        for workspace in self._workspaces.values()
                    ):

                        continue

                    if not self.is_expired(candidate):

                        continue

                    self._validate_root_path(root_path)

                    if not os.path.samestat(
                        root_stat,
                        root_path.lstat(),
                    ):

                        continue

                    shutil.rmtree(root_path)

                    deleted = True

                    removed_count += 1

            except (
                WorkspaceError,
                WorkspaceMetadataError,
                OSError,
                ValueError,
                OverflowError,
                RuntimeError,
            ):

                skipped_count += 1

            finally:

                if descriptor is not None:

                    self._release_filesystem_lock(
                        root_path,
                        descriptor,
                        remove=deleted,
                    )

        if removed_count:

            logger.info(
                "Orphan recovery removed %d workspaces.",
                removed_count,
            )

        if skipped_count:

            logger.debug(
                "Orphan recovery skipped %d candidates.",
                skipped_count,
            )

        return removed_count

    # ======================================
    # Begin Application Shutdown
    # ======================================

    def begin_shutdown(self) -> None:
        """
        Prevent new workspace creation and
        acquisition during application shutdown.
        """

        with self._lock:

            self._shutting_down = True

        logger.info("New workspace operations disabled.")

    # ======================================
    # Shutdown Workspace Cleanup
    # ======================================

    def cleanup_shutdown_workspaces(
        self,
    ) -> dict[str, int]:
        """
        Remove registered idle workspaces during
        application shutdown.

        Unlike expiration-based cleanup, this method
        also removes unexpired idle workspaces.
        """

        removed_count = 0

        skipped_count = 0

        failed_count = 0

        logger.info("Starting shutdown workspace cleanup.")

        with self._lock:

            workspace_ids = tuple(self._workspaces.keys())

        for workspace_id in workspace_ids:

            try:

                with self._lock:

                    if workspace_id not in self._workspaces:

                        continue

                    if self.is_in_use(workspace_id):

                        skipped_count += 1

                        logger.warning(
                            "Shutdown cleanup skipped a " "workspace currently in use."
                        )

                        continue

                    deleted = self.delete_workspace(workspace_id)

                    if deleted:

                        removed_count += 1

            except WorkspaceError:

                failed_count += 1

                logger.error("Shutdown workspace deletion failed.")

            except Exception as exc:

                failed_count += 1

                logger.error(
                    "Unexpected shutdown cleanup failure. " "Error type: %s",
                    type(exc).__name__,
                )

        remaining_count = self.registered_workspace_count()

        cleanup_result = {
            "total": len(workspace_ids),
            "removed": removed_count,
            "skipped": skipped_count,
            "failed": failed_count,
            "remaining": remaining_count,
        }

        logger.info(
            "Shutdown workspace cleanup completed. "
            "Total: %d, Removed: %d, "
            "Skipped: %d, Failed: %d, Remaining: %d.",
            cleanup_result["total"],
            cleanup_result["removed"],
            cleanup_result["skipped"],
            cleanup_result["failed"],
            cleanup_result["remaining"],
        )

        return cleanup_result

    # ======================================
    # Active Workspace Count
    # ======================================

    def active_workspace_count(self) -> int:
        """Return the number of unexpired workspaces."""

        with self._lock:

            return sum(
                1
                for workspace in self._workspaces.values()
                if not self.is_expired(workspace)
            )

    # ======================================
    # Registered Workspace Count
    # ======================================

    def registered_workspace_count(self) -> int:
        """
        Return the total registered workspace count.

        Includes expired workspaces awaiting cleanup.
        """

        with self._lock:

            return len(self._workspaces)

    # ======================================
    # Processing Workspace Count
    # ======================================

    def processing_workspace_count(self) -> int:
        """Return the number of workspaces in active use."""

        with self._lock:

            return sum(1 for count in self._active_operations.values() if count > 0)
