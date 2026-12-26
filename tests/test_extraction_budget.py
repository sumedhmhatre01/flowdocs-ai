"""
FlowDocs AI - Extraction Budget Tests
"""

from dataclasses import FrozenInstanceError

import pytest

from app.security.extraction_budget import (
    ExtractionBudget,
    ExtractionBudgetError,
    ExtractionBudgetState,
)

# ==========================================
# Constants
# ==========================================

MB = 1024 * 1024


# ==========================================
# Fixtures
# ==========================================


@pytest.fixture
def budget():

    return ExtractionBudget(max_entries=500, max_extracted_size_bytes=50 * MB)


# ==========================================
# Initialization Tests
# ==========================================


def test_budget_initialization(budget):

    assert budget.max_entries == 500

    assert budget.max_extracted_size_bytes == 50 * MB


def test_initial_used_entries(budget):

    assert budget.used_entries == 0


def test_initial_used_bytes(budget):

    assert budget.used_extracted_bytes == 0


def test_initial_remaining_entries(budget):

    assert budget.remaining_entries == 500


def test_initial_remaining_bytes(budget):

    assert budget.remaining_bytes == 50 * MB


def test_minimum_valid_budget():

    budget = ExtractionBudget(1, 1)

    assert budget.remaining_entries == 1

    assert budget.remaining_bytes == 1


# ==========================================
# Invalid Configuration Tests
# ==========================================


@pytest.mark.parametrize(
    "invalid_value", [0, -1, -100, None, True, False, "500", 10.5, [], {}]
)
def test_invalid_max_entries(invalid_value):

    with pytest.raises(ValueError):

        ExtractionBudget(max_entries=invalid_value, max_extracted_size_bytes=50 * MB)


@pytest.mark.parametrize(
    "invalid_value", [0, -1, -100, None, True, False, "500", 10.5, [], {}]
)
def test_invalid_max_bytes(invalid_value):

    with pytest.raises(ValueError):

        ExtractionBudget(max_entries=500, max_extracted_size_bytes=invalid_value)


# ==========================================
# Budget Consumption Tests
# ==========================================


def test_single_consumption(budget):

    budget.consume(100, 10 * MB)

    assert budget.used_entries == 100

    assert budget.used_extracted_bytes == 10 * MB


def test_multiple_consumptions(budget):

    budget.consume(100, 10 * MB)

    budget.consume(50, 5 * MB)

    budget.consume(25, 2 * MB)

    assert budget.used_entries == 175

    assert budget.used_extracted_bytes == 17 * MB


def test_remaining_entries_after_consumption(budget):

    budget.consume(150, 10 * MB)

    assert budget.remaining_entries == 350


def test_remaining_bytes_after_consumption(budget):

    budget.consume(150, 15 * MB)

    assert budget.remaining_bytes == 35 * MB


def test_zero_consumption(budget):

    budget.consume(0, 0)

    assert budget.used_entries == 0

    assert budget.used_extracted_bytes == 0


def test_entries_only_consumption(budget):

    budget.consume(50, 0)

    assert budget.used_entries == 50

    assert budget.used_extracted_bytes == 0


def test_bytes_only_consumption(budget):

    budget.consume(0, 5 * MB)

    assert budget.used_entries == 0

    assert budget.used_extracted_bytes == 5 * MB


# ==========================================
# Boundary Condition Tests
# ==========================================


def test_exact_entry_limit(budget):

    budget.consume(500, 0)

    assert budget.remaining_entries == 0


def test_exact_size_limit(budget):

    budget.consume(0, 50 * MB)

    assert budget.remaining_bytes == 0


def test_exact_combined_limit(budget):

    budget.consume(500, 50 * MB)

    assert budget.remaining_entries == 0

    assert budget.remaining_bytes == 0


def test_entry_limit_exceeded(budget):

    with pytest.raises(ExtractionBudgetError):

        budget.consume(501, 0)


def test_size_limit_exceeded(budget):

    with pytest.raises(ExtractionBudgetError):

        budget.consume(1, 50 * MB + 1)


def test_both_limits_exceeded(budget):

    with pytest.raises(ExtractionBudgetError):

        budget.consume(501, 51 * MB)


def test_one_entry_remaining(budget):

    budget.consume(499, 0)

    assert budget.remaining_entries == 1

    budget.consume(1, 0)

    assert budget.remaining_entries == 0


def test_one_byte_remaining(budget):

    budget.consume(0, 50 * MB - 1)

    assert budget.remaining_bytes == 1

    budget.consume(0, 1)

    assert budget.remaining_bytes == 0


def test_consumption_after_exhaustion(budget):

    budget.consume(500, 50 * MB)

    with pytest.raises(ExtractionBudgetError):

        budget.consume(1, 1)


def test_zero_consumption_after_exhaustion(budget):

    budget.consume(500, 50 * MB)

    budget.consume(0, 0)

    assert budget.remaining_entries == 0

    assert budget.remaining_bytes == 0


# ==========================================
# Cumulative Security Tests
# ==========================================


def test_cumulative_entry_limit(budget):

    budget.consume(200, 5 * MB)

    budget.consume(200, 5 * MB)

    with pytest.raises(ExtractionBudgetError):

        budget.consume(101, 5 * MB)


