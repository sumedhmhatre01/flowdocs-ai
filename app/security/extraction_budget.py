"""
FlowDocs AI - Cumulative Extraction Security Budget

Tracks archive entries and uncompressed bytes across
the original archive and nested SAP CPI artifacts.
"""

from dataclasses import dataclass

# ==========================================
# Extraction Budget Exception
# ==========================================


class ExtractionBudgetError(Exception):
    """Raised when extraction limits are exceeded."""


# ==========================================
# Extraction Budget State
# ==========================================


@dataclass(frozen=True, slots=True)
class ExtractionBudgetState:
    """Immutable snapshot of extraction usage."""

    max_entries: int

    max_extracted_size_bytes: int

    used_entries: int

    used_extracted_bytes: int

    @property
    def remaining_entries(self) -> int:

        return self.max_entries - self.used_entries

    @property
    def remaining_bytes(self) -> int:

        return self.max_extracted_size_bytes - self.used_extracted_bytes


# ==========================================
# Extraction Budget
# ==========================================


class ExtractionBudget:
    """Manage cumulative extraction security limits."""

    def __init__(self, max_entries: int, max_extracted_size_bytes: int):

        self._validate_positive_integer(max_entries, "Maximum archive entries")

        self._validate_positive_integer(
            max_extracted_size_bytes, "Maximum extracted size"
        )

        self._max_entries = max_entries

        self._max_extracted_size_bytes = max_extracted_size_bytes

        self._used_entries = 0

        self._used_extracted_bytes = 0

    # ======================================
    # Integer Validation
    # ======================================

    @staticmethod
    def _validate_positive_integer(value: int, field_name: str) -> None:

        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:

            raise ValueError(f"{field_name} must be a positive integer.")

    @staticmethod
    def _validate_non_negative_integer(value: int, field_name: str) -> None:

        if not isinstance(value, int) or isinstance(value, bool) or value < 0:

            raise ValueError(f"{field_name} must be a " "non-negative integer.")

    # ======================================
    # Budget Properties
    # ======================================

    @property
    def max_entries(self) -> int:

        return self._max_entries

    @property
    def max_extracted_size_bytes(self) -> int:

        return self._max_extracted_size_bytes

    @property
    def used_entries(self) -> int:

        return self._used_entries

    @property
    def used_extracted_bytes(self) -> int:

        return self._used_extracted_bytes

    @property
    def remaining_entries(self) -> int:

        return self._max_entries - self._used_entries

    @property
    def remaining_bytes(self) -> int:

        return self._max_extracted_size_bytes - self._used_extracted_bytes

    # ======================================
    # Check Available Budget
    # ======================================

    def check_available(self, entries: int, extracted_bytes: int) -> None:
        """Check limits without modifying usage."""

        self._validate_non_negative_integer(entries, "Archive entries")

        self._validate_non_negative_integer(extracted_bytes, "Extracted bytes")

        if entries > self.remaining_entries:

            raise ExtractionBudgetError(
                "The cumulative archive entry limit " "has been exceeded."
            )

        if extracted_bytes > self.remaining_bytes:

            raise ExtractionBudgetError(
                "The cumulative extracted size limit " "has been exceeded."
            )

    # ======================================
    # Consume Available Budget
    # ======================================

    def consume(self, entries: int, extracted_bytes: int) -> None:
        """Validate and record extraction usage."""

        self.check_available(entries=entries, extracted_bytes=extracted_bytes)

        self._used_entries += entries

        self._used_extracted_bytes += extracted_bytes

    # ======================================
    # Budget Snapshot
    # ======================================

    def snapshot(self) -> ExtractionBudgetState:
        """Return an immutable usage snapshot."""

        return ExtractionBudgetState(
            max_entries=self._max_entries,
            max_extracted_size_bytes=(self._max_extracted_size_bytes),
            used_entries=self._used_entries,
            used_extracted_bytes=(self._used_extracted_bytes),
        )
