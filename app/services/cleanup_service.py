"""
FlowDocs AI - Automatic Workspace Cleanup Service

Provides background cleanup of expired temporary
workspaces without requiring browser activity
or incoming HTTP requests.

Features:
- Background daemon thread
- Configurable cleanup interval
- Duplicate worker prevention per service instance
- Graceful shutdown support
- Thread-safe lifecycle management
- Exception recovery
- Manual cleanup execution
- Cleanup statistics
"""

import logging

from datetime import datetime, timezone
from threading import (
    Event,
    Lock,
    RLock,
    Thread,
    current_thread,
)

from app.services.workspace_service import (
    WorkspaceService,
)

logger = logging.getLogger(__name__)


# ==========================================
# Cleanup Service Exception
# ==========================================


class CleanupServiceError(Exception):
    """Raised when a cleanup service operation fails."""


# ==========================================
# Workspace Cleanup Service
# ==========================================


class WorkspaceCleanupService:
    """Manage automatic temporary workspace cleanup."""

    THREAD_NAME = "flowdocs-workspace-cleanup"

    MINIMUM_INTERVAL_SECONDS = 5

    MAXIMUM_INTERVAL_SECONDS = 3600

    DEFAULT_SHUTDOWN_TIMEOUT = 10

    def __init__(
        self,
        workspace_service: WorkspaceService,
        interval_seconds: int = 60,
        enabled: bool = True,
    ):
        """Initialize the cleanup service."""

        # Validate workspace service.

        if not isinstance(workspace_service, WorkspaceService):
            raise ValueError("A valid WorkspaceService instance is required.")

        # Validate cleanup interval.

        if (
            isinstance(interval_seconds, bool)
            or not isinstance(interval_seconds, int)
            or interval_seconds < self.MINIMUM_INTERVAL_SECONDS
            or interval_seconds > self.MAXIMUM_INTERVAL_SECONDS
        ):
            raise ValueError("Cleanup interval must be between " "5 and 3600 seconds.")

        # Validate enabled configuration.

        if not isinstance(enabled, bool):
            raise ValueError("Cleanup enabled must be a boolean.")

        self.workspace_service = workspace_service

        self.interval_seconds = interval_seconds

        self.enabled = enabled

        # Background worker reference.

        self._thread: Thread | None = None

        # Signal used to stop the background worker.

        self._stop_event = Event()

        # Protect worker lifecycle operations.

        self._lifecycle_lock = RLock()

        # Prevent overlapping cleanup cycles.

        self._cleanup_lock = Lock()

        # Protect cleanup statistics.

        self._statistics_lock = Lock()

        # Cleanup execution statistics.

        self._total_cleanup_cycles = 0

        self._total_removed_workspaces = 0

        self._failed_cleanup_cycles = 0

        self._last_cleanup_at: datetime | None = None

        self._last_removed_count = 0

    # ======================================
    # Start Background Cleanup
    # ======================================

    def start(self) -> bool:
        """Start the background cleanup worker."""

        if not self.enabled:

            logger.info("Automatic workspace cleanup is disabled.")

            return False

        with self._lifecycle_lock:

            # Prevent duplicate background workers.

            if self._thread is not None and self._thread.is_alive():

                logger.debug("Workspace cleanup worker is already running.")

                return False

            self._stop_event.clear()

            worker = Thread(
                target=self._run,
                name=self.THREAD_NAME,
                daemon=True,
            )

            self._thread = worker

            try:

                worker.start()

            except RuntimeError as exc:

                self._thread = None

                self._stop_event.set()

                logger.error("Workspace cleanup worker failed to start.")

                raise CleanupServiceError(
                    "Unable to start workspace cleanup service."
                ) from exc

            logger.info(
                "Automatic workspace cleanup started. " "Interval: %d seconds.",
                self.interval_seconds,
            )

            return True

    # ======================================
    # Stop Background Cleanup
    # ======================================

    def stop(
        self,
        timeout: int = DEFAULT_SHUTDOWN_TIMEOUT,
    ) -> bool:
        """Request a graceful background worker shutdown."""

        if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
            raise ValueError("Shutdown timeout must be a positive integer.")

        with self._lifecycle_lock:

            worker = self._thread

            if worker is None:

                return False

            self._stop_event.set()

            # Never join the currently executing thread.

            if worker is current_thread():

                return False

            # Keep lifecycle changes serialized while
            # waiting for the worker to finish.

            worker.join(timeout=timeout)

            if worker.is_alive():

                logger.warning(
                    "Workspace cleanup worker did not stop "
                    "within the configured timeout."
                )

                return False

            self._thread = None

            logger.info("Automatic workspace cleanup stopped.")

            return True

    # ======================================
    # Background Worker Status
    # ======================================

    def is_running(self) -> bool:
        """Return whether the background worker is alive."""

        with self._lifecycle_lock:

            return self._thread is not None and self._thread.is_alive()

    # ======================================
    # Background Cleanup Loop
    # ======================================

    def _run(self) -> None:
        """Run periodic cleanup until shutdown is requested."""

        logger.debug("Workspace cleanup background worker initialized.")

        try:

            while not self._stop_event.wait(self.interval_seconds):

                if self._stop_event.is_set():

                    break

                try:

                    self.run_cleanup_once()

                except CleanupServiceError:

                    # A failed cleanup cycle must not
                    # terminate the background worker.

                    logger.warning(
                        "Automatic cleanup cycle failed. "
                        "The next cycle will continue."
                    )

                except Exception:

                    # Protect the background worker from
                    # unexpected application exceptions.

                    logger.error(
                        "Unexpected background cleanup error. "
                        "The next cycle will continue."
                    )

        finally:

            logger.debug("Workspace cleanup background worker exited.")

    # ======================================
    # Execute Single Cleanup Cycle
    # ======================================

    def run_cleanup_once(self) -> int:
        """
        Execute one workspace cleanup cycle.

        Can be invoked manually even when automatic
        background cleanup is disabled.
        """

        # Prevent simultaneous automatic and manual
        # cleanup operations.

        acquired = self._cleanup_lock.acquire(blocking=False)

        if not acquired:

            logger.debug(
                "Cleanup cycle skipped because another " "cleanup operation is running."
            )

            return 0

        try:

            try:

                removed_count = self.workspace_service.cleanup_expired_workspaces()

                if (
                    isinstance(removed_count, bool)
                    or not isinstance(removed_count, int)
                    or removed_count < 0
                ):

                    raise CleanupServiceError("Invalid workspace cleanup result.")

            except Exception as exc:

                self._record_failed_cycle()

                logger.error(
                    "Workspace cleanup execution failed. " "Error type: %s",
                    type(exc).__name__,
                )

                raise CleanupServiceError(
                    "Unable to complete workspace cleanup."
                ) from exc

            self._record_successful_cycle(removed_count)

            if removed_count > 0:

                logger.info(
                    "Automatic cleanup completed. " "Removed workspaces: %d.",
                    removed_count,
                )

            else:

                logger.debug(
                    "Workspace cleanup completed. " "No expired workspaces removed."
                )

            return removed_count

        finally:

            self._cleanup_lock.release()

    # ======================================
    # Record Successful Cleanup Cycle
    # ======================================

    def _record_successful_cycle(
        self,
        removed_count: int,
    ) -> None:
        """Update successful cleanup statistics."""

        with self._statistics_lock:

            self._total_cleanup_cycles += 1

            self._total_removed_workspaces += removed_count

            self._last_removed_count = removed_count

            self._last_cleanup_at = datetime.now(timezone.utc)

    # ======================================
    # Record Failed Cleanup Cycle
    # ======================================

    def _record_failed_cycle(self) -> None:
        """Update failed cleanup statistics."""

        with self._statistics_lock:

            self._total_cleanup_cycles += 1

            self._failed_cleanup_cycles += 1

            self._last_removed_count = 0

            self._last_cleanup_at = datetime.now(timezone.utc)

    # ======================================
    # Cleanup Service Statistics
    # ======================================

    def get_statistics(self) -> dict:
        """Return internal cleanup service statistics."""

        running = self.is_running()

        with self._statistics_lock:

            return {
                "enabled": self.enabled,
                "running": running,
                "interval_seconds": self.interval_seconds,
                "total_cleanup_cycles": (self._total_cleanup_cycles),
                "successful_cleanup_cycles": (
                    self._total_cleanup_cycles - self._failed_cleanup_cycles
                ),
                "failed_cleanup_cycles": (self._failed_cleanup_cycles),
                "total_removed_workspaces": (self._total_removed_workspaces),
                "last_removed_count": (self._last_removed_count),
                "last_cleanup_at": (
                    self._last_cleanup_at.isoformat()
                    if self._last_cleanup_at is not None
                    else None
                ),
            }