def test_cumulative_size_limit(budget):

    budget.consume(20, 20 * MB)

    budget.consume(30, 20 * MB)

    with pytest.raises(ExtractionBudgetError):

        budget.consume(10, 11 * MB)


def test_nested_archive_budget(budget):

    # Original archive

    budget.consume(50, 10 * MB)

    # Nested artifact 1

    budget.consume(100, 15 * MB)

    # Nested artifact 2

    budget.consume(100, 15 * MB)

    # Nested artifact 3 exceeds total limit

    with pytest.raises(ExtractionBudgetError):

        budget.consume(100, 12 * MB)

    assert budget.used_entries == 250

    assert budget.used_extracted_bytes == 40 * MB


def test_many_small_archives(budget):

    for _ in range(100):

        budget.consume(5, 1024)

    assert budget.used_entries == 500

    assert budget.used_extracted_bytes == 102400

    with pytest.raises(ExtractionBudgetError):

        budget.consume(1, 1024)


def test_cumulative_exact_limit(budget):

    for _ in range(10):

        budget.consume(50, 5 * MB)

    assert budget.remaining_entries == 0

    assert budget.remaining_bytes == 0


# ==========================================
# Invalid Consumption Tests
# ==========================================


@pytest.mark.parametrize(
    "invalid_value", [-1, -100, None, True, False, "10", 1.5, [], {}]
)
def test_invalid_consumption_entries(budget, invalid_value):

    with pytest.raises(ValueError):

        budget.consume(invalid_value, 100)

    assert budget.used_entries == 0

    assert budget.used_extracted_bytes == 0


@pytest.mark.parametrize(
    "invalid_value", [-1, -100, None, True, False, "10", 1.5, [], {}]
)
def test_invalid_consumption_bytes(budget, invalid_value):

    with pytest.raises(ValueError):

        budget.consume(10, invalid_value)

    assert budget.used_entries == 0

    assert budget.used_extracted_bytes == 0


# ==========================================
# Availability Check Tests
# ==========================================


def test_check_available(budget):

    budget.check_available(100, 10 * MB)

    assert budget.used_entries == 0

    assert budget.used_extracted_bytes == 0


def test_check_available_exact_limit(budget):

    budget.check_available(500, 50 * MB)

    assert budget.remaining_entries == 500

    assert budget.remaining_bytes == 50 * MB


def test_check_available_entry_overflow(budget):

    with pytest.raises(ExtractionBudgetError):

        budget.check_available(501, 0)


def test_check_available_size_overflow(budget):

    with pytest.raises(ExtractionBudgetError):

        budget.check_available(1, 51 * MB)


def test_check_available_after_consumption(budget):

    budget.consume(400, 40 * MB)

    budget.check_available(100, 10 * MB)

    assert budget.used_entries == 400

    assert budget.used_extracted_bytes == 40 * MB


# ==========================================
# Budget Integrity Tests
# ==========================================


def test_failed_entry_consumption_preserves_state(budget):

    budget.consume(100, 10 * MB)

    before = budget.snapshot()

    with pytest.raises(ExtractionBudgetError):

        budget.consume(401, 5 * MB)

    assert budget.snapshot() == before


def test_failed_size_consumption_preserves_state(budget):

    budget.consume(100, 10 * MB)

    before = budget.snapshot()

    with pytest.raises(ExtractionBudgetError):

        budget.consume(50, 41 * MB)

    assert budget.snapshot() == before


def test_failed_consumption_allows_valid_retry(budget):

    budget.consume(400, 40 * MB)

    with pytest.raises(ExtractionBudgetError):

        budget.consume(101, 11 * MB)

    budget.consume(100, 10 * MB)

    assert budget.remaining_entries == 0

    assert budget.remaining_bytes == 0


def test_independent_budgets():

    first = ExtractionBudget(500, 50 * MB)

    second = ExtractionBudget(500, 50 * MB)

    first.consume(200, 20 * MB)

    assert second.used_entries == 0

    assert second.used_extracted_bytes == 0


# ==========================================
# Snapshot Tests
# ==========================================


def test_snapshot_type(budget):

    snapshot = budget.snapshot()

    assert isinstance(snapshot, ExtractionBudgetState)


def test_snapshot_values(budget):

    budget.consume(100, 15 * MB)

    snapshot = budget.snapshot()

    assert snapshot.max_entries == 500

    assert snapshot.max_extracted_size_bytes == 50 * MB

    assert snapshot.used_entries == 100

    assert snapshot.used_extracted_bytes == 15 * MB

    assert snapshot.remaining_entries == 400

    assert snapshot.remaining_bytes == 35 * MB


def test_snapshot_immutable(budget):

    snapshot = budget.snapshot()

    with pytest.raises(FrozenInstanceError):

        snapshot.used_entries = 999


def test_snapshot_independent_of_future_changes(budget):

    budget.consume(100, 10 * MB)

    snapshot = budget.snapshot()

    budget.consume(100, 10 * MB)

    assert snapshot.used_entries == 100

    assert snapshot.used_extracted_bytes == 10 * MB

    assert budget.used_entries == 200

    assert budget.used_extracted_bytes == 20 * MB


def test_snapshot_remaining_values(budget):

    budget.consume(500, 50 * MB)

    snapshot = budget.snapshot()

    assert snapshot.remaining_entries == 0

    assert snapshot.remaining_bytes == 0
